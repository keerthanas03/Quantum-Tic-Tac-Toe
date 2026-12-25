import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  compareSavedExperiments,
  deleteSavedExperiment,
  executeSavedExperiment,
  fetchExperimentMetadata,
  fetchSavedExperiment,
  listSavedExperiments,
  previewExperimentCircuit,
  runAdhocExperiment,
  saveExperiment,
  updateSavedExperiment,
} from '../api';
import { toSubscript } from './BoardCell';

const WORKFLOW_STEPS = [
  { id: 1, title: 'Configure Qubits' },
  { id: 2, title: 'Initial States' },
  { id: 3, title: 'Build Circuit' },
  { id: 4, title: 'Execute' },
  { id: 5, title: 'Inspect Results' },
  { id: 6, title: 'Save Experiment' },
];

const DEFAULT_GATES = [
  { id: 'H', name: 'Hadamard', arity: 1, category: 'superposition', description: '|0⟩ → |+⟩, |1⟩ → |−⟩' },
  { id: 'X', name: 'Pauli-X', arity: 1, category: 'pauli', description: 'Bit flip |0⟩ ↔ |1⟩' },
  { id: 'Y', name: 'Pauli-Y', arity: 1, category: 'pauli', description: 'Bit + phase flip' },
  { id: 'Z', name: 'Pauli-Z', arity: 1, category: 'pauli', description: 'Phase flip |+⟩ ↔ |−⟩' },
  { id: 'S', name: 'Phase S', arity: 1, category: 'phase', description: 'π/2 Z-rotation' },
  { id: 'T', name: 'T Gate', arity: 1, category: 'phase', description: 'π/4 Z-rotation' },
  { id: 'CX', name: 'CNOT', arity: 2, category: 'entangling', description: 'Controlled-NOT entangler' },
  { id: 'CZ', name: 'CZ', arity: 2, category: 'entangling', description: 'Controlled-Z entangler' },
  { id: 'SWAP', name: 'SWAP', arity: 2, category: 'entangling', description: 'Swaps two qubits' },
];

const INITIAL_STATE_OPTIONS = [
  { id: '0', label: '|0⟩' },
  { id: '1', label: '|1⟩' },
  { id: '+', label: '|+⟩' },
  { id: '-', label: '|−⟩' },
  { id: '+i', label: '|+i⟩' },
  { id: '-i', label: '|−i⟩' },
];

const SHOT_PRESETS = [100, 500, 1000, 5000, 10000];

const DEFAULT_CONFIG = {
  num_qubits: 2,
  initial_states: ['0', '0'],
  gate_sequence: [
    { gate: 'H', target: 0, control: null },
    { gate: 'CX', target: 1, control: 0 },
  ],
  measurement_basis: 'Z',
  shots: 1000,
  seed: 42,
  measured_qubits: [0, 1],
  noise: {
    enabled: false,
    channel: 'depolarizing',
    probability: 0.15,
  },
};

function formatNum(v, digits = 4) {
  if (v === null || v === undefined) return '—';
  const num = Number(v);
  if (Math.abs(num) < 1e-12) return (0).toFixed(digits);
  return num.toFixed(digits);
}

