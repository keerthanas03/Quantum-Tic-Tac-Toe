import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchReplay, fetchReplayEvent, fetchReplays } from '../api';
import BoardCell, { toSubscript } from './BoardCell';
import EntanglementGraph from './EntanglementGraph';

const SPEED_OPTIONS = [
  { label: '0.5×', ms: 2000 },
  { label: '1×', ms: 1200 },
  { label: '1.5×', ms: 800 },
  { label: '2×', ms: 500 },
  { label: '4×', ms: 260 },
];

const EVENT_TYPE_META = {
  player_turn: {
    label: 'Turn',
    badgeClass: 'border-sky-400/60 bg-sky-100/90 text-sky-800',
  },
  move_selection: {
    label: 'Selection',
    badgeClass: 'border-indigo-400/60 bg-indigo-100/90 text-indigo-800',
  },
  gate_operation: {
    label: 'Gate Op',
    badgeClass: 'border-cyan-400/60 bg-cyan-100/90 text-cyan-800',
  },
  entanglement_change: {
    label: 'Entangled',
    badgeClass: 'border-violet-400/60 bg-violet-100/90 text-violet-800',
  },
  cycle_detected: {
    label: 'Cycle',
    badgeClass: 'border-amber-400/75 bg-amber-100/90 text-amber-800',
  },
  measurement: {
    label: 'Measure',
    badgeClass: 'border-amber-400/75 bg-amber-100/90 text-amber-900',
  },
  collapse_result: {
    label: 'Collapse',
    badgeClass: 'border-orange-400/70 bg-orange-100/90 text-orange-900',
  },
  game_win: {
    label: 'Win',
    badgeClass: 'border-teal-400/70 bg-teal-100/90 text-teal-800',
  },
  game_draw: {
    label: 'Draw',
    badgeClass: 'border-amber-400/70 bg-amber-100/90 text-amber-800',
  },
};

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

