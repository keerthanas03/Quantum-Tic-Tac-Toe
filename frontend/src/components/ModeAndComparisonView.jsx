import { useCallback, useEffect, useState } from 'react';
import { createSession, postClassicalMove, postMove, startNewGame } from '../api';
import BoardCell, { toSubscript } from './BoardCell';

const COMPARISON_ROWS = [
  {
    dimension: 'Move Mechanics',
    classical: 'Single deterministic mark placed in 1 empty cell per turn (X or O).',
    quantum: 'Spooky mark (X₁, O₂…) placed across 2 uncollapsed cells simultaneously.',
  },
  {
    dimension: 'Available Board States',
    classical: 'At most 3⁹ (19,683) classical grid configurations (far fewer reachable).',
    quantum: '2¹⁸-dimensional Qiskit Hilbert space (up to 2⁹ = 512 active superposition branches).',
  },
  {
    dimension: 'Superposition',
    classical: 'None. Every square is strictly empty, X, or O at all times.',
    quantum: 'Yes. Ancilla Hadamard (H) gate puts each move into (|0⟩ + |1⟩)/√2 across 2 cells.',
  },
  {
    dimension: 'Entanglement',
    classical: 'None. Cells are completely independent of one another.',
    quantum: 'Yes. Controlled-NOT (CX) gates and a NetworkX graph link overlapping moves.',
  },
  {
    dimension: 'Measurement',
    classical: 'Not applicable. Board state is directly deterministic with no wavefunction.',
    quantum: 'Triggered by closed entanglement loops via Qiskit StatevectorSampler (shots=1).',
  },
  {
    dimension: 'Game Outcomes',
    classical: 'Single deterministic winner or draw after at most 9 moves.',
    quantum: 'Loop collapses lock multiple cells at once and can create simultaneous 3-in-a-row draws.',
  },
];

const GUIDED_DEMO_STEPS = [
  {
    label: 'Turn 1 (X): Deterministic cell vs Superposition pair',
    classicalCell: 0,
    quantumPair: [0, 1],
    note: 'Classical X immediately locks Cell 0. Quantum X₁ enters superposition across Cell 0 and Cell 1 (H + CX gates).',
  },
  {
    label: 'Turn 2 (O): Independent cell vs Entanglement link',
    classicalCell: 4,
    quantumPair: [1, 2],
    note: 'Classical O occupies Cell 4 independently. Quantum O₂ shares Cell 1 with X₁, creating entanglement between {0, 1, 2}.',
  },
  {
    label: 'Turn 3 (X): Routine move vs Closed-loop Measurement Collapse',
    classicalCell: 2,
    quantumPair: [2, 0],
    note: 'Classical X simply fills Cell 2. Quantum X₃ closes loop (0–1–2), forcing Qiskit measurement and collapsing all 3 cells!',
  },
];