function CircuitPreviewSvg({ numQubits, initialStates, operations }) {
  const labelWidth = 86;
  const colWidth = 54;
  const rowHeight = 40;
  const topPad = 24;
  const svgWidth = Math.max(400, labelWidth + (operations.length + 1) * colWidth);
  const svgHeight = topPad + numQubits * rowHeight + 14;

  const wireY = (qIdx) => topPad + qIdx * rowHeight;

  return (
    <svg
      width={svgWidth}
      height={svgHeight}
      viewBox={`0 0 ${svgWidth} ${svgHeight}`}
      className="select-none"
      role="img"
      aria-label="Experiment circuit preview diagram"
    >
      {/* Qubit wires & initial state badges */}
      {Array.from({ length: numQubits }, (_, qIdx) => {
        const y = wireY(qIdx);
        const initLabel =
          INITIAL_STATE_OPTIONS.find((s) => s.id === (initialStates[qIdx] || '0'))?.label ||
          '|0⟩';
        return (
          <g key={`wire-${qIdx}`}>
            <text
              x={8}
              y={y}
              dominantBaseline="central"
              fill="#0369a1"
              fontSize="11.5"
              fontWeight="700"
              fontFamily="JetBrains Mono, monospace"
            >
              q{qIdx}
            </text>
            <rect
              x={30}
              y={y - 10}
              width="34"
              height="20"
              rx="6"
              fill="#e0f2fe"
              stroke="#7dd3fc"
              strokeWidth="1"
            />
            <text
              x={47}
              y={y}
              textAnchor="middle"
              dominantBaseline="central"
              fill="#075985"
              fontSize="10"
              fontWeight="700"
              fontFamily="JetBrains Mono, monospace"
            >
              {initLabel}
            </text>
            <line
              x1={labelWidth - 14}
              y1={y}
              x2={svgWidth - 14}
              y2={y}
              stroke="#94a3b8"
              strokeWidth="1.5"
            />
          </g>
        );
      })}

      {/* Gate symbols */}
      {operations.map((op, idx) => {
        const cx = labelWidth + idx * colWidth + colWidth / 2;
        const targetY = wireY(op.target);
        const gate = op.gate;

        if ((gate === 'CX' || gate === 'CZ' || gate === 'SWAP') && op.control !== null) {
          const controlY = wireY(op.control);
          const isSwap = gate === 'SWAP';
          const isCz = gate === 'CZ';
          return (
            <g key={`op-${idx}`}>
              <line
                x1={cx}
                y1={controlY}
                x2={cx}
                y2={targetY}
                stroke="#0284c7"
                strokeWidth="2"
              />
              {isSwap ? (
                <>
                  <path
                    d={`M ${cx - 6} ${controlY - 6} L ${cx + 6} ${controlY + 6} M ${cx + 6} ${controlY - 6} L ${cx - 6} ${controlY + 6}`}
                    stroke="#0284c7"
                    strokeWidth="2.2"
                  />
                  <path
                    d={`M ${cx - 6} ${targetY - 6} L ${cx + 6} ${targetY + 6} M ${cx + 6} ${targetY - 6} L ${cx - 6} ${targetY + 6}`}
                    stroke="#0284c7"
                    strokeWidth="2.2"
                  />
                </>
              ) : (
                <>
                  <circle cx={cx} cy={controlY} r="5" fill="#0284c7" />
                  {isCz ? (
                    <>
                      <rect
                        x={cx - 12}
                        y={targetY - 12}
                        width="24"
                        height="24"
                        rx="6"
                        fill="#e0e7ff"
                        stroke="#4f46e5"
                        strokeWidth="1.6"
                      />
                      <text
                        x={cx}
                        y={targetY}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fill="#3730a3"
                        fontSize="11"
                        fontWeight="700"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        Z
                      </text>
                    </>
                  ) : (
                    <>
                      <circle
                        cx={cx}
                        cy={targetY}
                        r="11"
                        fill="#ffffff"
                        stroke="#0284c7"
                        strokeWidth="2"
                      />
                      <line
                        x1={cx - 6}
                        y1={targetY}
                        x2={cx + 6}
                        y2={targetY}
                        stroke="#0369a1"
                        strokeWidth="1.9"
                      />
                      <line
                        x1={cx}
                        y1={targetY - 6}
                        x2={cx}
                        y2={targetY + 6}
                        stroke="#0369a1"
                        strokeWidth="1.9"
                      />
                    </>
                  )}
                </>
              )}
            </g>
          );
        }

        const isH = gate === 'H';
        const isPhase = gate === 'S' || gate === 'T';
        return (
          <g key={`op-${idx}`}>
            <rect
              x={cx - 13}
              y={targetY - 12}
              width="26"
              height="24"
              rx="6"
              fill={isH ? '#e0f2fe' : isPhase ? '#ccfbf1' : '#e0e7ff'}
              stroke={isH ? '#0284c7' : isPhase ? '#0d9488' : '#4f46e5'}
              strokeWidth="1.6"
            />
            <text
              x={cx}
              y={targetY}
              textAnchor="middle"
              dominantBaseline="central"
              fill={isH ? '#075985' : isPhase ? '#115e59' : '#3730a3'}
              fontSize="11"
              fontWeight="700"
              fontFamily="JetBrains Mono, monospace"
            >
              {gate}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export default function ExperimentStudio({ onBackToBoard }) {
  const [activeStep, setActiveStep] = useState(1);
  const [metadata, setMetadata] = useState(null);
  const [config, setConfig] = useState(DEFAULT_CONFIG);

  // Gate builder controls
  const [selectedGate, setSelectedGate] = useState('H');
  const [gateControl, setGateControl] = useState(0);
  const [gateTarget, setGateTarget] = useState(1);

  // Preview, execution & persistence state
  const [previewData, setPreviewData] = useState(null);
  const [executionResult, setExecutionResult] = useState(null);
  const [showAscii, setShowAscii] = useState(false);

  const [activeExperimentId, setActiveExperimentId] = useState(null);
  const [expName, setExpName] = useState('Bell State Experiment');
  const [expDescription, setExpDescription] = useState(
    'Two-qubit Hadamard + CNOT entangling circuit.'
  );
  const [runHistory, setRunHistory] = useState([]);
  const [savedExperiments, setSavedExperiments] = useState([]);

  // Comparison state
  const [compareIds, setCompareIds] = useState([]);
  const [comparisonData, setComparisonData] = useState(null);
  const [showComparePanel, setShowComparePanel] = useState(false);

  const [busy, setBusy] = useState(false);
  const [noticeMsg, setNoticeMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const gatesList = metadata?.gates || DEFAULT_GATES;
  const noiseChannels = metadata?.noise_channels || [
    { id: 'depolarizing', name: 'Depolarizing Channel' },
    { id: 'bit_flip', name: 'Bit-Flip Channel' },
    { id: 'phase_flip', name: 'Phase-Flip Channel' },
    { id: 'amplitude_damping', name: 'Amplitude Damping' },
    { id: 'phase_damping', name: 'Phase Damping' },
  ];

  const refreshHistory = useCallback(async () => {
    try {
      const list = await listSavedExperiments();
      setSavedExperiments(list?.experiments || []);
    } catch {
      // Ignore silent list fetch failure; user actions show errors.
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [meta, list] = await Promise.all([
          fetchExperimentMetadata(),
          listSavedExperiments(),
        ]);
        if (!active) return;
        setMetadata(meta);
        setSavedExperiments(list?.experiments || []);
      } catch (err) {
        if (active) {
          setErrorMsg(err.message || 'Unable to connect to Experiment Studio API.');
        }
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    previewExperimentCircuit(config)
      .then((res) => {
        if (!cancelled) {
          setPreviewData(res);
          setErrorMsg('');
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMsg(err.message || 'Invalid circuit configuration.');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [config]);

  const handleSetNumQubits = (nextCount) => {
    setErrorMsg('');
    setConfig((prev) => {
      const nextInit = Array.from(
        { length: nextCount },
        (_, i) => prev.initial_states[i] || '0'
      );
      const nextGates = prev.gate_sequence.filter((op) => {
        if (op.target >= nextCount) return false;
        if (op.control !== null && (op.control >= nextCount || nextCount < 2)) return false;
        return true;
      });
      const nextMeasured = (prev.measured_qubits || []).filter((q) => q < nextCount);
      return {
        ...prev,
        num_qubits: nextCount,
        initial_states: nextInit,
        gate_sequence: nextGates,
        measured_qubits:
          nextMeasured.length > 0
            ? nextMeasured
            : Array.from({ length: nextCount }, (_, i) => i),
      };
    });
    setGateTarget((t) => Math.min(t, nextCount - 1));
    setGateControl((c) => Math.min(c, nextCount - 1));
  };

  const handleSetInitialState = (qIdx, stateId) => {
    setConfig((prev) => {
      const nextInit = [...prev.initial_states];
      nextInit[qIdx] = stateId;
      return { ...prev, initial_states: nextInit };
    });
  };

  const handleToggleMeasuredQubit = (qIdx) => {
    setConfig((prev) => {
      const cur = prev.measured_qubits || [];
      if (cur.includes(qIdx)) {
        if (cur.length === 1) return prev;
        return { ...prev, measured_qubits: cur.filter((q) => q !== qIdx) };
      }
      return { ...prev, measured_qubits: [...cur, qIdx].sort((a, b) => a - b) };
    });
  };

  const selectedGateMeta =
    gatesList.find((g) => g.id === selectedGate) || DEFAULT_GATES[0];

  const handleAddGate = () => {
    setErrorMsg('');
    const arity = selectedGateMeta.arity;
    if (arity === 2) {
      if (config.num_qubits < 2) {
        setErrorMsg(`Two-qubit gate ${selectedGate} requires at least 2 qubits.`);
        return;
      }
      if (gateControl === gateTarget) {
        setErrorMsg(`Control and target qubits for ${selectedGate} must be different.`);
        return;
      }
    }

    const newOp = {
      gate: selectedGate,
      target: gateTarget,
      control: arity === 2 ? gateControl : null,
    };

    setConfig((prev) => ({
      ...prev,
      gate_sequence: [...prev.gate_sequence, newOp],
    }));
  };

  const handleMoveGate = (idx, dir) => {
    setConfig((prev) => {
      const next = [...prev.gate_sequence];
      const swapIdx = idx + dir;
      if (swapIdx < 0 || swapIdx >= next.length) return prev;
      [next[idx], next[swapIdx]] = [next[swapIdx], next[idx]];
      return { ...prev, gate_sequence: next };
    });
  };

  const handleRemoveGate = (idx) => {
    setConfig((prev) => ({
      ...prev,
      gate_sequence: prev.gate_sequence.filter((_, i) => i !== idx),
    }));
  };

  const applyPreset = (presetId) => {
    setErrorMsg('');
    setNoticeMsg('');
    if (presetId === 'bell') {
      setConfig((prev) => ({
        ...prev,
        num_qubits: 2,
        initial_states: ['0', '0'],
        gate_sequence: [
          { gate: 'H', target: 0, control: null },
          { gate: 'CX', target: 1, control: 0 },
        ],
        measured_qubits: [0, 1],
      }));
    } else if (presetId === 'ghz3') {
      setConfig((prev) => ({
        ...prev,
        num_qubits: 3,
        initial_states: ['0', '0', '0'],
        gate_sequence: [
          { gate: 'H', target: 0, control: null },
          { gate: 'CX', target: 1, control: 0 },
          { gate: 'CX', target: 2, control: 1 },
        ],
        measured_qubits: [0, 1, 2],
      }));
    } else if (presetId === 'interference') {
      setConfig((prev) => ({
        ...prev,
        num_qubits: 1,
        initial_states: ['0'],
        gate_sequence: [
          { gate: 'H', target: 0, control: null },
          { gate: 'Z', target: 0, control: null },
          { gate: 'H', target: 0, control: null },
        ],
        measured_qubits: [0],
      }));
    } else if (presetId === 'phase_s') {
      setConfig((prev) => ({
        ...prev,
        num_qubits: 1,
        initial_states: ['+'],
        gate_sequence: [{ gate: 'S', target: 0, control: null }],
        measurement_basis: 'Y',
        measured_qubits: [0],
      }));
    }
  };

  const handleCreateNewExperiment = () => {
    setActiveExperimentId(null);
    setExpName('Untitled Quantum Experiment');
    setExpDescription('');
    setConfig(DEFAULT_CONFIG);
    setExecutionResult(null);
    setRunHistory([]);
    setNoticeMsg('Started a fresh isolated experiment.');
    setErrorMsg('');
    setActiveStep(1);
  };

  const handleExecute = async () => {
    setBusy(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      if (activeExperimentId) {
        const updated = await executeSavedExperiment(activeExperimentId, config);
        setExecutionResult(updated.latest_result);
        setRunHistory(updated.run_history || []);
        await refreshHistory();
      } else {
        const result = await runAdhocExperiment(config);
        setExecutionResult(result);
      }
      setActiveStep(5);
    } catch (err) {
      setErrorMsg(err.message || 'Experiment execution failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveExperiment = async (saveAsNew = false) => {
    if (!expName.trim()) {
      setErrorMsg('Please enter an experiment name before saving.');
      return;
    }
    setBusy(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      let saved;
      if (activeExperimentId && !saveAsNew) {
        saved = await updateSavedExperiment(activeExperimentId, {
          name: expName.trim(),
          description: expDescription.trim(),
          config,
          execute: true,
        });
        setNoticeMsg(`Updated experiment "${saved.name}".`);
      } else {
        saved = await saveExperiment({
          name: expName.trim(),
          description: expDescription.trim(),
          config,
          execute: true,
        });
        setNoticeMsg(`Saved experiment "${saved.name}".`);
      }
      setActiveExperimentId(saved.experiment_id);
      setExecutionResult(saved.latest_result);
      setRunHistory(saved.run_history || []);
      await refreshHistory();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save experiment.');
    } finally {
      setBusy(false);
    }
  };

  const handleReopenExperiment = async (experimentId) => {
    setBusy(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      const detail = await fetchSavedExperiment(experimentId);
      setActiveExperimentId(detail.experiment_id);
      setExpName(detail.name);
      setExpDescription(detail.description || '');
      setConfig(detail.config);
      setExecutionResult(detail.latest_result || null);
      setRunHistory(detail.run_history || []);
      setActiveStep(detail.latest_result ? 5 : 3);
      setNoticeMsg(`Reopened "${detail.name}".`);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to reopen saved experiment.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteExperiment = async (experimentId) => {
    setErrorMsg('');
    try {
      await deleteSavedExperiment(experimentId);
      if (activeExperimentId === experimentId) {
        setActiveExperimentId(null);
        setRunHistory([]);
      }
      setCompareIds((prev) => prev.filter((id) => id !== experimentId));
      await refreshHistory();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to delete experiment.');
    }
  };

  const toggleCompareId = (experimentId) => {
    setCompareIds((prev) =>
      prev.includes(experimentId)
        ? prev.filter((id) => id !== experimentId)
        : [...prev, experimentId]
    );
  };

  const handleCompareSelected = async () => {
    if (compareIds.length < 2) {
      setErrorMsg('Select at least 2 saved experiments to compare.');
      return;
    }
    setBusy(true);
    setErrorMsg('');
    try {
      const data = await compareSavedExperiments(compareIds);
      setComparisonData(data);
      setShowComparePanel(true);
    } catch (err) {
      setErrorMsg(err.message || 'Unable to compare experiments.');
    } finally {
      setBusy(false);
    }
  };

  const finalState = executionResult?.final_state || null;
  const measurement = executionResult?.measurement || null;
  const outcomes = useMemo(() => measurement?.outcomes || [], [measurement]);
  const maxHistogramScale = useMemo(
    () =>
      Math.max(
        0.05,
        ...outcomes.map((o) => Math.max(o.theoretical_probability, o.observed_frequency))
      ),
    [outcomes]
  );

  return (
    <div className="flex flex-col gap-5">
      {/* Studio Header */}
      <section className="glass-panel flex flex-col gap-3 rounded-3xl px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-lg sm:text-xl font-bold text-slate-900">
              Quantum Experiment Studio
            </h2>
            <span className="rounded-full border border-teal-400/60 bg-teal-100/80 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-teal-800">
              Isolated Sandbox · Zero Game Impact
            </span>
            {activeExperimentId && (
              <span className="rounded-full border border-sky-400/60 bg-sky-100/85 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-sky-900">
                Editing: {expName}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Configure qubits, prepare initial states, compose Qiskit gates safely without code execution, run noisy or ideal shots, and compare saved experiments.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:justify-end">
          <button
            type="button"
            onClick={handleCreateNewExperiment}
            className="rounded-xl border border-sky-300 bg-sky-100/85 px-3.5 py-2 text-xs font-semibold text-sky-900 transition hover:bg-sky-200/80 cursor-pointer"
          >
            + New Experiment
          </button>
          <button
            type="button"
            onClick={handleCompareSelected}
            disabled={compareIds.length < 2 || busy}
            className="rounded-xl border border-indigo-300 bg-indigo-100/80 px-3.5 py-2 text-xs font-semibold text-indigo-900 transition hover:bg-indigo-100 disabled:opacity-45 cursor-pointer"
          >
            Compare ({compareIds.length})
          </button>
          <button
            type="button"
            onClick={onBackToBoard}
            className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-white cursor-pointer"
          >
            ← Back to Board
          </button>
        </div>
      </section>

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/85 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {noticeMsg && (
        <div
          role="status"
          className="glass-card rounded-2xl border-teal-300 bg-teal-50/85 px-4 py-2.5 text-xs font-medium text-teal-900"
        >
          {noticeMsg}
        </div>
      )}

      {/* 6-Step Workflow Stepper */}
      <nav
        aria-label="Experiment Studio workflow steps"
        className="glass-panel rounded-3xl p-2"
      >
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-6">
          {WORKFLOW_STEPS.map((step) => {
            const isActive = activeStep === step.id;
            const isDisabled = step.id === 5 && !executionResult;
            return (
              <button
                key={step.id}
                type="button"
                disabled={isDisabled}
                onClick={() => setActiveStep(step.id)}
                className={`flex items-center justify-center gap-2 rounded-2xl px-3 py-2.5 text-xs font-semibold transition cursor-pointer disabled:opacity-45 ${
                  isActive
                    ? 'bg-white/95 text-sky-900 border border-sky-300 shadow-sm'
                    : 'text-slate-600 hover:bg-white/55 hover:text-sky-900'
                }`}
              >
                <span
                  className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full font-mono text-[10px] font-bold ${
                    isActive
                      ? 'bg-sky-600 text-white'
                      : 'bg-sky-100 text-sky-800 border border-sky-200'
                  }`}
                >
                  {step.id}
                </span>
                <span className="truncate">{step.title}</span>
              </button>
            );
          })}
        </div>
      </nav>

      {/* Main Studio Workspace: Left Workflow Panel (7 cols) + Right Preview & History (5 cols) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
        {/* Left Column: Active Workflow Step */}
        <div className="flex flex-col gap-5 lg:col-span-7">
          {/* Step 1: Configure Qubits */}
          {activeStep === 1 && (
            <section className="glass-panel rounded-3xl p-5 space-y-5">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-slate-900">
                    Step 1: Configure Qubits
                  </h3>
                  <p className="text-xs text-slate-600">
                    Choose the register size (1–8 qubits) and which qubits to measure on readout.
                  </p>
                </div>
                <span className="rounded-full border border-sky-300 bg-sky-100/80 px-3 py-1 font-mono text-xs font-bold text-sky-900">
                  {config.num_qubits} {config.num_qubits === 1 ? 'Qubit' : 'Qubits'}
                </span>
              </div>

              <div className="space-y-2">
                <span className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Number of Qubits
                </span>
                <div className="grid grid-cols-4 gap-2 sm:grid-cols-8">
                  {[1, 2, 3, 4, 5, 6, 7, 8].map((count) => (
                    <button
                      key={count}
                      type="button"
                      onClick={() => handleSetNumQubits(count)}
                      className={`rounded-xl border py-2.5 font-mono text-sm font-bold transition cursor-pointer ${
                        config.num_qubits === count
                          ? 'border-sky-500 bg-sky-500 text-white shadow-sm'
                          : 'border-sky-200 bg-white/75 text-slate-800 hover:bg-white'
                      }`}
                    >
                      {count}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2 border-t border-sky-200/70 pt-4">
                <span className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Measured Qubits
                </span>
                <div className="flex flex-wrap gap-2">
                  {Array.from({ length: config.num_qubits }, (_, qIdx) => {
                    const checked = (config.measured_qubits || []).includes(qIdx);
                    return (
                      <button
                        key={qIdx}
                        type="button"
                        onClick={() => handleToggleMeasuredQubit(qIdx)}
                        className={`rounded-xl border px-3 py-1.5 font-mono text-xs font-semibold transition cursor-pointer ${
                          checked
                            ? 'border-sky-400 bg-sky-100 text-sky-900'
                            : 'border-sky-200/80 bg-white/60 text-slate-500 hover:bg-white'
                        }`}
                      >
                        q{toSubscript(qIdx)} {checked ? '✓' : ''}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <button
                  type="button"
                  onClick={() => setActiveStep(2)}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 hover:brightness-105 cursor-pointer"
                >
                  Next: Select Initial States →
                </button>
              </div>
            </section>
          )}

          {/* Step 2: Select Initial States */}
          {activeStep === 2 && (
            <section className="glass-panel rounded-3xl p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-bold text-slate-900">
                    Step 2: Select Initial States
                  </h3>
                  <p className="text-xs text-slate-600">
                    Initialize each qubit before your gate sequence executes.
                  </p>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      setConfig((prev) => ({
                        ...prev,
                        initial_states: Array(prev.num_qubits).fill('0'),
                      }))
                    }
                    className="rounded-lg border border-sky-200 bg-white/80 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-white cursor-pointer"
                  >
                    All |0⟩
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setConfig((prev) => ({
                        ...prev,
                        initial_states: Array(prev.num_qubits).fill('+'),
                      }))
                    }
                    className="rounded-lg border border-sky-200 bg-white/80 px-2.5 py-1 text-[11px] font-semibold text-sky-800 hover:bg-white cursor-pointer"
                  >
                    All |+⟩
                  </button>
                </div>
              </div>

              <div className="space-y-3">
                {config.initial_states.map((curState, qIdx) => (
                  <div
                    key={qIdx}
                    className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-3"
                  >
                    <span className="font-mono text-xs font-bold text-sky-800">
                      Qubit q{toSubscript(qIdx)}
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {INITIAL_STATE_OPTIONS.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => handleSetInitialState(qIdx, opt.id)}
                          className={`rounded-xl border px-3 py-1 font-mono text-xs font-semibold transition cursor-pointer ${
                            curState === opt.id
                              ? 'border-sky-500 bg-sky-500 text-white shadow-xs'
                              : 'border-sky-200 bg-white/85 text-slate-700 hover:bg-white'
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex justify-between pt-2">
                <button
                  type="button"
                  onClick={() => setActiveStep(1)}
                  className="rounded-xl border border-sky-200 bg-white/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  ← Previous
                </button>
                <button
                  type="button"
                  onClick={() => setActiveStep(3)}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 hover:brightness-105 cursor-pointer"
                >
                  Next: Build Circuit →
                </button>
              </div>
            </section>
          )}

          {/* Step 3: Build Circuit (Gate Palette + Circuit Builder) */}
          {activeStep === 3 && (
            <section className="glass-panel rounded-3xl p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-bold text-slate-900">
                    Step 3: Build Circuit
                  </h3>
                  <p className="text-xs text-slate-600">
                    Pick validated gates from the palette and arrange your gate sequence.
                  </p>
                </div>

                {/* Quick Presets */}
                <div className="flex flex-wrap gap-1.5">
                  {[
                    { id: 'bell', label: 'Bell Pair' },
                    { id: 'ghz3', label: '3Q GHZ' },
                    { id: 'interference', label: 'H-Z-H' },
                    { id: 'phase_s', label: 'S|+⟩ → |+i⟩' },
                  ].map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => applyPreset(p.id)}
                      className="rounded-lg border border-sky-200 bg-white/80 px-2.5 py-1 text-[11px] font-semibold text-sky-800 hover:bg-white cursor-pointer"
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Gate Palette */}
              <div className="space-y-2">
                <span className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Gate Palette
                </span>
                <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
                  {gatesList.map((g) => {
                    const incompatible = g.arity === 2 && config.num_qubits < 2;
                    const active = selectedGate === g.id;
                    return (
                      <button
                        key={g.id}
                        type="button"
                        disabled={incompatible}
                        title={
                          incompatible
                            ? `${g.id} requires at least 2 qubits`
                            : g.description
                        }
                        onClick={() => setSelectedGate(g.id)}
                        className={`rounded-2xl border p-2.5 text-left transition cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                          active
                            ? 'border-sky-500 bg-sky-100/90 text-sky-950 shadow-xs'
                            : 'border-sky-200/80 bg-white/75 text-slate-700 hover:bg-white'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-sm font-bold text-sky-800">
                            {g.id}
                          </span>
                          <span className="font-mono text-[10px] text-slate-500">
                            {g.arity}Q
                          </span>
                        </div>
                        <div className="mt-0.5 truncate text-[10px] text-slate-600">
                          {g.name}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Target / Control Selection + Add Gate */}
              <div className="glass-card flex flex-wrap items-end gap-3 rounded-2xl p-3.5">
                {selectedGateMeta.arity === 2 && (
                  <label className="space-y-1 text-xs">
                    <span className="block font-semibold text-slate-700">
                      {selectedGate === 'SWAP' ? 'Qubit A' : 'Control Qubit'}
                    </span>
                    <select
                      value={gateControl}
                      onChange={(e) => setGateControl(Number(e.target.value))}
                      className="rounded-xl border border-sky-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-900"
                    >
                      {Array.from({ length: config.num_qubits }, (_, i) => (
                        <option key={i} value={i}>
                          q{i}
                        </option>
                      ))}
                    </select>
                  </label>
                )}

                <label className="space-y-1 text-xs">
                  <span className="block font-semibold text-slate-700">
                    {selectedGate === 'SWAP' ? 'Qubit B' : 'Target Qubit'}
                  </span>
                  <select
                    value={gateTarget}
                    onChange={(e) => setGateTarget(Number(e.target.value))}
                    className="rounded-xl border border-sky-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-900"
                  >
                    {Array.from({ length: config.num_qubits }, (_, i) => (
                      <option key={i} value={i}>
                        q{i}
                      </option>
                    ))}
                  </select>
                </label>

                <button
                  type="button"
                  onClick={handleAddGate}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-4 py-2 text-xs font-bold text-white shadow-sm hover:brightness-105 cursor-pointer"
                >
                  + Add {selectedGate} Gate
                </button>

                <span className="ml-auto text-[11px] text-slate-600">
                  {selectedGateMeta.description}
                </span>
              </div>

              {/* Configured Gate Sequence */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Gate Sequence ({config.gate_sequence.length})
                  </span>
                  {config.gate_sequence.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        setConfig((prev) => ({ ...prev, gate_sequence: [] }))
                      }
                      className="text-xs font-semibold text-rose-700 hover:underline cursor-pointer"
                    >
                      Clear Sequence
                    </button>
                  )}
                </div>

                {config.gate_sequence.length === 0 ? (
                  <div className="glass-card rounded-2xl p-4 text-center text-xs text-slate-600">
                    No gates added yet — use the palette above or execute the initial state directly.
                  </div>
                ) : (
                  <ol className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                    {config.gate_sequence.map((op, idx) => (
                      <li
                        key={`${op.gate}-${idx}`}
                        className="glass-card flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs"
                      >
                        <div className="flex items-center gap-2.5 font-mono">
                          <span className="text-[11px] text-slate-500">#{idx + 1}</span>
                          <span className="rounded-md border border-sky-300 bg-sky-100 px-2 py-0.5 font-bold text-sky-900">
                            {op.gate}
                          </span>
                          <span className="text-slate-800">
                            {op.control !== null
                              ? `q${toSubscript(op.control)} → q${toSubscript(op.target)}`
                              : `q${toSubscript(op.target)}`}
                          </span>
                        </div>

                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => handleMoveGate(idx, -1)}
                            disabled={idx === 0}
                            className="rounded-lg border border-sky-200 bg-white/80 px-2 py-0.5 text-[11px] font-semibold text-slate-700 disabled:opacity-35 cursor-pointer"
                            title="Move earlier"
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            onClick={() => handleMoveGate(idx, 1)}
                            disabled={idx === config.gate_sequence.length - 1}
                            className="rounded-lg border border-sky-200 bg-white/80 px-2 py-0.5 text-[11px] font-semibold text-slate-700 disabled:opacity-35 cursor-pointer"
                            title="Move later"
                          >
                            ↓
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRemoveGate(idx)}
                            className="rounded-lg border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700 hover:bg-rose-100 cursor-pointer"
                            title="Remove gate"
                          >
                            ✕
                          </button>
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
              </div>

              <div className="flex justify-between pt-2">
                <button
                  type="button"
                  onClick={() => setActiveStep(2)}
                  className="rounded-xl border border-sky-200 bg-white/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  ← Previous
                </button>
                <button
                  type="button"
                  onClick={() => setActiveStep(4)}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 hover:brightness-105 cursor-pointer"
                >
                  Next: Execute Controls →
                </button>
              </div>
            </section>
          )}

          {/* Step 4: Execute */}
          {activeStep === 4 && (
            <section className="glass-panel rounded-3xl p-5 space-y-5">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Step 4: Execute Circuit
                </h3>
                <p className="text-xs text-slate-600">
                  Configure measurement basis, shot count, optional Kraus noise, and execute on Qiskit.
                </p>
              </div>

              {/* Measurement Basis */}
              <div className="space-y-2">
                <span className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Measurement Basis
                </span>
                <div className="grid grid-cols-3 gap-2">
                  {[
                    { id: 'Z', label: 'Z Basis (|0⟩, |1⟩)' },
                    { id: 'X', label: 'X Basis (|+⟩, |−⟩)' },
                    { id: 'Y', label: 'Y Basis (|+i⟩, |−i⟩)' },
                  ].map((b) => (
                    <button
                      key={b.id}
                      type="button"
                      onClick={() =>
                        setConfig((prev) => ({ ...prev, measurement_basis: b.id }))
                      }
                      className={`rounded-xl border px-3 py-2 text-xs font-semibold transition cursor-pointer ${
                        config.measurement_basis === b.id
                          ? 'border-indigo-500 bg-indigo-100 text-indigo-900'
                          : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                      }`}
                    >
                      {b.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Shots & Seed */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-12 sm:items-end">
                <div className="space-y-2 sm:col-span-8">
                  <span className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Measurement Shots
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {SHOT_PRESETS.map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => setConfig((prev) => ({ ...prev, shots: s }))}
                        className={`rounded-xl border px-2.5 py-1.5 font-mono text-xs font-semibold transition cursor-pointer ${
                          config.shots === s
                            ? 'border-sky-500 bg-sky-100 text-sky-900'
                            : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                        }`}
                      >
                        {s.toLocaleString()}
                      </button>
                    ))}
                    <input
                      type="number"
                      min={1}
                      max={100000}
                      value={config.shots}
                      onChange={(e) =>
                        setConfig((prev) => ({
                          ...prev,
                          shots: Math.max(1, Math.min(100000, Number(e.target.value) || 1)),
                        }))
                      }
                      aria-label="Custom shot count"
                      className="w-24 rounded-xl border border-sky-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
                    />
                  </div>
                </div>

                <div className="space-y-2 sm:col-span-4">
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Seed (optional)
                  </label>
                  <input
                    type="number"
                    min={0}
                    placeholder="Random"
                    value={config.seed ?? ''}
                    onChange={(e) =>
                      setConfig((prev) => ({
                        ...prev,
                        seed: e.target.value === '' ? null : Math.max(0, Number(e.target.value)),
                      }))
                    }
                    className="w-full rounded-xl border border-sky-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-900"
                  />
                </div>
              </div>

              {/* Optional Noise Channel */}
              <div className="glass-card rounded-2xl p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-xs font-bold text-slate-900">
                      Optional Kraus Noise Channel
                    </div>
                    <div className="text-[11px] text-slate-600">
                      Simulate hardware decoherence after every gate operation.
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      setConfig((prev) => ({
                        ...prev,
                        noise: { ...prev.noise, enabled: !prev.noise.enabled },
                      }))
                    }
                    className={`rounded-full border px-3 py-1 text-xs font-semibold transition cursor-pointer ${
                      config.noise.enabled
                        ? 'border-rose-400 bg-rose-100 text-rose-900'
                        : 'border-sky-200 bg-white text-slate-600'
                    }`}
                  >
                    {config.noise.enabled ? 'Noise Enabled' : 'Ideal (No Noise)'}
                  </button>
                </div>

                {config.noise.enabled && (
                  <div className="grid grid-cols-1 gap-3 border-t border-sky-200/70 pt-3 sm:grid-cols-2 sm:items-end">
                    <label className="space-y-1 text-xs">
                      <span className="block font-semibold text-slate-700">Channel</span>
                      <select
                        value={config.noise.channel}
                        onChange={(e) =>
                          setConfig((prev) => ({
                            ...prev,
                            noise: { ...prev.noise, channel: e.target.value },
                          }))
                        }
                        className="w-full rounded-xl border border-sky-200 bg-white px-3 py-1.5 text-xs text-slate-900"
                      >
                        {noiseChannels.map((ch) => (
                          <option key={ch.id} value={ch.id}>
                            {ch.name}
                          </option>
                        ))}
                      </select>
                    </label>

                    <div className="space-y-1 text-xs">
                      <div className="flex justify-between">
                        <span className="font-semibold text-slate-700">Strength</span>
                        <span className="font-mono font-bold text-rose-700">
                          {config.noise.probability.toFixed(2)}
                        </span>
                      </div>
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={config.noise.probability}
                        onChange={(e) =>
                          setConfig((prev) => ({
                            ...prev,
                            noise: {
                              ...prev.noise,
                              probability: Number(e.target.value),
                            },
                          }))
                        }
                        className="w-full accent-rose-500 cursor-pointer"
                      />
                    </div>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setActiveStep(3)}
                  className="rounded-xl border border-sky-200 bg-white/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  ← Previous
                </button>
                <button
                  type="button"
                  onClick={handleExecute}
                  disabled={busy}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-teal-500 px-6 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/25 transition hover:brightness-105 disabled:opacity-50 cursor-pointer"
                >
                  {busy ? 'Executing on Qiskit…' : '▶ Execute Circuit'}
                </button>
              </div>
            </section>
          )}

          {/* Step 5: Inspect Results */}
          {activeStep === 5 && executionResult && (
            <div className="flex flex-col gap-5">
              {/* Summary Metrics */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="glass-panel rounded-3xl p-4">
                  <div className="text-[11px] uppercase tracking-wider text-slate-600">State</div>
                  <div
                    className={`mt-1 text-lg font-bold ${
                      finalState.is_pure ? 'text-sky-700' : 'text-amber-700'
                    }`}
                  >
                    {finalState.is_pure ? 'Pure |ψ⟩' : 'Mixed ρ'}
                  </div>
                </div>
                <div className="glass-panel rounded-3xl p-4">
                  <div className="text-[11px] uppercase tracking-wider text-slate-600">Purity</div>
                  <div className="mt-1 font-mono text-xl font-bold text-slate-900">
                    {finalState.purity.toFixed(4)}
                  </div>
                </div>
                <div className="glass-panel rounded-3xl p-4">
                  <div className="text-[11px] uppercase tracking-wider text-slate-600">Basis / Shots</div>
                  <div className="mt-1 font-mono text-lg font-bold text-indigo-700">
                    {measurement.basis} · {measurement.shots.toLocaleString()}
                  </div>
                </div>
                <div className="glass-panel rounded-3xl p-4">
                  <div className="text-[11px] uppercase tracking-wider text-slate-600">
                    {executionResult.noise_summary ? 'Fidelity' : 'TVD'}
                  </div>
                  <div className="mt-1 font-mono text-xl font-bold text-teal-700">
                    {executionResult.noise_summary
                      ? executionResult.noise_summary.state_fidelity.toFixed(4)
                      : measurement.total_variation_distance.toFixed(4)}
                  </div>
                </div>
              </div>

              {/* Probability Histogram */}
              <section className="glass-panel rounded-3xl p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Probability Histogram ({measurement.sampler_backend})
                  </h3>
                  <div className="flex items-center gap-3 text-xs text-slate-700">
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" /> Theoretical
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2.5 w-2.5 rounded-sm bg-teal-500" /> Observed
                    </span>
                  </div>
                </div>

                <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1">
                  {outcomes.map((o) => (
                    <div key={o.binary} className="glass-card rounded-2xl p-3 space-y-1.5">
                      <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-xs">
                        <span className="font-bold text-slate-900">{o.ket}</span>
                        <span className="text-slate-700">
                          {o.observed_count} / {measurement.shots} · Theo:{' '}
                          <strong className="text-sky-700">
                            {(o.theoretical_probability * 100).toFixed(1)}%
                          </strong>{' '}
                          vs Obs:{' '}
                          <strong className="text-teal-700">
                            {(o.observed_frequency * 100).toFixed(1)}%
                          </strong>
                        </span>
                      </div>
                      <div className="space-y-1">
                        <div className="h-2 w-full overflow-hidden rounded-full bg-sky-100">
                          <div
                            className="h-full rounded-full bg-sky-500"
                            style={{
                              width: `${Math.max(
                                (o.theoretical_probability / maxHistogramScale) * 100,
                                o.theoretical_probability > 0 ? 1.5 : 0
                              )}%`,
                            }}
                          />
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-teal-100">
                          <div
                            className="h-full rounded-full bg-teal-500"
                            style={{
                              width: `${Math.max(
                                (o.observed_frequency / maxHistogramScale) * 100,
                                o.observed_count > 0 ? 1.5 : 0
                              )}%`,
                            }}
                          />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* Statevector Inspector */}
              <section className="glass-panel rounded-3xl p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Statevector &amp; Basis Inspector
                  </h3>
                  <span className="font-mono text-[11px] text-slate-600">
                    {finalState.non_zero_basis_states} active of {finalState.total_basis_states} states
                  </span>
                </div>

                <div className="glass-card max-h-64 overflow-auto rounded-2xl">
                  <table className="w-full border-collapse text-left font-mono text-xs">
                    <thead className="sticky top-0 bg-sky-100/95 text-[11px] uppercase text-slate-700">
                      <tr>
                        <th className="px-3 py-2">Ket</th>
                        <th className="px-3 py-2 text-right">Re(α)</th>
                        <th className="px-3 py-2 text-right">Im(α)</th>
                        <th className="px-3 py-2 text-right">Phase</th>
                        <th className="px-3 py-2 text-right">Prob</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-sky-200/70">
                      {finalState.basis_states
                        .filter((b) => b.probability > 1e-12 || finalState.basis_states.length <= 16)
                        .map((b) => (
                          <tr
                            key={b.index}
                            className={
                              b.probability > 1e-12
                                ? 'bg-white/75 text-slate-900'
                                : 'text-slate-400'
                            }
                          >
                            <td className="px-3 py-1.5 font-semibold text-sky-800">{b.ket}</td>
                            <td className="px-3 py-1.5 text-right">{formatNum(b.amplitude_real)}</td>
                            <td className="px-3 py-1.5 text-right">{formatNum(b.amplitude_imag)}</td>
                            <td className="px-3 py-1.5 text-right">
                              {b.phase_radians !== null ? formatNum(b.phase_radians, 3) : '—'}
                            </td>
                            <td className="px-3 py-1.5 text-right font-semibold text-teal-700">
                              {(b.probability * 100).toFixed(2)}%
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>

                {/* Per-qubit reduced Bloch vectors */}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {(executionResult.qubit_bloch_states || []).map((qb) => (
                    <div
                      key={qb.qubit_index}
                      className="glass-card rounded-xl px-3 py-2 font-mono text-[11px]"
                    >
                      <div className="flex items-center justify-between font-semibold text-slate-900">
                        <span>{qb.qubit_label}</span>
                        <span className="text-sky-700">{qb.state_label}</span>
                      </div>
                      <div className="mt-0.5 text-slate-600">
                        (⟨X⟩={qb.coordinates.x.toFixed(2)}, ⟨Y⟩={qb.coordinates.y.toFixed(2)}, ⟨Z⟩=
                        {qb.coordinates.z.toFixed(2)}) · Purity {qb.purity.toFixed(3)}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              <div className="flex justify-between">
                <button
                  type="button"
                  onClick={() => setActiveStep(4)}
                  className="rounded-xl border border-sky-200 bg-white/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  ← Reconfigure &amp; Rerun
                </button>
                <button
                  type="button"
                  onClick={() => setActiveStep(6)}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 hover:brightness-105 cursor-pointer"
                >
                  Next: Save Experiment →
                </button>
              </div>
            </div>
          )}

          {/* Step 6: Save Experiment */}
          {activeStep === 6 && (
            <section className="glass-panel rounded-3xl p-5 space-y-4">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Step 6: Save Experiment
                </h3>
                <p className="text-xs text-slate-600">
                  Save this experiment configuration and execution results to reopen or compare later.
                </p>
              </div>

              <div className="space-y-3">
                <label className="block space-y-1 text-xs">
                  <span className="font-semibold text-slate-700">Experiment Name</span>
                  <input
                    type="text"
                    maxLength={80}
                    value={expName}
                    onChange={(e) => setExpName(e.target.value)}
                    className="w-full rounded-xl border border-sky-200 bg-white/90 px-3.5 py-2 text-sm text-slate-900 focus:border-sky-400 focus:outline-none"
                  />
                </label>

                <label className="block space-y-1 text-xs">
                  <span className="font-semibold text-slate-700">Notes / Hypothesis</span>
                  <textarea
                    rows={3}
                    maxLength={400}
                    value={expDescription}
                    onChange={(e) => setExpDescription(e.target.value)}
                    className="w-full rounded-xl border border-sky-200 bg-white/90 px-3.5 py-2 text-xs text-slate-900 focus:border-sky-400 focus:outline-none"
                  />
                </label>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setActiveStep(executionResult ? 5 : 4)}
                  className="rounded-xl border border-sky-200 bg-white/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  ← Back
                </button>

                <div className="flex flex-wrap gap-2">
                  {activeExperimentId && (
                    <button
                      type="button"
                      onClick={() => handleSaveExperiment(true)}
                      disabled={busy}
                      className="rounded-xl border border-sky-300 bg-white/85 px-4 py-2.5 text-xs font-semibold text-sky-900 hover:bg-white disabled:opacity-50 cursor-pointer"
                    >
                      Save as New Copy
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleSaveExperiment(false)}
                    disabled={busy}
                    className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 hover:brightness-105 disabled:opacity-50 cursor-pointer"
                  >
                    {busy
                      ? 'Saving…'
                      : activeExperimentId
                      ? 'Update & Run Saved'
                      : 'Save & Execute'}
                  </button>
                </div>
              </div>

              {runHistory.length > 0 && (
                <div className="border-t border-sky-200/70 pt-3 space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Run History ({runHistory.length})
                  </div>
                  <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                    {runHistory.map((r) => (
                      <div
                        key={r.run_number}
                        className="glass-card flex items-center justify-between rounded-xl px-3 py-1.5 font-mono text-[11px] text-slate-700"
                      >
                        <span>
                          Run #{r.run_number} · {r.measurement_basis} ({r.shots} shots)
                        </span>
                        <span>
                          Purity {r.purity.toFixed(3)} · Top {r.top_outcome || '—'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}
        </div>

        {/* Right Column: Live Circuit Preview & Experiment History */}
        <div className="flex flex-col gap-5 lg:col-span-5">
          {/* Live Circuit Preview */}
          <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Circuit Preview
                </h3>
                <div className="mt-0.5 flex flex-wrap gap-2.5 font-mono text-[11px] text-slate-600">
                  <span>Qubits: {config.num_qubits}</span>
                  <span>Gates: {config.gate_sequence.length}</span>
                  <span>Depth: {previewData?.total_depth ?? 0}</span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setShowAscii((v) => !v)}
                className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1 text-[11px] font-semibold text-sky-800 hover:bg-white cursor-pointer"
              >
                {showAscii ? 'Hide ASCII' : 'Qiskit ASCII'}
              </button>
            </div>

            <div className="glass-card overflow-x-auto rounded-2xl p-3">
              <CircuitPreviewSvg
                numQubits={config.num_qubits}
                initialStates={config.initial_states}
                operations={config.gate_sequence}
              />
            </div>

            {showAscii && previewData?.circuit_diagram && (
              <pre className="max-h-48 overflow-auto rounded-2xl border border-sky-300/60 bg-sky-950/90 p-3 font-mono text-[11px] leading-relaxed text-cyan-200 shadow-inner">
                {previewData.circuit_diagram}
              </pre>
            )}

            <button
              type="button"
              onClick={handleExecute}
              disabled={busy}
              className="w-full rounded-xl bg-gradient-to-r from-sky-500 to-teal-500 px-4 py-2 text-xs font-bold text-white shadow-sm shadow-sky-500/20 hover:brightness-105 disabled:opacity-50 cursor-pointer"
            >
              {busy ? 'Executing…' : '▶ Quick Execute Circuit'}
            </button>
          </section>

          {/* Experiment History */}
          <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                Experiment History
              </h3>
              <span className="rounded-full border border-sky-200 bg-white/80 px-2.5 py-0.5 font-mono text-[11px] font-medium text-sky-800">
                {savedExperiments.length} saved
              </span>
            </div>

            {savedExperiments.length === 0 ? (
              <div className="glass-card rounded-2xl p-4 text-center text-xs text-slate-600">
                No saved experiments yet. Complete Step 6 to save experiments for reopening and comparison.
              </div>
            ) : (
              <ul className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {savedExperiments.map((exp) => {
                  const isChecked = compareIds.includes(exp.experiment_id);
                  const isCurrent = activeExperimentId === exp.experiment_id;
                  return (
                    <li
                      key={exp.experiment_id}
                      className={`glass-card rounded-2xl p-3 space-y-2 ${
                        isCurrent ? 'border-sky-400 bg-sky-50/90' : ''
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="truncate text-xs font-bold text-slate-900">
                            {exp.name}
                          </div>
                          <div className="mt-0.5 font-mono text-[10px] text-slate-600">
                            {exp.num_qubits}Q · {exp.gate_count} gates · {exp.measurement_basis}-basis ·{' '}
                            {exp.noise_enabled ? `Noise (${exp.noise_channel})` : 'Ideal'}
                            {exp.purity !== null ? ` · Purity ${exp.purity.toFixed(3)}` : ''}
                          </div>
                        </div>

                        <label className="inline-flex shrink-0 items-center gap-1 text-[11px] font-medium text-slate-700 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => toggleCompareId(exp.experiment_id)}
                            className="accent-indigo-600 cursor-pointer"
                          />
                          Compare
                        </label>
                      </div>

                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => handleReopenExperiment(exp.experiment_id)}
                          className="rounded-lg border border-sky-200 bg-white/85 px-2.5 py-1 text-[11px] font-semibold text-sky-800 hover:bg-white cursor-pointer"
                        >
                          Reopen
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteExperiment(exp.experiment_id)}
                          className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100 cursor-pointer"
                        >
                          Delete
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      </div>

      {/* Comparison Results Panel */}
      {showComparePanel && comparisonData && (
        <section className="glass-panel rounded-3xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Experiment Comparison ({comparisonData.count} Experiments)
              </h3>
              <p className="text-xs text-slate-600">
                Side-by-side comparison of circuit complexity, purity, state fidelity, and outcome distributions.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowComparePanel(false)}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
            >
              Close Comparison
            </button>
          </div>

          <div className="glass-card overflow-x-auto rounded-2xl">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-sky-100/90 text-[11px] uppercase text-slate-700">
                <tr>
                  <th className="px-3 py-2.5">Experiment</th>
                  <th className="px-3 py-2.5">Qubits</th>
                  <th className="px-3 py-2.5">Gates / Depth</th>
                  <th className="px-3 py-2.5">Basis</th>
                  <th className="px-3 py-2.5">Noise</th>
                  <th className="px-3 py-2.5 text-right">Purity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-200/70">
                {comparisonData.experiments.map((item) => (
                  <tr key={item.experiment_id} className="text-slate-800">
                    <td className="px-3 py-2 font-semibold text-slate-900">{item.name}</td>
                    <td className="px-3 py-2 font-mono">{item.num_qubits}</td>
                    <td className="px-3 py-2 font-mono">
                      {item.gate_count} / {item.depth}
                    </td>
                    <td className="px-3 py-2 font-mono">{item.measurement_basis}</td>
                    <td className="px-3 py-2">
                      {item.noise_enabled
                        ? `${item.noise_channel} (${item.noise_probability})`
                        : 'Ideal'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono font-semibold text-sky-800">
                      {item.purity.toFixed(4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pairwise State Fidelity & TVD */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {comparisonData.pairwise.map((p, idx) => (
              <div key={idx} className="glass-card rounded-2xl p-3.5 text-xs space-y-1">
                <div className="font-bold text-slate-900">
                  {p.experiment_a_name} vs {p.experiment_b_name}
                </div>
                <div className="font-mono text-[11px] text-slate-700">
                  TVD: <strong>{p.total_variation_distance.toFixed(4)}</strong> ·{' '}
                  {p.same_qubit_count && p.state_fidelity !== null
                    ? `State Fidelity: ${p.state_fidelity.toFixed(4)}`
                    : 'Different qubit counts (fidelity N/A)'}
                </div>
              </div>
            ))}
          </div>

          {/* Outcome Distribution Comparison */}
          <div className="space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-700">
              Outcome Probability Comparison
            </div>
            <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
              {comparisonData.outcome_keys.map((key) => (
                <div key={key} className="glass-card rounded-xl p-2.5 space-y-1">
                  <div className="font-mono text-xs font-bold text-slate-900">|{key}⟩</div>
                  {comparisonData.experiments.map((item) => {
                    const p = item.theoretical_probabilities[key] || 0;
                    return (
                      <div key={item.experiment_id} className="flex items-center gap-2 text-[11px]">
                        <span className="w-36 truncate font-medium text-slate-700">
                          {item.name}
                        </span>
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-sky-100">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-sky-500 to-indigo-500"
                            style={{ width: `${p * 100}%` }}
                          />
                        </div>
                        <span className="w-12 text-right font-mono font-semibold text-sky-800">
                          {(p * 100).toFixed(1)}%
                        </span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