function HistoricalCircuitDiagram({ circuitSnapshot, showAscii, onToggleAscii }) {
  const operations = useMemo(() => circuitSnapshot?.operations || [], [circuitSnapshot]);
  const activeOpNum = circuitSnapshot?.active_operation_number ?? null;

  const wireQubits = useMemo(() => {
    const used = new Set();
    for (const op of operations) {
      for (const q of op.affected_qubits || []) used.add(q);
    }
    if (used.size === 0) return [0, 1, 9];
    return Array.from(used).sort((a, b) => a - b);
  }, [operations]);

  const hasMeasurements = useMemo(
    () => operations.some((op) => !op.is_unitary),
    [operations]
  );

  const labelWidth = 60;
  const colWidth = 52;
  const rowHeight = 38;
  const topPad = 24;
  const totalRows = wireQubits.length + (hasMeasurements ? 1 : 0);
  const svgWidth = Math.max(420, labelWidth + (operations.length + 1) * colWidth);
  const svgHeight = topPad + totalRows * rowHeight + 14;

  const wireYMap = new Map(wireQubits.map((qIdx, rowIdx) => [qIdx, topPad + rowIdx * rowHeight]));
  const classicalWireY = topPad + wireQubits.length * rowHeight;
  const formatQubitLabel = (qIdx) => (qIdx < 9 ? `q${qIdx}` : `m${qIdx - 9}`);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-slate-600">
          <span>Qubits: {circuitSnapshot?.num_qubits ?? 0}</span>
          <span>Classical bits: {circuitSnapshot?.num_clbits ?? 0}</span>
          <span>Depth: {circuitSnapshot?.depth ?? 0}</span>
          <span>Ops: {operations.length}</span>
        </div>
        <button
          type="button"
          onClick={onToggleAscii}
          className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1 text-[11px] font-semibold text-sky-800 transition hover:bg-white cursor-pointer"
        >
          {showAscii ? 'Hide Qiskit ASCII' : 'Show Qiskit ASCII'}
        </button>
      </div>

      <div className="glass-card overflow-x-auto rounded-2xl p-3">
        {operations.length === 0 ? (
          <div className="py-6 text-center text-xs text-slate-600">
            Initial ground state |0…0⟩ — zero gates applied yet at this point in the game.
          </div>
        ) : (
          <svg
            width={svgWidth}
            height={svgHeight}
            viewBox={`0 0 ${svgWidth} ${svgHeight}`}
            className="select-none"
            role="img"
            aria-label="Historical Qiskit quantum circuit at selected timeline event"
          >
            {operations.map((op, idx) => {
              const cx = labelWidth + idx * colWidth + colWidth / 2;
              const isActive = activeOpNum !== null && op.operation_number === activeOpNum;
              return (
                <g key={`col-${op.operation_number}`}>
                  <rect
                    x={cx - 20}
                    y={6}
                    width={40}
                    height={svgHeight - 12}
                    rx="7"
                    fill={
                      isActive
                        ? op.is_unitary
                          ? 'rgba(14, 165, 233, 0.14)'
                          : 'rgba(245, 158, 11, 0.16)'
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
                    y={16}
                    textAnchor="middle"
                    fill={isActive ? '#0f2942' : '#64748b'}
                    fontSize="9.5"
                    fontWeight="700"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    #{op.operation_number}
                  </text>
                </g>
              );
            })}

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
                    fontSize="11.5"
                    fontWeight="700"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {formatQubitLabel(qIdx)}
                  </text>
                  <line
                    x1={labelWidth - 8}
                    y1={y}
                    x2={svgWidth - 14}
                    y2={y}
                    stroke="#94a3b8"
                    strokeWidth="1.5"
                  />
                </g>
              );
            })}

            {hasMeasurements && (
              <g>
                <text
                  x={10}
                  y={classicalWireY}
                  dominantBaseline="central"
                  fill="#b45309"
                  fontSize="11.5"
                  fontWeight="700"
                  fontFamily="JetBrains Mono, monospace"
                >
                  c[0..8]
                </text>
                <line
                  x1={labelWidth - 8}
                  y1={classicalWireY - 2}
                  x2={svgWidth - 14}
                  y2={classicalWireY - 2}
                  stroke="#d97706"
                  strokeWidth="1.2"
                />
                <line
                  x1={labelWidth - 8}
                  y1={classicalWireY + 2}
                  x2={svgWidth - 14}
                  y2={classicalWireY + 2}
                  stroke="#d97706"
                  strokeWidth="1.2"
                />
              </g>
            )}

            {operations.map((op, idx) => {
              const cx = labelWidth + idx * colWidth + colWidth / 2;
              const isActive = activeOpNum !== null && op.operation_number === activeOpNum;
              const targetY = wireYMap.get(op.target_qubit);

              if (op.gate_name === 'CX' && op.control_qubit !== null) {
                const controlY = wireYMap.get(op.control_qubit);
                return (
                  <g key={`op-${op.operation_number}`}>
                    <line
                      x1={cx}
                      y1={controlY}
                      x2={cx}
                      y2={targetY}
                      stroke={isActive ? '#0284c7' : '#38bdf8'}
                      strokeWidth={isActive ? 2.6 : 2}
                    />
                    <circle cx={cx} cy={controlY} r="5" fill="#0284c7" />
                    <circle
                      cx={cx}
                      cy={targetY}
                      r="11"
                      fill="#ffffff"
                      stroke={isActive ? '#0369a1' : '#0284c7'}
                      strokeWidth={isActive ? 2.5 : 1.9}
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
                  </g>
                );
              }

              if (op.gate_name === 'MEASURE') {
                return (
                  <g key={`op-${op.operation_number}`}>
                    <line
                      x1={cx}
                      y1={targetY + 12}
                      x2={cx}
                      y2={classicalWireY}
                      stroke="#d97706"
                      strokeWidth="1.5"
                      strokeDasharray="3 2"
                    />
                    <rect
                      x={cx - 13}
                      y={targetY - 12}
                      width="26"
                      height="24"
                      rx="5"
                      fill="#fef3c7"
                      stroke={isActive ? '#b45309' : '#d97706'}
                      strokeWidth={isActive ? 2.5 : 1.6}
                    />
                    <text
                      x={cx}
                      y={targetY}
                      textAnchor="middle"
                      dominantBaseline="central"
                      fill="#92400e"
                      fontSize="10.5"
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
                <g key={`op-${op.operation_number}`}>
                  <rect
                    x={cx - 13}
                    y={targetY - 12}
                    width="26"
                    height="24"
                    rx="5"
                    fill={isH ? '#e0f2fe' : '#e0e7ff'}
                    stroke={isActive ? '#0369a1' : isH ? '#0284c7' : '#4f46e5'}
                    strokeWidth={isActive ? 2.5 : 1.6}
                  />
                  <text
                    x={cx}
                    y={targetY}
                    textAnchor="middle"
                    dominantBaseline="central"
                    fill={isH ? '#075985' : '#3730a3'}
                    fontSize="11"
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

      {showAscii && circuitSnapshot?.circuit && (
        <pre className="max-h-56 overflow-auto rounded-2xl border border-sky-300/60 bg-sky-950/90 p-3.5 font-mono text-[11px] leading-relaxed text-cyan-200 shadow-inner">
          {circuitSnapshot.circuit}
        </pre>
      )}
    </div>
  );
}

export default function GameReplayPage({ activeGameId, moveCount, onBackToBoard }) {
  const [availableGames, setAvailableGames] = useState([]);
  const [selectedGameId, setSelectedGameId] = useState('');
  const [replay, setReplay] = useState(null);
  const [timelineMode, setTimelineMode] = useState('moves'); // 'moves' | 'events'
  const [currentEventIndex, setCurrentEventIndex] = useState(0);
  const [quantumStateCache, setQuantumStateCache] = useState({});
  const [loadingReplay, setLoadingReplay] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speedMs, setSpeedMs] = useState(1200);
  const [showAscii, setShowAscii] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const playTimerRef = useRef(null);

  const effectiveGameId =
    selectedGameId || activeGameId || availableGames[availableGames.length - 1]?.game_id || '';

  const stopPlayback = useCallback(() => {
    if (playTimerRef.current !== null) {
      clearInterval(playTimerRef.current);
      playTimerRef.current = null;
    }
    setIsPlaying(false);
  }, []);

  const loadReplayListAndData = useCallback(
    async (targetId) => {
      setLoadingReplay(true);
      setErrorMsg('');
      try {
        const listData = await fetchReplays();
        const list = listData?.replays || [];
        setAvailableGames(list);

        const resolvedId = targetId || activeGameId || list[list.length - 1]?.game_id || '';
        if (!resolvedId) {
          setReplay(null);
          return;
        }

        const replayData = await fetchReplay(resolvedId);
        setReplay(replayData);
        setQuantumStateCache({});
        setCurrentEventIndex((prev) => {
          const maxIdx = Math.max(0, (replayData.events?.length || 1) - 1);
          return Math.min(prev, maxIdx);
        });
      } catch (err) {
        setErrorMsg(err.message || 'Unable to load game replay timeline.');
      } finally {
        setLoadingReplay(false);
      }
    },
    [activeGameId]
  );

  useEffect(() => {
    let active = true;
    const target = selectedGameId || activeGameId;
    (async () => {
      if (!active) return;
      await loadReplayListAndData(target);
    })();
    return () => {
      active = false;
      if (playTimerRef.current !== null) {
        clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
    };
  }, [selectedGameId, activeGameId, moveCount, loadReplayListAndData]);

  const events = useMemo(() => replay?.events || [], [replay]);
  const milestones = useMemo(() => replay?.move_milestones || [], [replay]);

  const currentEvent = useMemo(
    () => events[currentEventIndex] || null,
    [events, currentEventIndex]
  );

  const currentMilestonePos = useMemo(() => {
    if (milestones.length === 0) return 0;
    let found = 0;
    for (let i = 0; i < milestones.length; i += 1) {
      if (
        currentEventIndex >= milestones[i].start_event_index &&
        currentEventIndex <= milestones[i].end_event_index
      ) {
        found = i;
        break;
      }
    }
    return found;
  }, [milestones, currentEventIndex]);

  const currentStateKey =
    replay && currentEvent && replay.mode === 'quantum'
      ? `${replay.game_id}:${currentEventIndex}:${moveCount}`
      : '';

  const hasCachedState = Boolean(
    currentStateKey && Object.prototype.hasOwnProperty.call(quantumStateCache, currentStateKey)
  );

  useEffect(() => {
    if (!currentStateKey || !replay || hasCachedState) {
      return;
    }

    let cancelled = false;
    fetchReplayEvent(replay.game_id, currentEventIndex, true)
      .then((detail) => {
        if (cancelled) return;
        const qState = detail?.quantum_state || null;
        setQuantumStateCache((prev) => ({ ...prev, [currentStateKey]: qState }));
      })
      .catch(() => {
        if (!cancelled) {
          setQuantumStateCache((prev) => ({ ...prev, [currentStateKey]: null }));
        }
      });

    return () => {
      cancelled = true;
    };
  }, [currentStateKey, replay, currentEventIndex, hasCachedState]);

  const quantumState = hasCachedState ? quantumStateCache[currentStateKey] : null;
  const loadingState = Boolean(currentStateKey) && !hasCachedState;

  const stepNext = useCallback(() => {
    if (events.length === 0) return false;
    if (timelineMode === 'moves' && milestones.length > 0) {
      if (currentMilestonePos >= milestones.length - 1) {
        return false;
      }
      setCurrentEventIndex(milestones[currentMilestonePos + 1].event_index);
      return currentMilestonePos + 1 < milestones.length - 1;
    }
    if (currentEventIndex >= events.length - 1) {
      return false;
    }
    setCurrentEventIndex((prev) => Math.min(events.length - 1, prev + 1));
    return currentEventIndex + 1 < events.length - 1;
  }, [events.length, timelineMode, milestones, currentMilestonePos, currentEventIndex]);

  const stepPrevious = useCallback(() => {
    if (events.length === 0) return;
    if (timelineMode === 'moves' && milestones.length > 0) {
      const targetPos = Math.max(0, currentMilestonePos - 1);
      setCurrentEventIndex(milestones[targetPos].event_index);
      return;
    }
    setCurrentEventIndex((prev) => Math.max(0, prev - 1));
  }, [events.length, timelineMode, milestones, currentMilestonePos]);

  useEffect(() => {
    if (!isPlaying || events.length === 0) return;
    playTimerRef.current = setInterval(() => {
      const hasMore = stepNext();
      if (!hasMore) {
        stopPlayback();
      }
    }, speedMs);

    return () => {
      if (playTimerRef.current !== null) {
        clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
    };
  }, [isPlaying, speedMs, stepNext, stopPlayback, events.length]);

  const handleTogglePlay = () => {
    if (isPlaying) {
      stopPlayback();
      return;
    }
    if (timelineMode === 'moves' && milestones.length > 0) {
      if (currentMilestonePos >= milestones.length - 1) {
        setCurrentEventIndex(milestones[0].event_index);
      }
    } else if (currentEventIndex >= events.length - 1) {
      setCurrentEventIndex(0);
    }
    setIsPlaying(true);
  };

  const handleJumpToStart = () => {
    stopPlayback();
    setCurrentEventIndex(0);
  };

  const handleJumpToEnd = () => {
    stopPlayback();
    if (events.length > 0) {
      setCurrentEventIndex(events.length - 1);
    }
  };

  const snapshot = currentEvent?.snapshot || null;
  const isCycleEvent =
    currentEvent?.event_type === 'cycle_detected' ||
    currentEvent?.event_type === 'measurement';

  const collapsingEdges = useMemo(() => {
    if (!snapshot || !isCycleEvent) return [];
    const compSet = new Set(snapshot.component_nodes || []);
    const cycleSet = new Set(snapshot.cycle_nodes || []);
    return (snapshot.graph?.edges || [])
      .filter((e) => compSet.has(e.source) && compSet.has(e.target))
      .map((e) => ({
        ...e,
        isCycleEdge: cycleSet.has(e.source) && cycleSet.has(e.target),
      }));
  }, [snapshot, isCycleEvent]);

  const highlightSet = useMemo(
    () => new Set(snapshot?.highlighted_cells || []),
    [snapshot]
  );
  const winningSet = useMemo(
    () => new Set(snapshot?.winning_line || []),
    [snapshot]
  );
  const cycleFlashSet = useMemo(
    () =>
      new Set(
        currentEvent?.event_type === 'cycle_detected' ||
        currentEvent?.event_type === 'measurement' ||
        currentEvent?.event_type === 'collapse_result'
          ? snapshot?.highlighted_cells || []
          : []
      ),
    [currentEvent, snapshot]
  );

  const eventMeta =
    EVENT_TYPE_META[currentEvent?.event_type] || EVENT_TYPE_META.player_turn;
  const activeCollapse =
    currentEvent?.event_type === 'collapse_result' ||
    currentEvent?.event_type === 'measurement'
      ? {
          bitstring:
            currentEvent?.details?.bitstring || snapshot?.recorded_bitstring || '',
          cycle_nodes:
            currentEvent?.details?.cycle_nodes || snapshot?.cycle_nodes || [],
          component_nodes:
            currentEvent?.details?.component_nodes || snapshot?.component_nodes || [],
          measured_bits: currentEvent?.details?.measured_bits || {},
          collapsed_cells: currentEvent?.details?.collapsed_cells || {},
        }
      : snapshot?.last_collapse || null;

  const atStart =
    timelineMode === 'moves' ? currentMilestonePos === 0 : currentEventIndex === 0;
  const atEnd =
    timelineMode === 'moves'
      ? currentMilestonePos >= milestones.length - 1
      : currentEventIndex >= events.length - 1;

  return (
    <div className="flex flex-col gap-5">
      {/* Header & Game Session Picker */}
      <section className="glass-panel flex flex-col gap-3 rounded-3xl px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-lg sm:text-xl font-bold text-slate-900">
              Game Replay &amp; Quantum Timeline
            </h2>
            <span className="rounded-full border border-teal-400/60 bg-teal-100/80 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-teal-800">
              Immutable Snapshots · Non-Mutating
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Review every move, gate operation, entanglement link, cycle detection, and measurement collapse in exact chronological order.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
          {availableGames.length > 0 && (
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <span className="font-medium text-slate-600">Game:</span>
              <select
                value={effectiveGameId}
                onChange={(e) => {
                  stopPlayback();
                  setCurrentEventIndex(0);
                  setSelectedGameId(e.target.value);
                }}
                aria-label="Select game session to replay"
                className="rounded-xl border border-sky-200 bg-white/85 px-3 py-1.5 font-mono text-xs text-sky-900 focus:border-sky-400 focus:outline-none"
              >
                {availableGames.map((g) => (
                  <option key={g.game_id} value={g.game_id}>
                    {g.game_id} · {g.mode} · {g.move_count} moves
                    {g.winner ? ` (${g.winner})` : ''}
                  </option>
                ))}
              </select>
            </label>
          )}

          <button
            type="button"
            onClick={() => loadReplayListAndData(effectiveGameId)}
            disabled={loadingReplay}
            className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-sky-800 transition hover:bg-white disabled:opacity-50 cursor-pointer"
          >
            {loadingReplay ? 'Loading…' : 'Refresh'}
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
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {/* Playback Controls, Speed Control & Timeline Mode */}
      <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Transport Controls */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleJumpToStart}
              disabled={events.length === 0 || currentEventIndex === 0}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
            >
              ⏮ Start
            </button>
            <button
              type="button"
              onClick={() => {
                stopPlayback();
                stepPrevious();
              }}
              disabled={events.length === 0 || atStart}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
            >
              ◀ Previous
            </button>
            <button
              type="button"
              onClick={handleTogglePlay}
              disabled={events.length <= 1}
              className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-4 py-1.5 text-xs font-semibold text-white shadow-sm shadow-sky-500/25 transition hover:brightness-105 disabled:opacity-40 cursor-pointer"
            >
              {isPlaying ? '⏸ Pause' : '▶ Play'}
            </button>
            <button
              type="button"
              onClick={() => {
                stopPlayback();
                stepNext();
              }}
              disabled={events.length === 0 || atEnd}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
            >
              Next ▶
            </button>
            <button
              type="button"
              onClick={handleJumpToEnd}
              disabled={events.length === 0 || currentEventIndex >= events.length - 1}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-white disabled:opacity-40 cursor-pointer"
            >
              End ⏭
            </button>
          </div>

          {/* Speed Control & Granularity Toggle */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="glass-nav flex items-center gap-1 rounded-xl p-1">
              <span className="px-2 text-[11px] font-semibold text-sky-100">Speed</span>
              {SPEED_OPTIONS.map((opt) => (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() => setSpeedMs(opt.ms)}
                  className={`rounded-lg px-2 py-1 font-mono text-[11px] font-semibold transition cursor-pointer ${
                    speedMs === opt.ms
                      ? 'bg-white/95 text-sky-900 border border-sky-300 shadow-xs'
                      : 'text-sky-100 hover:bg-blue-400/25 hover:text-white'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="glass-nav inline-flex rounded-xl p-1">
              <button
                type="button"
                onClick={() => {
                  stopPlayback();
                  setTimelineMode('moves');
                }}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                  timelineMode === 'moves'
                    ? 'bg-white/95 text-sky-900 shadow-xs'
                    : 'text-sky-100 hover:bg-blue-400/25 hover:text-white'
                }`}
              >
                Move Timeline
              </button>
              <button
                type="button"
                onClick={() => {
                  stopPlayback();
                  setTimelineMode('events');
                }}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                  timelineMode === 'events'
                    ? 'bg-white/95 text-indigo-900 shadow-xs'
                    : 'text-sky-100 hover:bg-blue-400/25 hover:text-white'
                }`}
              >
                All Events ({events.length})
              </button>
            </div>
          </div>
        </div>

        {/* Move Milestone Scrubber */}
        {milestones.length > 0 && (
          <div className="space-y-2.5 border-t border-sky-200/70 pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold uppercase tracking-wider text-slate-600">
                Move Timeline
              </span>
              <span className="font-mono text-[11px] text-slate-600">
                Event <strong className="text-sky-800">{currentEventIndex + 1}</strong> /{' '}
                {events.length} · Move{' '}
                <strong className="text-slate-900">{snapshot?.move_count ?? 0}</strong> /{' '}
                {replay?.total_moves ?? 0}
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              {milestones.map((m, idx) => {
                const isActive = idx === currentMilestonePos;
                const isX = m.player === 'X';
                return (
                  <button
                    key={m.move_id}
                    type="button"
                    onClick={() => {
                      stopPlayback();
                      setCurrentEventIndex(m.event_index);
                    }}
                    className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                      isActive
                        ? 'border-sky-400 bg-white/95 text-sky-900 shadow-sm'
                        : 'border-sky-200/80 bg-white/60 text-slate-700 hover:bg-white/90'
                    }`}
                  >
                    {m.move_id > 0 && (
                      <span
                        className={`h-2 w-2 rounded-full ${
                          isX ? 'bg-sky-500' : 'bg-indigo-500'
                        }`}
                      />
                    )}
                    <span>{m.label}</span>
                    {m.has_collapse && (
                      <span title="Includes measurement collapse" className="text-amber-600">
                        ⚡
                      </span>
                    )}
                    {m.has_outcome && (
                      <span title="Game outcome" className="text-teal-600">
                        ★
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {events.length > 1 && (
              <input
                type="range"
                min={0}
                max={events.length - 1}
                value={currentEventIndex}
                onChange={(e) => {
                  stopPlayback();
                  setCurrentEventIndex(Number(e.target.value));
                }}
                aria-label="Scrub through immutable game timeline events"
                className="w-full accent-sky-600 cursor-pointer"
              />
            )}
          </div>
        )}
      </section>

      {/* Main Historical State Grid */}
      {snapshot ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
          {/* Left Column (7 cols): Board State + Quantum Circuit */}
          <div className="flex flex-col gap-5 lg:col-span-7">
            {/* Historical Board State */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Board State at Move #{snapshot.move_count}
                </h3>
                <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                  <span
                    className={`rounded-full border px-2.5 py-0.5 font-semibold ${
                      snapshot.winner
                        ? 'border-amber-400/70 bg-amber-100/85 text-amber-900'
                        : snapshot.current_player === 'X'
                        ? 'border-sky-400/65 bg-sky-100/85 text-sky-900'
                        : 'border-indigo-400/65 bg-indigo-100/85 text-indigo-900'
                    }`}
                  >
                    {snapshot.winner
                      ? snapshot.winner === 'DRAW'
                        ? 'Result: DRAW'
                        : `Winner: ${snapshot.winner}`
                      : `Turn: Player ${snapshot.current_player}`}
                  </span>
                </div>
              </div>

              <div className="glass-card mx-auto grid w-full max-w-[440px] grid-cols-3 gap-2.5 rounded-3xl p-3 sm:p-3.5">
                {Array.from({ length: 9 }, (_, idx) => (
                  <BoardCell
                    key={idx}
                    index={idx}
                    classicalMark={snapshot.classical_marks[idx]}
                    quantumMarks={snapshot.quantum_marks[idx] || []}
                    isSelected={
                      currentEvent?.event_type === 'move_selection' &&
                      highlightSet.has(idx)
                    }
                    isEntangledHighlight={
                      currentEvent?.event_type === 'entanglement_change' &&
                      highlightSet.has(idx)
                    }
                    isCollapsedFlash={cycleFlashSet.has(idx)}
                    isWinningCell={winningSet.has(idx)}
                    disabled
                    currentPlayer={snapshot.current_player}
                    onSelect={() => {}}
                    onHoverCell={() => {}}
                  />
                ))}
              </div>
            </section>

            {/* Historical Quantum Circuit */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Quantum Circuit at Move #{snapshot.move_count}
                </h3>
                {snapshot.circuit?.active_operation_number && (
                  <span className="rounded-full border border-sky-400/60 bg-sky-100/85 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-sky-800">
                    Active Op #{snapshot.circuit.active_operation_number}
                  </span>
                )}
              </div>

              {snapshot.mode === 'classical' ? (
                <div className="glass-card rounded-2xl border-teal-300 bg-teal-50/80 p-4 text-xs text-teal-900">
                  Classical Tic-Tac-Toe uses deterministic single-cell marks with no quantum circuit or superposition gates.
                </div>
              ) : (
                <HistoricalCircuitDiagram
                  circuitSnapshot={snapshot.circuit}
                  showAscii={showAscii}
                  onToggleAscii={() => setShowAscii((v) => !v)}
                />
              )}
            </section>
          </div>

          {/* Right Column (5 cols): Explanation + Collapse + Entanglement Graph + Quantum State + Event List */}
          <div className="flex flex-col gap-5 lg:col-span-5">
            {/* Current Event & Measurement / Collapse Explanations */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span
                  className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold uppercase ${eventMeta.badgeClass}`}
                >
                  {eventMeta.label}
                </span>
                <span className="font-mono text-[11px] text-slate-600">
                  Event #{currentEvent.event_index} · Move #{currentEvent.move_id}
                </span>
              </div>

              <div>
                <h3 className="text-sm font-bold text-slate-900">{currentEvent.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-700">
                  {currentEvent.description}
                </p>
              </div>

              <div className="glass-card rounded-2xl p-3.5 text-xs leading-relaxed text-slate-700">
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-sky-800">
                  Quantum &amp; Game Explanation
                </div>
                {currentEvent.explanation}
              </div>

              {/* Measurement & Collapse Details */}
              {activeCollapse && (
                <div className="rounded-2xl border border-amber-300/80 bg-amber-50/85 p-3.5 space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-amber-900">
                      ⚡ Measurement &amp; Collapse Outcome
                    </span>
                    {activeCollapse.bitstring && (
                      <code className="rounded-md border border-amber-300 bg-white/90 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-900">
                        |{activeCollapse.bitstring}⟩
                      </code>
                    )}
                  </div>

                  {Array.isArray(activeCollapse.cycle_nodes) &&
                    activeCollapse.cycle_nodes.length > 0 && (
                      <div className="text-[11px] text-slate-700">
                        <strong className="text-slate-900">Cycle:</strong> [
                        {activeCollapse.cycle_nodes.join(' – ')}] ·{' '}
                        <strong className="text-slate-900">Component:</strong> [
                        {(activeCollapse.component_nodes || []).join(', ')}]
                      </div>
                    )}

                  {activeCollapse.measured_bits &&
                    Object.keys(activeCollapse.measured_bits).length > 0 && (
                      <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                        {Object.entries(activeCollapse.measured_bits)
                          .sort(([a], [b]) => Number(a) - Number(b))
                          .map(([q, b]) => (
                            <span
                              key={q}
                              className="rounded-md border border-amber-300 bg-white/85 px-2 py-0.5 font-semibold text-amber-900"
                            >
                              q{toSubscript(q)} → {b}
                            </span>
                          ))}
                      </div>
                    )}

                  {activeCollapse.collapsed_cells &&
                    Object.keys(activeCollapse.collapsed_cells).length > 0 && (
                      <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                        {Object.entries(activeCollapse.collapsed_cells)
                          .sort(([a], [b]) => Number(a) - Number(b))
                          .map(([cell, mark]) => (
                            <span
                              key={cell}
                              className={`rounded-md border px-2 py-0.5 font-semibold ${
                                mark === 'X'
                                  ? 'border-sky-400/60 bg-sky-100/90 text-sky-900'
                                  : 'border-indigo-400/60 bg-indigo-100/90 text-indigo-900'
                              }`}
                            >
                              Cell {cell} = {mark}
                            </span>
                          ))}
                      </div>
                    )}
                </div>
              )}
            </section>

            {/* Historical Entanglement Graph */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Entanglement Graph at Move #{snapshot.move_count}
                </h3>
                {isCycleEvent && (
                  <span className="rounded-full border border-amber-400/70 bg-amber-100/85 px-2.5 py-0.5 text-[10px] font-semibold text-amber-900">
                    Cycle Highlighted
                  </span>
                )}
              </div>

              {snapshot.mode === 'classical' ? (
                <div className="glass-card rounded-xl p-3 text-xs text-slate-600">
                  Classical games have no entanglement graph edges.
                </div>
              ) : (
                <EntanglementGraph
                  nodes={snapshot.graph?.nodes || []}
                  edges={snapshot.graph?.edges || []}
                  collapsingEdges={collapsingEdges}
                  collapseNodes={isCycleEvent ? snapshot.cycle_nodes || [] : []}
                />
              )}
            </section>

            {/* Historical Quantum State Snapshot */}
            {snapshot.mode === 'quantum' && (
              <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Historical Quantum State
                  </h3>
                  {quantumState && (
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      <span
                        className={`rounded-full border px-2 py-0.5 font-semibold ${
                          quantumState.is_pure
                            ? 'border-sky-400/60 bg-sky-100/85 text-sky-800'
                            : 'border-amber-400/65 bg-amber-100/85 text-amber-900'
                        }`}
                      >
                        {quantumState.is_pure ? 'Pure |ψ⟩' : 'Mixed ρ'}
                      </span>
                      <span className="text-slate-600">
                        Purity {quantumState.purity.toFixed(3)}
                      </span>
                    </div>
                  )}
                </div>

                {loadingState ? (
                  <div className="text-xs text-slate-600">
                    Computing exact historical Qiskit state from event snapshot…
                  </div>
                ) : quantumState ? (
                  <div className="space-y-2">
                    <div className="font-mono text-[11px] text-slate-600">
                      Focus Qubits (MSB→LSB): [
                      {[...(quantumState.inspected_qubit_labels || [])].reverse().join(' · ')}]
                    </div>
                    <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1">
                      {(quantumState.basis_states || [])
                        .filter((b) => b.probability > 1e-12)
                        .map((b) => (
                          <div
                            key={b.index}
                            className="glass-card flex items-center justify-between gap-2 rounded-xl px-3 py-1.5 font-mono text-xs"
                          >
                            <span className="font-semibold text-sky-800">{b.ket}</span>
                            <span className="text-slate-700">{formatComplex(b)}</span>
                            <span className="font-semibold text-teal-700">
                              {(b.probability * 100).toFixed(1)}%
                            </span>
                          </div>
                        ))}
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-600">
                    Quantum state preview unavailable for this event.
                  </div>
                )}
              </section>
            )}

            {/* Full Clickable Event Timeline List */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Chronological Event Sequence
                </h3>
                <span className="rounded-full border border-sky-200 bg-white/80 px-2.5 py-0.5 font-mono text-[11px] font-medium text-sky-800">
                  {events.length} events
                </span>
              </div>

              <ol className="max-h-60 space-y-1.5 overflow-y-auto pr-1 text-xs">
                {events.map((evt) => {
                  const meta = EVENT_TYPE_META[evt.event_type] || EVENT_TYPE_META.player_turn;
                  const isSelected = evt.event_index === currentEventIndex;
                  return (
                    <li key={evt.event_id}>
                      <button
                        type="button"
                        onClick={() => {
                          stopPlayback();
                          setCurrentEventIndex(evt.event_index);
                        }}
                        className={`flex w-full items-center gap-2 rounded-xl border px-3 py-2 text-left transition cursor-pointer ${
                          isSelected
                            ? 'border-sky-400 bg-white/95 text-slate-900 shadow-sm'
                            : 'border-white/75 bg-white/55 text-slate-700 hover:bg-white/85'
                        }`}
                      >
                        <span className="font-mono text-[10px] text-slate-500">
                          #{evt.event_index}
                        </span>
                        <span
                          className={`shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase ${meta.badgeClass}`}
                        >
                          {meta.label}
                        </span>
                        <span className="truncate font-medium">{evt.title}</span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </section>
          </div>
        </div>
      ) : (
        <div className="glass-panel rounded-3xl p-8 text-center text-sm text-slate-600">
          {loadingReplay
            ? 'Loading immutable game replay timeline…'
            : 'No recorded game events yet. Make a move on the Play Board to begin recording!'}
        </div>
      )}
    </div>
  );
}
