import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchCircuitExecution, fetchCircuitStep } from '../api';

function formatVal(v, digits = 4) {
  if (v === null || v === undefined) return '—';
  const num = Number(v);
  return (Math.abs(num) < 1e-10 ? 0 : num).toFixed(digits);
}

function formatComplex(state) {
  if (state.amplitude_real === null || state.amplitude_imag === null) {
    return `P = ${formatVal(state.probability)}`;
  }
  const re = formatVal(state.amplitude_real);
  const imNum = Number(state.amplitude_imag);
  const imAbs = formatVal(Math.abs(imNum));
  return `${re} ${imNum >= 0 ? '+' : '−'} ${imAbs}i`;
}

function StateSnapshotCard({ title, stateData, accent = 'cyan', changedKets = new Set() }) {
  if (!stateData) {
    return (
      <div className="glass-panel rounded-3xl p-4 sm:p-5 text-xs text-slate-600">
        <div className="font-semibold uppercase tracking-wider text-slate-700">{title}</div>
        <p className="mt-3">Select step 1 or higher to compare against the prior state.</p>
      </div>
    );
  }

  const nonZero = (stateData.basis_states || []).filter((s) => s.probability > 1e-12);
  const borderClass = accent === 'after' ? 'border-sky-300' : '';

  return (
    <div className={`glass-panel rounded-3xl p-4 sm:p-5 space-y-3 ${borderClass}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">{title}</h4>
        <div className="flex items-center gap-2 font-mono text-[11px]">
          <span
            className={`rounded-full border px-2 py-0.5 font-semibold ${
              stateData.is_pure
                ? 'border-sky-400/60 bg-sky-100/85 text-sky-800'
                : 'border-amber-400/65 bg-amber-100/85 text-amber-900'
            }`}
          >
            {stateData.is_pure ? 'Pure |ψ⟩' : 'Mixed ρ'}
          </span>
          <span className="text-slate-600">
            Purity {stateData.purity.toFixed(3)} · Norm {stateData.norm.toFixed(3)}
          </span>
        </div>
      </div>

      <div className="font-mono text-[11px] text-slate-600">
        Qubits (MSB→LSB): [{[...stateData.inspected_qubit_labels].reverse().join(' · ')}]
      </div>

      <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
        {nonZero.map((s) => {
          const isChanged = changedKets.has(s.ket);
          return (
            <div
              key={s.index}
              className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-1.5 font-mono text-xs ${
                isChanged
                  ? 'border-amber-400/75 bg-amber-100/80 text-amber-950'
                  : 'border-sky-200/80 bg-white/75 text-slate-800'
              }`}
            >
              <span className="font-semibold text-sky-800">{s.ket}</span>
              <span className="text-slate-700">{formatComplex(s)}</span>
              <span className="text-teal-700 font-semibold">
                {(s.probability * 100).toFixed(1)}%
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function QuantumCircuitExplorer({ gameId, moveCount, onBackToBoard }) {
  const [timeline, setTimeline] = useState(null);
  const [currentStep, setCurrentStep] = useState(0);
  const [stepData, setStepData] = useState(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [showTextDiagram, setShowTextDiagram] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const playTimerRef = useRef(null);

  const stopPlayback = useCallback(() => {
    if (playTimerRef.current !== null) {
      clearInterval(playTimerRef.current);
      playTimerRef.current = null;
    }
    setIsPlaying(false);
  }, []);

  const loadTimeline = useCallback(async () => {
    if (!gameId) return;
    setErrorMsg('');
    try {
      const data = await fetchCircuitExecution(gameId);
      setTimeline(data);
      setCurrentStep((prev) => Math.min(prev, data.total_operations));
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load circuit execution timeline.');
    }
  }, [gameId]);

  useEffect(() => {
    stopPlayback();
    loadTimeline();
    return stopPlayback;
  }, [loadTimeline, moveCount, stopPlayback]);

  useEffect(() => {
    if (!gameId || !timeline) return;
    let cancelled = false;
    fetchCircuitStep(gameId, currentStep)
      .then((data) => {
        if (!cancelled) setStepData(data);
      })
      .catch((err) => {
        if (!cancelled) setErrorMsg(err.message || 'Failed to load step state.');
      });
    return () => {
      cancelled = true;
    };
  }, [gameId, currentStep, timeline]);

  useEffect(() => {
    if (!isPlaying || !timeline) return;
    playTimerRef.current = setInterval(() => {
      setCurrentStep((prev) => {
        if (!timeline || prev >= timeline.total_operations) {
          stopPlayback();
          return prev;
        }
        const next = prev + 1;
        if (next >= timeline.total_operations) {
          stopPlayback();
        }
        return next;
      });
    }, 1300);

    return () => {
      if (playTimerRef.current !== null) {
        clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
    };
  }, [isPlaying, timeline, stopPlayback]);

  const operations = useMemo(() => timeline?.operations || [], [timeline]);
  const totalOps = timeline?.total_operations || 0;

  // Determine ordered list of qubits participating in the circuit for the visual SVG diagram.
  const wireQubits = useMemo(() => {
    const used = new Set();
    for (const op of operations) {
      for (const q of op.affected_qubits) used.add(q);
    }
    if (used.size === 0) return [0, 1, 9];
    return Array.from(used).sort((a, b) => a - b);
  }, [operations]);

  const hasMeasurements = useMemo(
    () => operations.some((op) => !op.is_unitary),
    [operations]
  );

  // Compute which kets changed between before_state and after_state
  const changedKets = useMemo(() => {
    if (!stepData?.before_state || !stepData?.after_state) return new Set();
    const beforeMap = new Map(
      stepData.before_state.basis_states.map((s) => [s.ket, s])
    );
    const diff = new Set();
    for (const s of stepData.after_state.basis_states) {
      const prev = beforeMap.get(s.ket);
      if (
        !prev ||
        Math.abs(prev.probability - s.probability) > 1e-6 ||
        Math.abs((prev.amplitude_real ?? 0) - (s.amplitude_real ?? 0)) > 1e-6 ||
        Math.abs((prev.amplitude_imag ?? 0) - (s.amplitude_imag ?? 0)) > 1e-6
      ) {
        if (s.probability > 1e-12) diff.add(s.ket);
      }
    }
    return diff;
  }, [stepData]);

  // SVG Circuit Geometry
  const labelWidth = 64;
  const colWidth = 56;
  const rowHeight = 42;
  const topPad = 28;
  const totalRows = wireQubits.length + (hasMeasurements ? 1 : 0);
  const svgWidth = Math.max(460, labelWidth + (operations.length + 1) * colWidth);
  const svgHeight = topPad + totalRows * rowHeight + 16;

  const wireYMap = new Map(wireQubits.map((qIdx, rowIdx) => [qIdx, topPad + rowIdx * rowHeight]));
  const classicalWireY = topPad + wireQubits.length * rowHeight;

  const formatQubitLabel = (qIdx) => (qIdx < 9 ? `q${qIdx}` : `m${qIdx - 9}`);
  const currentOp = stepData?.current_operation || null;

  return (
    <div className="flex flex-col gap-5">
      {/* Header */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-slate-900">
            Quantum Circuit Explorer
          </h2>
          <p className="text-xs text-slate-600">
            Step through Qiskit gates and measurements sequentially for session{' '}
            <code className="font-mono font-semibold text-sky-800">{gameId || '—'}</code>.
          </p>
        </div>

        <button
          type="button"
          onClick={onBackToBoard}
          className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-white cursor-pointer"
        >
          ← Back to Board
        </button>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {/* Playback Controls & Step Counter */}
      <section className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              stopPlayback();
              setCurrentStep(0);
            }}
            disabled={currentStep === 0}
            className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
          >
            ↺ Reset
          </button>
          <button
            type="button"
            onClick={() => {
              stopPlayback();
              setCurrentStep((s) => Math.max(0, s - 1));
            }}
            disabled={currentStep === 0}
            className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
          >
            ◀ Previous
          </button>
          <button
            type="button"
            onClick={() => {
              if (isPlaying) {
                stopPlayback();
              } else {
                if (currentStep >= totalOps) setCurrentStep(0);
                setIsPlaying(true);
              }
            }}
            disabled={totalOps === 0}
            className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-4 py-1.5 text-xs font-semibold text-white shadow-sm shadow-sky-500/20 transition hover:brightness-105 disabled:opacity-40 cursor-pointer"
          >
            {isPlaying ? '⏸ Pause' : '▶ Play'}
          </button>
          <button
            type="button"
            onClick={() => {
              stopPlayback();
              setCurrentStep((s) => Math.min(totalOps, s + 1));
            }}
            disabled={currentStep >= totalOps}
            className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
          >
            Next ▶
          </button>
        </div>

        <div className="flex items-center gap-3 font-mono text-xs">
          <span className="glass-card rounded-xl px-3 py-1 text-slate-800">
            Operation <strong className="text-sky-700">{currentStep}</strong> / {totalOps}
          </span>
          <span className="text-slate-600">
            Total Depth: {timeline?.total_depth ?? 0}
          </span>
        </div>
      </section>

      {/* Visual Interactive Circuit Diagram */}
      <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <h3 className="font-semibold uppercase tracking-wider text-slate-700">
              Visual Quantum Circuit
            </h3>
            <span className="inline-flex items-center gap-1 text-slate-600">
              <span className="h-2.5 w-2.5 rounded bg-sky-500" /> Unitary Gate
            </span>
            <span className="inline-flex items-center gap-1 text-slate-600">
              <span className="h-2.5 w-2.5 rounded bg-amber-500" /> Non-Unitary Measurement
            </span>
          </div>

          <button
            type="button"
            onClick={() => setShowTextDiagram((v) => !v)}
            className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1 text-xs font-semibold text-sky-800 hover:bg-white cursor-pointer"
          >
            {showTextDiagram ? 'Hide Qiskit ASCII' : 'Show Qiskit ASCII'}
          </button>
        </div>

        <div className="glass-card overflow-x-auto rounded-2xl p-3">
          {operations.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-600">
              No gates have been added yet — place a quantum move on the Play Board to populate
              the circuit!
            </div>
          ) : (
            <svg
              width={svgWidth}
              height={svgHeight}
              viewBox={`0 0 ${svgWidth} ${svgHeight}`}
              className="select-none"
              role="img"
              aria-label="Step-by-step interactive Qiskit circuit diagram"
            >
              {/* Step column numbers & active column highlight */}
              {operations.map((op, idx) => {
                const cx = labelWidth + idx * colWidth + colWidth / 2;
                const isActive = op.operation_number === currentStep;
                const isPast = op.operation_number < currentStep;
                return (
                  <g
                    key={`col-${op.operation_number}`}
                    onClick={() => {
                      stopPlayback();
                      setCurrentStep(op.operation_number);
                    }}
                    className="cursor-pointer"
                  >
                    <rect
                      x={cx - 22}
                      y={8}
                      width={44}
                      height={svgHeight - 16}
                      rx="8"
                      fill={
                        isActive
                          ? op.is_unitary
                            ? 'rgba(14, 165, 233, 0.14)'
                            : 'rgba(245, 158, 11, 0.18)'
                          : 'transparent'
                      }
                      stroke={
                        isActive
                          ? op.is_unitary
                            ? '#0284c7'
                            : '#d97706'
                          : 'transparent'
                      }
                      strokeWidth="1.5"
                    />
                    <text
                      x={cx}
                      y={18}
                      textAnchor="middle"
                      fill={isActive ? '#0f2942' : isPast ? '#64748b' : '#94a3b8'}
                      fontSize="10"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      #{op.operation_number}
                    </text>
                  </g>
                );
              })}

              {/* Horizontal Qubit Wires */}
              {wireQubits.map((qIdx) => {
                const y = wireYMap.get(qIdx);
                const isCell = qIdx < 9;
                return (
                  <g key={`wire-${qIdx}`}>
                    <text
                      x={10}
                      y={y}
                      dominantBaseline="central"
                      fill={isCell ? '#0369a1' : '#4338ca'}
                      fontSize="12"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {formatQubitLabel(qIdx)}
                    </text>
                    <line
                      x1={labelWidth - 8}
                      y1={y}
                      x2={svgWidth - 16}
                      y2={y}
                      stroke="#94a3b8"
                      strokeWidth="1.5"
                    />
                  </g>
                );
              })}

              {/* Classical Double Wire when Measurements Exist */}
              {hasMeasurements && (
                <g>
                  <text
                    x={10}
                    y={classicalWireY}
                    dominantBaseline="central"
                    fill="#b45309"
                    fontSize="12"
                    fontWeight="700"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    c[0..8]
                  </text>
                  <line
                    x1={labelWidth - 8}
                    y1={classicalWireY - 2}
                    x2={svgWidth - 16}
                    y2={classicalWireY - 2}
                    stroke="#d97706"
                    strokeWidth="1.25"
                  />
                  <line
                    x1={labelWidth - 8}
                    y1={classicalWireY + 2}
                    x2={svgWidth - 16}
                    y2={classicalWireY + 2}
                    stroke="#d97706"
                    strokeWidth="1.25"
                  />
                </g>
              )}

              {/* Gate Symbols */}
              {operations.map((op, idx) => {
                const cx = labelWidth + idx * colWidth + colWidth / 2;
                const isActive = op.operation_number === currentStep;
                const isPast = op.operation_number <= currentStep;
                const opacity = isPast ? 1 : 0.45;
                const targetY = wireYMap.get(op.target_qubit);

                if (op.gate_name === 'CX' && op.control_qubit !== null) {
                  const controlY = wireYMap.get(op.control_qubit);
                  return (
                    <g
                      key={`op-${op.operation_number}`}
                      opacity={opacity}
                      onClick={() => {
                        stopPlayback();
                        setCurrentStep(op.operation_number);
                      }}
                      className="cursor-pointer"
                    >
                      <line
                        x1={cx}
                        y1={controlY}
                        x2={cx}
                        y2={targetY}
                        stroke={isActive ? '#0284c7' : '#38bdf8'}
                        strokeWidth={isActive ? 2.5 : 2}
                      />
                      <circle cx={cx} cy={controlY} r="5.5" fill="#0284c7" />
                      <circle
                        cx={cx}
                        cy={targetY}
                        r="12"
                        fill="#ffffff"
                        stroke={isActive ? '#0369a1' : '#0284c7'}
                        strokeWidth={isActive ? 2.5 : 2}
                      />
                      <line
                        x1={cx - 7}
                        y1={targetY}
                        x2={cx + 7}
                        y2={targetY}
                        stroke="#0369a1"
                        strokeWidth="2"
                      />
                      <line
                        x1={cx}
                        y1={targetY - 7}
                        x2={cx}
                        y2={targetY + 7}
                        stroke="#0369a1"
                        strokeWidth="2"
                      />
                    </g>
                  );
                }

                if (op.gate_name === 'MEASURE') {
                  return (
                    <g
                      key={`op-${op.operation_number}`}
                      opacity={opacity}
                      onClick={() => {
                        stopPlayback();
                        setCurrentStep(op.operation_number);
                      }}
                      className="cursor-pointer"
                    >
                      <line
                        x1={cx}
                        y1={targetY + 13}
                        x2={cx}
                        y2={classicalWireY}
                        stroke="#d97706"
                        strokeWidth="1.5"
                        strokeDasharray="3 2"
                      />
                      <rect
                        x={cx - 14}
                        y={targetY - 13}
                        width="28"
                        height="26"
                        rx="6"
                        fill="#fef3c7"
                        stroke={isActive ? '#b45309' : '#d97706'}
                        strokeWidth={isActive ? 2.5 : 1.75}
                      />
                      <text
                        x={cx}
                        y={targetY}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fill="#92400e"
                        fontSize="11"
                        fontWeight="700"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        M
                      </text>
                    </g>
                  );
                }

                const isH = op.gate_name === 'H';
                return (
                  <g
                    key={`op-${op.operation_number}`}
                    opacity={opacity}
                    onClick={() => {
                      stopPlayback();
                      setCurrentStep(op.operation_number);
                    }}
                    className="cursor-pointer"
                  >
                    <rect
                      x={cx - 14}
                      y={targetY - 13}
                      width="28"
                      height="26"
                      rx="6"
                      fill={isH ? '#e0f2fe' : '#e0e7ff'}
                      stroke={isActive ? '#0369a1' : isH ? '#0284c7' : '#4f46e5'}
                      strokeWidth={isActive ? 2.5 : 1.75}
                    />
                    <text
                      x={cx}
                      y={targetY}
                      textAnchor="middle"
                      dominantBaseline="central"
                      fill={isH ? '#075985' : '#3730a3'}
                      fontSize="12"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {op.gate_name}
                    </text>
                  </g>
                );
              })}
            </svg>
          )}
        </div>

        {showTextDiagram && stepData?.prefix_circuit_diagram && (
          <pre className="max-h-60 overflow-auto rounded-2xl border border-sky-300/60 bg-sky-950/90 p-3.5 font-mono text-[11px] leading-relaxed text-cyan-200 shadow-inner">
            {stepData.prefix_circuit_diagram}
          </pre>
        )}
      </section>

      {/* Gate Information Panel */}
      <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
            Gate Information Panel
          </h3>
          {currentOp ? (
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                currentOp.is_unitary
                  ? 'border-sky-400/60 bg-sky-100/85 text-sky-800'
                  : 'border-amber-400/65 bg-amber-100/85 text-amber-900'
              }`}
            >
              {currentOp.is_unitary ? 'Unitary Gate (Reversible)' : 'Non-Unitary Measurement (Collapse)'}
            </span>
          ) : (
            <span className="rounded-full border border-sky-200 bg-white/80 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
              Step 0 · Initial Ground State
            </span>
          )}
        </div>

        {currentOp ? (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5 font-mono text-xs">
              <div className="glass-card rounded-xl p-2.5">
                <div className="text-[10px] text-slate-500">Op #</div>
                <div className="mt-0.5 font-bold text-slate-900">#{currentOp.operation_number}</div>
              </div>
              <div className="glass-card rounded-xl p-2.5">
                <div className="text-[10px] text-slate-500">Gate</div>
                <div className="mt-0.5 font-bold text-sky-700">{currentOp.gate_name}</div>
              </div>
              <div className="glass-card rounded-xl p-2.5">
                <div className="text-[10px] text-slate-500">Target</div>
                <div className="mt-0.5 font-bold text-slate-900">{currentOp.target_label}</div>
              </div>
              <div className="glass-card rounded-xl p-2.5">
                <div className="text-[10px] text-slate-500">
                  {currentOp.clbit_label ? 'Classical Bit' : 'Control'}
                </div>
                <div className="mt-0.5 font-bold text-indigo-700">
                  {currentOp.control_label || currentOp.clbit_label || 'None'}
                </div>
              </div>
              <div className="glass-card rounded-xl p-2.5">
                <div className="text-[10px] text-slate-500">Circuit Depth</div>
                <div className="mt-0.5 font-bold text-teal-700">{currentOp.circuit_depth}</div>
              </div>
            </div>

            <div className="glass-card rounded-xl p-3 text-xs leading-relaxed text-slate-700">
              <p>{currentOp.description}</p>
              {stepData?.transition_note && (
                <p className="mt-1.5 text-[11px] text-slate-600">{stepData.transition_note}</p>
              )}
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-700">
            {stepData?.transition_note ||
              'All qubits begin in |0⟩. Click Next or Play to watch each quantum operation evolve the state.'}
          </p>
        )}
      </section>

      {/* Before-and-After State Information */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <StateSnapshotCard
          title={`Before Operation ${currentStep > 0 ? `#${currentStep}` : ''}`}
          stateData={stepData?.before_state}
          accent="before"
        />
        <StateSnapshotCard
          title={
            currentStep > 0
              ? `After Operation #${currentStep} (${currentOp?.gate_name || ''})`
              : 'Initial State (Step 0)'
          }
          stateData={stepData?.after_state}
          accent="after"
          changedKets={changedKets}
        />
      </div>
    </div>
  );
}