export default function ModeAndComparisonView({
  currentMode,
  currentOpponent,
  onStartMode,
  onBackToBoard,
}) {
  const [classicalOpponent, setClassicalOpponent] = useState('human');
  const [quantumOpponent, setQuantumOpponent] = useState('human');
  const [quantumDifficulty, setQuantumDifficulty] = useState('intermediate');

  // Side-by-side live demo sessions
  const [classicalDemo, setClassicalDemo] = useState(null);
  const [quantumDemo, setQuantumDemo] = useState(null);
  const [quantumFirstCell, setQuantumFirstCell] = useState(null);
  const [guidedIndex, setGuidedIndex] = useState(0);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoError, setDemoError] = useState('');

  const initSideBySideDemo = useCallback(async () => {
    setDemoBusy(true);
    setDemoError('');
    setGuidedIndex(0);
    setQuantumFirstCell(null);
    try {
      const [cSess, qSess] = await Promise.all([
        createSession({ mode: 'classical', opponent: 'human' }),
        createSession({ mode: 'quantum', opponent: 'human' }),
      ]);
      setClassicalDemo(cSess);
      setQuantumDemo(qSess);
    } catch (err) {
      setDemoError(err.message || 'Unable to start side-by-side demo sessions.');
    } finally {
      setDemoBusy(false);
    }
  }, []);

  useEffect(() => {
    initSideBySideDemo();
  }, [initSideBySideDemo]);

  const handleResetDemo = async () => {
    if (!classicalDemo?.game_id || !quantumDemo?.game_id) {
      return initSideBySideDemo();
    }
    setDemoBusy(true);
    setDemoError('');
    setGuidedIndex(0);
    setQuantumFirstCell(null);
    try {
      const [cReset, qReset] = await Promise.all([
        startNewGame(classicalDemo.game_id),
        startNewGame(quantumDemo.game_id),
      ]);
      setClassicalDemo(cReset);
      setQuantumDemo(qReset);
    } catch {
      await initSideBySideDemo();
    } finally {
      setDemoBusy(false);
    }
  };

  const handleGuidedStep = async () => {
    if (guidedIndex >= GUIDED_DEMO_STEPS.length || !classicalDemo || !quantumDemo) return;
    const step = GUIDED_DEMO_STEPS[guidedIndex];
    setDemoBusy(true);
    setDemoError('');
    try {
      const [cNext, qNext] = await Promise.all([
        postClassicalMove(step.classicalCell, classicalDemo.game_id),
        postMove(step.quantumPair[0], step.quantumPair[1], quantumDemo.game_id),
      ]);
      setClassicalDemo(cNext);
      setQuantumDemo(qNext);
      setQuantumFirstCell(null);
      setGuidedIndex((i) => i + 1);
    } catch (err) {
      setDemoError(err.message || 'Guided step failed (reset demo to replay from Turn 1).');
    } finally {
      setDemoBusy(false);
    }
  };

  const handleDemoClassicalClick = async (cell) => {
    if (!classicalDemo || classicalDemo.game_over || demoBusy) return;
    if (classicalDemo.classical_marks[cell] !== null) return;
    setDemoBusy(true);
    setDemoError('');
    try {
      const updated = await postClassicalMove(cell, classicalDemo.game_id);
      setClassicalDemo(updated);
    } catch (err) {
      setDemoError(err.message);
    } finally {
      setDemoBusy(false);
    }
  };

  const handleDemoQuantumClick = async (cell) => {
    if (!quantumDemo || quantumDemo.game_over || demoBusy) return;
    if (quantumDemo.classical_marks[cell] !== null) return;
    if (quantumFirstCell === cell) {
      setQuantumFirstCell(null);
      return;
    }
    if (quantumFirstCell === null) {
      setQuantumFirstCell(cell);
      return;
    }
    const first = quantumFirstCell;
    setQuantumFirstCell(null);
    setDemoBusy(true);
    setDemoError('');
    try {
      const updated = await postMove(first, cell, quantumDemo.game_id);
      setQuantumDemo(updated);
    } catch (err) {
      setDemoError(err.message);
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Top Bar */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-slate-900">
            Game Modes &amp; Classical vs Quantum Comparison
          </h2>
          <p className="text-xs text-slate-600">
            Active session mode:{' '}
            <strong className="text-sky-800 uppercase">{currentMode}</strong> (
            {currentOpponent === 'ai' ? 'Human vs AI' : 'Human vs Human'}). Choose a mode or
            compare both engines side-by-side.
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

      {/* Mode Selection Cards */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Classical Mode Card */}
        <div className="glass-panel flex flex-col justify-between rounded-3xl p-5 space-y-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="rounded-full border border-teal-400/60 bg-teal-100/85 px-3 py-1 text-xs font-semibold text-teal-800">
                Classical Mode
              </span>
              <span className="font-mono text-xs text-slate-500">Deterministic</span>
            </div>

            <h3 className="text-xl font-bold text-slate-900">Classical Tic-Tac-Toe</h3>
            <p className="text-xs sm:text-sm leading-relaxed text-slate-700">
              Standard deterministic 3×3 Tic-Tac-Toe. There is <strong>no superposition</strong>,{' '}
              <strong>no entanglement</strong>, and <strong>no quantum circuit</strong> — each move
              permanently locks one square.
            </p>

            <div className="glass-card rounded-2xl p-3.5 text-xs text-slate-700 space-y-1.5">
              <div className="font-semibold text-teal-800">Rules Before Starting:</div>
              <ul className="list-disc pl-4 space-y-1">
                <li>Click <strong>1 empty square</strong> per turn to place a solid X or O.</li>
                <li>Marks are immediately classical and never collapse or move.</li>
                <li>First player to complete 3 in a row (row, column, or diagonal) wins.</li>
              </ul>
            </div>
          </div>

          <div className="space-y-3 pt-2">
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-600">Opponent:</span>
              {['human', 'ai'].map((opp) => (
                <button
                  key={opp}
                  type="button"
                  onClick={() => setClassicalOpponent(opp)}
                  className={`rounded-xl border px-3 py-1 text-xs font-semibold transition cursor-pointer ${
                    classicalOpponent === opp
                      ? 'border-teal-500 bg-teal-100 text-teal-900'
                      : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                  }`}
                >
                  {opp === 'human' ? 'Human vs Human' : 'Human vs AI (Minimax)'}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => onStartMode('classical', classicalOpponent)}
              className="w-full rounded-xl bg-gradient-to-r from-teal-500 to-emerald-500 px-5 py-2.5 text-sm font-bold text-white shadow-md shadow-teal-500/20 transition hover:brightness-105 active:scale-[0.98] cursor-pointer"
            >
              Start Classical Game
            </button>
          </div>
        </div>

        {/* Quantum Mode Card */}
        <div className="glass-panel flex flex-col justify-between rounded-3xl p-5 space-y-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="rounded-full border border-sky-400/60 bg-sky-100/85 px-3 py-1 text-xs font-semibold text-sky-800">
                Quantum Mode
              </span>
              <span className="font-mono text-xs text-slate-500">Qiskit v2.x + NetworkX</span>
            </div>

            <h3 className="text-xl font-bold text-slate-900">Quantum Tic-Tac-Toe</h3>
            <p className="text-xs sm:text-sm leading-relaxed text-slate-700">
              Powered by an 18-qubit Qiskit circuit. Each turn places a spooky mark in{' '}
              <strong>superposition</strong> across two squares using <code className="font-mono">H</code>{' '}
              and <code className="font-mono">CX</code> gates until a closed loop forces collapse.
            </p>

            <div className="glass-card rounded-2xl p-3.5 text-xs text-slate-700 space-y-1.5">
              <div className="font-semibold text-sky-800">Rules Before Starting:</div>
              <ul className="list-disc pl-4 space-y-1">
                <li>Click <strong>2 non-collapsed squares</strong> per turn to entangle Xᵢ or Oᵢ.</li>
                <li>Closing a loop in the entanglement graph triggers <code className="font-mono">shots=1</code> measurement.</li>
                <li>Only collapsed classical marks count toward 3-in-a-row wins.</li>
              </ul>
            </div>
          </div>

          <div className="space-y-3 pt-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-600">Opponent:</span>
              {['human', 'ai'].map((opp) => (
                <button
                  key={opp}
                  type="button"
                  onClick={() => setQuantumOpponent(opp)}
                  className={`rounded-xl border px-3 py-1 text-xs font-semibold transition cursor-pointer ${
                    quantumOpponent === opp
                      ? 'border-sky-500 bg-sky-100 text-sky-900'
                      : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                  }`}
                >
                  {opp === 'human' ? 'Human vs Human' : 'Human vs Quantum AI'}
                </button>
              ))}
            </div>

            {quantumOpponent === 'ai' && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-slate-600">AI Difficulty:</span>
                {['beginner', 'intermediate', 'advanced'].map((lvl) => (
                  <button
                    key={lvl}
                    type="button"
                    onClick={() => setQuantumDifficulty(lvl)}
                    className={`rounded-xl border px-2.5 py-1 text-xs font-semibold capitalize transition cursor-pointer ${
                      quantumDifficulty === lvl
                        ? 'border-indigo-400 bg-indigo-100 text-indigo-900'
                        : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                    }`}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            )}

            <button
              type="button"
              onClick={() => onStartMode('quantum', quantumOpponent, quantumDifficulty)}
              className="w-full rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-sm font-bold text-white shadow-md shadow-sky-500/20 transition hover:brightness-105 active:scale-[0.98] cursor-pointer"
            >
              Start Quantum Game
            </button>
          </div>
        </div>
      </section>

      {/* Scientific Comparison Dashboard */}
      <section className="glass-panel rounded-3xl p-5 space-y-3">
        <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
          Classical vs Quantum Comparison Dashboard
        </h3>
        <div className="glass-card overflow-x-auto rounded-2xl">
          <table className="w-full border-collapse text-left text-xs sm:text-sm">
            <thead className="bg-sky-100/90 text-xs uppercase text-slate-700">
              <tr>
                <th className="px-4 py-3">Property</th>
                <th className="px-4 py-3 text-teal-800">Classical Tic-Tac-Toe</th>
                <th className="px-4 py-3 text-sky-800">Quantum Tic-Tac-Toe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-sky-200/70">
              {COMPARISON_ROWS.map((row) => (
                <tr key={row.dimension} className="text-slate-700">
                  <td className="px-4 py-3 font-semibold text-slate-900 whitespace-nowrap">
                    {row.dimension}
                  </td>
                  <td className="px-4 py-3">{row.classical}</td>
                  <td className="px-4 py-3">{row.quantum}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Side-by-Side Live Demonstration Mode */}
      <section className="glass-panel rounded-3xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
              Side-by-Side Live Demonstration
            </h3>
            <p className="text-xs text-slate-600">
              Step through a guided 3-turn comparison or click directly on both live boards below.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleGuidedStep}
              disabled={demoBusy || guidedIndex >= GUIDED_DEMO_STEPS.length}
              className="rounded-xl bg-gradient-to-r from-sky-500 to-teal-500 px-3.5 py-1.5 text-xs font-bold text-white shadow-sm transition hover:brightness-105 disabled:opacity-40 cursor-pointer"
            >
              {guidedIndex >= GUIDED_DEMO_STEPS.length
                ? 'Guided Demo Complete'
                : `Run Guided Step ${guidedIndex + 1}/3`}
            </button>
            <button
              type="button"
              onClick={handleResetDemo}
              disabled={demoBusy}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
            >
              Reset Demo
            </button>
          </div>
        </div>

        {guidedIndex > 0 && (
          <div className="rounded-xl border border-sky-300 bg-sky-100/80 px-4 py-2.5 text-xs text-sky-950">
            <strong>{GUIDED_DEMO_STEPS[guidedIndex - 1].label}:</strong>{' '}
            {GUIDED_DEMO_STEPS[guidedIndex - 1].note}
          </div>
        )}

        {demoError && (
          <div className="rounded-xl border border-rose-300 bg-rose-100/80 px-3 py-2 text-xs text-rose-900">
            {demoError}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Classical Live Demo Pane */}
          <div className="glass-card rounded-2xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-teal-800">
                Classical Engine (1 Cell / Turn)
              </span>
              <span className="font-mono text-xs text-slate-600">
                Moves: {classicalDemo?.move_count ?? 0} ·{' '}
                {classicalDemo?.winner
                  ? `Result: ${classicalDemo.winner}`
                  : `Turn: ${classicalDemo?.current_player || 'X'}`}
              </span>
            </div>

            {classicalDemo && (
              <div className="mx-auto grid max-w-[300px] grid-cols-3 gap-2">
                {Array.from({ length: 9 }, (_, i) => (
                  <BoardCell
                    key={`c-${i}`}
                    index={i}
                    classicalMark={classicalDemo.classical_marks[i]}
                    quantumMarks={[]}
                    isSelected={false}
                    isEntangledHighlight={false}
                    isCollapsedFlash={false}
                    isWinningCell={(classicalDemo.winning_line || []).includes(i)}
                    disabled={classicalDemo.game_over || demoBusy}
                    currentPlayer={classicalDemo.current_player}
                    onSelect={handleDemoClassicalClick}
                    onHoverCell={() => {}}
                  />
                ))}
              </div>
            )}

            <p className="text-xs text-slate-600">
              {classicalDemo?.last_event || 'Loading classical demo…'}
            </p>
          </div>

          {/* Quantum Live Demo Pane */}
          <div className="glass-card rounded-2xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-800">
                Quantum Engine (2 Cells / Turn)
              </span>
              <span className="font-mono text-xs text-slate-600">
                Moves: {quantumDemo?.move_count ?? 0} · Edges:{' '}
                {quantumDemo?.graph?.edges?.length ?? 0} ·{' '}
                {quantumDemo?.winner
                  ? `Result: ${quantumDemo.winner}`
                  : `Turn: ${quantumDemo?.current_player || 'X'}`}
              </span>
            </div>

            {quantumDemo && (
              <div className="mx-auto grid max-w-[300px] grid-cols-3 gap-2">
                {Array.from({ length: 9 }, (_, i) => (
                  <BoardCell
                    key={`q-${i}`}
                    index={i}
                    classicalMark={quantumDemo.classical_marks[i]}
                    quantumMarks={quantumDemo.quantum_marks[i] || []}
                    isSelected={quantumFirstCell === i}
                    isEntangledHighlight={false}
                    isCollapsedFlash={Boolean(
                      quantumDemo.last_collapse?.collapsed_cells?.[i]
                    )}
                    isWinningCell={(quantumDemo.winning_line || []).includes(i)}
                    disabled={quantumDemo.game_over || demoBusy}
                    currentPlayer={quantumDemo.current_player}
                    onSelect={handleDemoQuantumClick}
                    onHoverCell={() => {}}
                  />
                ))}
              </div>
            )}

            <div className="text-xs text-slate-600 space-y-1">
              <p>{quantumDemo?.last_event || 'Loading quantum demo…'}</p>
              {quantumFirstCell !== null && (
                <p className="font-mono font-semibold text-sky-800">
                  Cell {quantumFirstCell} selected — pick a second cell to place{' '}
                  {quantumDemo?.current_player}
                  {toSubscript((quantumDemo?.move_count ?? 0) + 1)}.
                </p>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
