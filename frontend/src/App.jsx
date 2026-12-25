import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  createSession,
  fetchCircuit,
  fetchState,
  postClassicalMove,
  postMove,
  startNewGame,
} from './api';
import AnalyticsAndReportsPage from './components/AnalyticsAndReportsPage';
import BoardCell, { toSubscript } from './components/BoardCell';
import CollapseBanner from './components/CollapseBanner';
import EventLog from './components/EventLog';
import ExperimentStudio from './components/ExperimentStudio';
import GameReplayPage from './components/GameReplayPage';
import LearningMode from './components/LearningMode';
import MeasurementSimulator from './components/MeasurementSimulator';
import ModeAndComparisonView from './components/ModeAndComparisonView';
import MultiplayerLobby from './components/MultiplayerLobby';
import NoiseLaboratory from './components/NoiseLaboratory';
import QuantumCircuitExplorer from './components/QuantumCircuitExplorer';
import QuantumStateInspector from './components/QuantumStateInspector';
import SidePanel from './components/SidePanel';
import WinnerModal from './components/WinnerModal';

const SESSION_STORAGE_KEY = 'qttt_game_id';
const A11Y_STORAGE_KEY = 'qttt_a11y_prefs';

function loadA11yPrefs() {
  try {
    const raw = localStorage.getItem(A11Y_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        largeText: Boolean(parsed.largeText),
        highContrast: Boolean(parsed.highContrast),
        reduceMotion: Boolean(parsed.reduceMotion),
      };
    }
  } catch {
    // Fallback cleanly when storage is unavailable.
  }
  return { largeText: false, highContrast: false, reduceMotion: false };
}

export default function App() {
  const [gameId, setGameId] = useState(() => sessionStorage.getItem(SESSION_STORAGE_KEY));
  const [gameState, setGameState] = useState(null);
  const [selectedCell, setSelectedCell] = useState(null);
  const [hoveredCell, setHoveredCell] = useState(null);
  const [collapsedFlashCells, setCollapsedFlashCells] = useState([]);
  const [collapsingEdges, setCollapsingEdges] = useState([]);
  const [collapseNodes, setCollapseNodes] = useState([]);
  const [bannerCollapse, setBannerCollapse] = useState(null);
  const [showWinnerModal, setShowWinnerModal] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [circuitData, setCircuitData] = useState(null);
  const [activeView, setActiveView] = useState('board');
  const [a11yPrefs, setA11yPrefs] = useState(loadA11yPrefs);

  const flashTimerRef = useRef(null);
  const boardCellRefs = useRef([]);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.text = a11yPrefs.largeText ? 'large' : 'normal';
    root.dataset.contrast = a11yPrefs.highContrast ? 'high' : 'normal';
    root.dataset.motion = a11yPrefs.reduceMotion ? 'reduced' : 'normal';
    try {
      localStorage.setItem(A11Y_STORAGE_KEY, JSON.stringify(a11yPrefs));
    } catch {
      // Ignore storage write errors.
    }
  }, [a11yPrefs]);

  const toggleA11yPref = (key) => {
    setA11yPrefs((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const refreshCircuit = useCallback(async (targetGameId, targetMode) => {
    const resolvedId = typeof targetGameId === 'string' ? targetGameId : gameId;
    const resolvedMode = targetMode || gameState?.mode || 'quantum';
    if (!resolvedId || resolvedMode === 'classical') {
      setCircuitData(null);
      return;
    }
    try {
      const data = await fetchCircuit(resolvedId);
      setCircuitData(data);
    } catch {
      // Keep existing state; main error banner handles connectivity issues.
    }
  }, [gameId, gameState?.mode]);

  const loadGameState = useCallback(async () => {
    try {
      setErrorMsg('');
      const storedId = sessionStorage.getItem(SESSION_STORAGE_KEY);
      let state = null;

      if (storedId) {
        try {
          state = await fetchState(storedId);
        } catch (err) {
          if (err.status !== 404) throw err;
        }
      }

      if (!state) {
        state = await createSession({ mode: 'quantum', opponent: 'human' });
      }

      sessionStorage.setItem(SESSION_STORAGE_KEY, state.game_id);
      setGameId(state.game_id);
      setGameState(state);
      if (state.winner) {
        setShowWinnerModal(true);
      }
      await refreshCircuit(state.game_id, state.mode);
    } catch (err) {
      setErrorMsg(
        err.message || 'Unable to connect to the FastAPI backend at http://localhost:8000.'
      );
    }
  }, [refreshCircuit]);

  useEffect(() => {
    loadGameState();
    return () => {
      if (flashTimerRef.current) {
        clearTimeout(flashTimerRef.current);
      }
    };
  }, [loadGameState]);

  const handleNewGame = async () => {
    try {
      setIsSubmitting(true);
      setErrorMsg('');
      let freshState;
      if (gameId) {
        try {
          freshState = await startNewGame(gameId);
        } catch (err) {
          if (err.status !== 404) throw err;
          freshState = await createSession({
            mode: gameState?.mode || 'quantum',
            opponent: gameState?.opponent || 'human',
            difficulty: gameState?.difficulty || 'intermediate',
          });
        }
      } else {
        freshState = await createSession({ mode: 'quantum', opponent: 'human' });
      }
      sessionStorage.setItem(SESSION_STORAGE_KEY, freshState.game_id);
      setGameId(freshState.game_id);
      setGameState(freshState);
      setSelectedCell(null);
      setHoveredCell(null);
      setBannerCollapse(null);
      setCollapsedFlashCells([]);
      setCollapsingEdges([]);
      setCollapseNodes([]);
      setShowWinnerModal(false);
      await refreshCircuit(freshState.game_id, freshState.mode);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to start a new game.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStartMode = async (mode, opponent, difficulty = 'intermediate') => {
    try {
      setIsSubmitting(true);
      setErrorMsg('');
      const freshState = await createSession({ mode, opponent, difficulty });
      sessionStorage.setItem(SESSION_STORAGE_KEY, freshState.game_id);
      setGameId(freshState.game_id);
      setGameState(freshState);
      setSelectedCell(null);
      setHoveredCell(null);
      setBannerCollapse(null);
      setCollapsedFlashCells([]);
      setCollapsingEdges([]);
      setCollapseNodes([]);
      setShowWinnerModal(false);
      setActiveView('board');
      await refreshCircuit(freshState.game_id, freshState.mode);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to switch game mode.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const triggerCollapseFeedback = (collapse, preCollapseEdges) => {
    setBannerCollapse(collapse);

    const cycleList = collapse.cycle_nodes || [];
    const cycleSet = new Set(cycleList);
    const componentSet = new Set(
      collapse.component_nodes ||
        Object.keys(collapse.collapsed_cells || {}).map(Number)
    );

    const loopAndComponent = Array.from(new Set([...cycleList, ...componentSet]));
    setCollapsedFlashCells(loopAndComponent);
    setCollapseNodes(cycleList);

    const snapshotEdges = preCollapseEdges
      .filter((edge) => componentSet.has(edge.source) && componentSet.has(edge.target))
      .map((edge) => ({
        ...edge,
        isCycleEdge: cycleSet.has(edge.source) && cycleSet.has(edge.target),
      }));
    setCollapsingEdges(snapshotEdges);

    if (flashTimerRef.current) {
      clearTimeout(flashTimerRef.current);
    }
    flashTimerRef.current = setTimeout(() => {
      setCollapsedFlashCells([]);
      setCollapsingEdges([]);
      setCollapseNodes([]);
    }, 2800);
  };

  const handleSelectCell = async (cellIndex) => {
    if (!gameState || gameState.game_over || isSubmitting) return;
    if (gameState.classical_marks[cellIndex] !== null) return;

    setErrorMsg('');

    // Classical mode: single deterministic cell click
    if (gameState.mode === 'classical') {
      setIsSubmitting(true);
      try {
        const updatedState = await postClassicalMove(cellIndex, gameId);
        setGameState(updatedState);
        if (updatedState.winner) {
          setShowWinnerModal(true);
        }
      } catch (err) {
        setErrorMsg(err.message || 'Invalid classical move.');
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    // Quantum mode: Deselect if clicking the first selected cell again.
    if (selectedCell === cellIndex) {
      setSelectedCell(null);
      return;
    }

    // First click picks cell_a.
    if (selectedCell === null) {
      setSelectedCell(cellIndex);
      return;
    }

    // Second click submits the entangled pair (cell_a, cell_b).
    const firstCell = selectedCell;
    const prevEdges = gameState.graph?.edges || [];
    const pendingEdge = {
      source: firstCell,
      target: cellIndex,
      move_id: (gameState.move_count || 0) + 1,
      player: gameState.current_player || 'X',
    };

    setSelectedCell(null);
    setIsSubmitting(true);

    try {
      const updatedState = await postMove(firstCell, cellIndex, gameId);
      setGameState(updatedState);
      await refreshCircuit(updatedState.game_id || gameId, updatedState.mode);

      if (updatedState.last_collapse) {
        triggerCollapseFeedback(updatedState.last_collapse, [...prevEdges, pendingEdge]);
      }

      if (updatedState.winner) {
        setShowWinnerModal(true);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Invalid move.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const entangledPartnerSet = useMemo(() => {
    if (hoveredCell === null || !gameState?.quantum_marks) return new Set();
    const marks = gameState.quantum_marks[hoveredCell] || [];
    return new Set(marks.map((mark) => mark.paired_cell));
  }, [hoveredCell, gameState]);

  const winningSet = useMemo(
    () => new Set(gameState?.winning_line || []),
    [gameState?.winning_line]
  );

  const flashSet = useMemo(() => new Set(collapsedFlashCells), [collapsedFlashCells]);

  const currentMode = gameState?.mode || 'quantum';
  const currentOpponent = gameState?.opponent || 'human';
  const currentDifficulty = gameState?.difficulty || 'intermediate';
  const isClassicalMode = currentMode === 'classical';
  const currentPlayer = gameState?.current_player || 'X';
  const nextMoveId = (gameState?.move_count || 0) + 1;
  const isXTurn = currentPlayer === 'X';

  const navItems = [
    { id: 'board', label: 'Play Board', activeText: 'text-sky-900' },
    { id: 'modes', label: 'Modes & Compare', activeText: 'text-amber-800' },
    { id: 'multiplayer', label: 'Multiplayer', activeText: 'text-sky-800' },
    { id: 'inspector', label: 'State Inspector', activeText: 'text-cyan-800' },
    { id: 'explorer', label: 'Circuit Explorer', activeText: 'text-teal-800' },
    { id: 'simulator', label: 'Probabilities', activeText: 'text-indigo-800' },
    { id: 'noise', label: 'Noise Lab', activeText: 'text-rose-800' },
    { id: 'replay', label: 'Game Replay', activeText: 'text-amber-800' },
    { id: 'studio', label: 'Experiment Studio', activeText: 'text-cyan-900' },
    { id: 'learn', label: 'Learn Quantum', activeText: 'text-teal-800' },
    { id: 'analytics', label: 'Analytics & Reports', activeText: 'text-sky-900' },
  ];

  return (
    <div className="relative min-h-screen overflow-x-hidden px-4 py-5 sm:px-6 sm:py-7">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Screen-reader live region for game events and selection announcements */}
      <div role="status" aria-live="polite" className="sr-only">
        {selectedCell !== null
          ? `Cell ${selectedCell} selected for Player ${currentPlayer}. Choose a second empty square to complete the entangled move.`
          : gameState?.last_event || ''}
      </div>

      {/* Ambient Ocean Light Glows for Glassmorphism */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
      >
        <div className="absolute -top-32 -left-24 h-96 w-96 rounded-full bg-blue-500/35 blur-3xl" />
        <div className="absolute top-1/4 -right-28 h-[28rem] w-[28rem] rounded-full bg-cyan-400/25 blur-3xl" />
        <div className="absolute -bottom-32 left-1/3 h-96 w-96 rounded-full bg-indigo-500/30 blur-3xl" />
      </div>

      <div className="mx-auto flex w-full max-w-7xl flex-col gap-5">
        {/* Header */}
        <header className="glass-panel flex flex-col gap-4 rounded-3xl px-5 py-4 sm:px-6 sm:py-4">
          {/* Top Bar: Brand + Status & Actions */}
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border border-white/90 bg-gradient-to-br from-sky-400/25 via-cyan-300/25 to-indigo-400/20 font-mono text-sm font-bold text-sky-800 shadow-sm">
                |ψ⟩
              </span>
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900">
                    {isClassicalMode ? 'Classical Tic-Tac-Toe' : 'Quantum Tic-Tac-Toe'}
                  </h1>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                      isClassicalMode
                        ? 'border-teal-400/60 bg-teal-100/80 text-teal-800'
                        : 'border-sky-400/60 bg-sky-100/80 text-sky-800'
                    }`}
                  >
                    {currentMode} ·{' '}
                    {currentOpponent === 'ai'
                      ? `vs AI (${currentDifficulty})`
                      : '2P'}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-slate-600">
                  {isClassicalMode
                    ? 'Deterministic 1-cell moves — no superposition, entanglement, or collapse.'
                    : 'Superposition moves entangle two squares until a closed loop collapses them.'}
                </p>
              </div>
            </div>

            <div className="flex flex-col items-stretch gap-2 sm:items-end">
              {/* Accessibility Quick Controls */}
              <div
                role="group"
                aria-label="Accessibility preferences"
                className="flex flex-wrap items-center gap-1.5 sm:justify-end"
              >
                <button
                  type="button"
                  aria-pressed={a11yPrefs.largeText}
                  onClick={() => toggleA11yPref('largeText')}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                    a11yPrefs.largeText
                      ? 'border-blue-600 bg-blue-600 text-white shadow-xs'
                      : 'border-sky-300 bg-white/80 text-slate-800 hover:bg-white'
                  }`}
                >
                  Aa Large Text
                </button>
                <button
                  type="button"
                  aria-pressed={a11yPrefs.highContrast}
                  onClick={() => toggleA11yPref('highContrast')}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                    a11yPrefs.highContrast
                      ? 'border-blue-700 bg-slate-900 text-white shadow-xs'
                      : 'border-sky-300 bg-white/80 text-slate-800 hover:bg-white'
                  }`}
                >
                  High Contrast
                </button>
                <button
                  type="button"
                  aria-pressed={a11yPrefs.reduceMotion}
                  onClick={() => toggleA11yPref('reduceMotion')}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                    a11yPrefs.reduceMotion
                      ? 'border-blue-600 bg-blue-600 text-white shadow-xs'
                      : 'border-sky-300 bg-white/80 text-slate-800 hover:bg-white'
                  }`}
                >
                  Reduce Motion
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
                {/* Turn indicator */}
                <div
                  className={`flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs sm:text-sm font-semibold transition-colors backdrop-blur-md ${
                    gameState?.winner
                      ? 'border-amber-400/70 bg-amber-100/90 text-amber-950'
                      : isXTurn
                      ? 'border-sky-400/75 bg-sky-100/90 text-sky-950 shadow-xs'
                      : 'border-indigo-400/75 border-dashed bg-indigo-100/90 text-indigo-950 shadow-xs'
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`h-2.5 w-2.5 rounded-full ${
                      gameState?.winner
                        ? 'bg-amber-500'
                        : isXTurn
                        ? 'bg-sky-600 animate-pulse'
                        : 'bg-indigo-600 animate-pulse'
                    }`}
                  />
                  <span>
                    {gameState?.winner
                      ? gameState.winner === 'DRAW'
                        ? 'Result: Draw'
                        : `Winner: Player ${gameState.winner}`
                      : `Player ${currentPlayer}'s Turn`}
                  </span>
                  {!gameState?.winner && (
                    <span className="rounded-md bg-white/90 px-1.5 py-0.5 font-mono text-xs text-slate-900">
                      {currentPlayer}
                      {toSubscript(nextMoveId)}
                    </span>
                  )}
                </div>

                <button
                  type="button"
                  onClick={handleNewGame}
                  disabled={isSubmitting}
                  className="rounded-xl bg-gradient-to-r from-blue-600 via-sky-500 to-cyan-500 px-4 py-2 text-xs sm:text-sm font-semibold text-white shadow-md shadow-blue-950/30 transition hover:brightness-110 active:scale-[0.98] disabled:opacity-50 cursor-pointer"
                >
                  New Game
                </button>
              </div>
            </div>
          </div>

          {/* Navigation Bar */}
          <nav
            aria-label="Application views"
            className="glass-nav grid grid-cols-2 gap-1.5 rounded-2xl p-1.5 sm:grid-cols-4 lg:grid-cols-11"
          >
            {navItems.map((item) => {
              const isActive = activeView === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-current={isActive ? 'page' : undefined}
                  onClick={() => setActiveView(item.id)}
                  className={`min-h-[40px] rounded-xl px-2.5 py-2 text-center text-xs font-semibold transition cursor-pointer ${
                    isActive
                      ? `bg-sky-50/95 ${item.activeText} shadow-md shadow-blue-950/30 border border-cyan-200/90`
                      : 'text-sky-100/95 hover:bg-blue-400/25 hover:text-white'
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </nav>
        </header>

        <div id="main-content" tabIndex={-1} className="flex flex-col gap-5 focus:outline-none">

        {/* Error notice */}
        {errorMsg && (
          <div
            role="alert"
            className="glass-card flex items-center justify-between gap-3 rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
          >
            <span>{errorMsg}</span>
            <button
              type="button"
              onClick={loadGameState}
              className="shrink-0 rounded-xl border border-rose-300 bg-white/80 px-3 py-1 text-xs font-semibold text-rose-800 hover:bg-white cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {activeView === 'analytics' ? (
          <AnalyticsAndReportsPage
            onBackToBoard={() => setActiveView('board')}
            onOpenStudio={() => setActiveView('studio')}
          />
        ) : activeView === 'learn' ? (
          <LearningMode onBackToBoard={() => setActiveView('board')} />
        ) : activeView === 'studio' ? (
          <ExperimentStudio onBackToBoard={() => setActiveView('board')} />
        ) : activeView === 'replay' ? (
          <GameReplayPage
            activeGameId={gameId}
            moveCount={gameState?.move_count ?? 0}
            onBackToBoard={() => setActiveView('board')}
          />
        ) : activeView === 'multiplayer' ? (
          <MultiplayerLobby onBackToBoard={() => setActiveView('board')} />
        ) : activeView === 'modes' ? (
          <ModeAndComparisonView
            currentMode={currentMode}
            currentOpponent={currentOpponent}
            onStartMode={handleStartMode}
            onBackToBoard={() => setActiveView('board')}
          />
        ) : isClassicalMode &&
          ['inspector', 'explorer', 'simulator', 'noise'].includes(activeView) ? (
          <div className="glass-panel rounded-3xl p-8 text-center space-y-4">
            <h2 className="text-xl font-bold text-slate-900">
              Classical Mode Has No Quantum State
            </h2>
            <p className="mx-auto max-w-xl text-sm text-slate-600">
              Your active session is running <strong>Classical Tic-Tac-Toe</strong>, which uses
              deterministic cells with no qubits, superposition, entanglement, or Qiskit circuit.
              Switch to Quantum Mode to use the State Inspector, Circuit Explorer, Probability
              Simulator, and Noise Lab.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <button
                type="button"
                onClick={() => handleStartMode('quantum', currentOpponent)}
                className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 cursor-pointer"
              >
                Start Quantum Game
              </button>
              <button
                type="button"
                onClick={() => setActiveView('board')}
                className="rounded-xl border border-sky-200 bg-white/80 px-5 py-2.5 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
              >
                ← Back to Classical Board
              </button>
            </div>
          </div>
        ) : activeView === 'inspector' ? (
          <QuantumStateInspector
            gameId={gameId}
            moveCount={gameState?.move_count ?? 0}
            onBackToBoard={() => setActiveView('board')}
          />
        ) : activeView === 'explorer' ? (
          <QuantumCircuitExplorer
            gameId={gameId}
            moveCount={gameState?.move_count ?? 0}
            onBackToBoard={() => setActiveView('board')}
          />
        ) : activeView === 'simulator' ? (
          <MeasurementSimulator
            gameId={gameId}
            moveCount={gameState?.move_count ?? 0}
            onBackToBoard={() => setActiveView('board')}
          />
        ) : activeView === 'noise' ? (
          <NoiseLaboratory
            gameId={gameId}
            moveCount={gameState?.move_count ?? 0}
            onBackToBoard={() => setActiveView('board')}
          />
        ) : (
          <>
            {/* Collapse Banner */}
            <CollapseBanner
              collapse={bannerCollapse}
              onDismiss={() => setBannerCollapse(null)}
            />

            {/* AI Thinking Indicator */}
            {isSubmitting && currentOpponent === 'ai' && (
              <div
                role="status"
                className="glass-card flex items-center gap-3 rounded-2xl border-indigo-300/80 bg-indigo-100/75 px-4 py-3 text-xs sm:text-sm text-indigo-900"
              >
                <span className="h-3 w-3 rounded-full bg-indigo-500 animate-ping" />
                <span>
                  {isClassicalMode
                    ? 'Classical Minimax AI is computing optimal move…'
                    : `Quantum AI (${currentDifficulty}) is evaluating superposition pairs, collapse branches, and rollouts…`}
                </span>
              </div>
            )}

            {/* Main 2-column area: 3x3 Board + Tabbed Side Panel */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
              {/* Left column: 3x3 Board & status */}
              <main className="flex flex-col gap-4 lg:col-span-7">
                {/* Instruction / Status bar */}
                <div className="glass-panel flex min-h-[50px] flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-3 text-xs sm:text-sm text-slate-700">
                  {gameState?.game_over ? (
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="font-medium">{gameState.last_event}</span>
                      <button
                        type="button"
                        onClick={() => setShowWinnerModal(true)}
                        className="shrink-0 font-semibold text-sky-700 hover:underline cursor-pointer"
                      >
                        Show Result
                      </button>
                    </div>
                  ) : selectedCell !== null ? (
                    <div className="flex w-full items-center justify-between gap-2">
                      <span>
                        First cell{' '}
                        <strong className="font-mono text-slate-900">#{selectedCell}</strong>{' '}
                        selected. Click a second empty cell to entangle{' '}
                        <span className="font-mono font-semibold text-sky-800">
                          {currentPlayer}
                          {toSubscript(nextMoveId)}
                        </span>
                        .
                      </span>
                      <button
                        type="button"
                        onClick={() => setSelectedCell(null)}
                        className="shrink-0 rounded-xl border border-sky-200 bg-white/80 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : isClassicalMode ? (
                    <span>
                      Classical Mode: Click <strong>one</strong> empty cell to place{' '}
                      <strong className="font-mono text-slate-900">{currentPlayer}</strong>.
                    </span>
                  ) : (
                    <span>
                      Click <strong>two</strong> non-collapsed cells to place quantum mark{' '}
                      <span className="font-mono font-semibold text-sky-800">
                        {currentPlayer}
                        {toSubscript(nextMoveId)}
                      </span>
                      .
                    </span>
                  )}
                </div>

                {/* 3x3 Quantum Board */}
                <div className="glass-panel w-full rounded-3xl p-4 sm:p-5 space-y-3">
                  {gameState ? (
                    <div
                      role="grid"
                      aria-label="Quantum Tic-Tac-Toe 3 by 3 board"
                      className="mx-auto grid w-full max-w-[500px] grid-cols-3 gap-3 sm:gap-4"
                    >
                      {Array.from({ length: 9 }, (_, index) => (
                        <BoardCell
                          key={index}
                          index={index}
                          classicalMark={gameState.classical_marks[index]}
                          quantumMarks={gameState.quantum_marks[index] || []}
                          isSelected={selectedCell === index}
                          isEntangledHighlight={entangledPartnerSet.has(index)}
                          isCollapsedFlash={flashSet.has(index)}
                          isWinningCell={winningSet.has(index)}
                          disabled={gameState.game_over || isSubmitting}
                          currentPlayer={currentPlayer}
                          onSelect={handleSelectCell}
                          onHoverCell={setHoveredCell}
                          buttonRef={(el) => {
                            boardCellRefs.current[index] = el;
                          }}
                          onNavigateCell={(nextIdx) => {
                            boardCellRefs.current[nextIdx]?.focus();
                          }}
                        />
                      ))}
                    </div>
                  ) : (
                    <div className="mx-auto grid w-full max-w-[500px] grid-cols-3 gap-3 sm:gap-4">
                      {Array.from({ length: 9 }, (_, idx) => (
                        <div
                          key={idx}
                          className="aspect-square animate-pulse rounded-2xl border-2 border-white/80 bg-white/50"
                        />
                      ))}
                    </div>
                  )}
                  <p className="text-center text-[11px] font-medium text-slate-700">
                    Keyboard tip: Use <kbd className="rounded border border-sky-300 bg-white/90 px-1.5 py-0.5 font-mono text-[10px]">Arrow Keys</kbd> to move across squares and <kbd className="rounded border border-sky-300 bg-white/90 px-1.5 py-0.5 font-mono text-[10px]">Enter</kbd> or <kbd className="rounded border border-sky-300 bg-white/90 px-1.5 py-0.5 font-mono text-[10px]">Space</kbd> to select.
                  </p>
                </div>

                {/* AI Move & Structured Explanation */}
                {gameState?.ai_move?.explanation && (
                  <section className="glass-panel rounded-3xl border-indigo-300/70 bg-indigo-50/75 p-4 sm:p-5 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="rounded-md border border-indigo-300 bg-indigo-100 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-indigo-800">
                          AI Move ({gameState.ai_move.explanation.difficulty})
                        </span>
                        <span className="font-mono text-xs font-bold text-slate-900">
                          {gameState.ai_move.cell !== undefined
                            ? `Player ${gameState.ai_move.player} → Cell ${gameState.ai_move.cell}`
                            : `Player ${gameState.ai_move.player} → Cells (${gameState.ai_move.cell_a}, ${gameState.ai_move.cell_b})`}
                        </span>
                      </div>
                      {gameState.ai_move.explanation.evaluation_time_ms !== undefined && (
                        <span className="font-mono text-[11px] text-indigo-700">
                          {gameState.ai_move.explanation.candidates_evaluated} candidates ·{' '}
                          {gameState.ai_move.explanation.rollouts_run} rollouts ·{' '}
                          {gameState.ai_move.explanation.evaluation_time_ms} ms
                        </span>
                      )}
                    </div>

                    <p className="text-xs leading-relaxed text-slate-700">
                      {gameState.ai_move.explanation.summary}
                    </p>

                    {Array.isArray(gameState.ai_move.explanation.reasons) &&
                      gameState.ai_move.explanation.reasons.length > 0 && (
                        <ul className="list-disc pl-4 space-y-1 text-[11px] text-slate-600">
                          {gameState.ai_move.explanation.reasons.map((r, idx) => (
                            <li key={idx}>{r}</li>
                          ))}
                        </ul>
                      )}

                    {Array.isArray(gameState.ai_move.explanation.top_candidates) &&
                      gameState.ai_move.explanation.top_candidates.length > 0 && (
                        <div className="flex flex-wrap gap-2 pt-1 font-mono text-[10px] text-slate-700">
                          <span className="text-slate-500">Top options:</span>
                          {gameState.ai_move.explanation.top_candidates.map((cand, idx) => (
                            <span
                              key={idx}
                              className="rounded-lg border border-sky-200 bg-white/80 px-2 py-0.5"
                            >
                              ({cand.cell_a},{cand.cell_b}) EV={cand.expected_value}
                            </span>
                          ))}
                        </div>
                      )}
                  </section>
                )}

                {/* Event log / move history below board */}
                {gameState?.event_log && <EventLog events={gameState.event_log} />}
              </main>

              {/* Right column: Tabbed Side Panel (Quantum) or Classical Mode Card */}
              <div className="lg:col-span-5">
                {isClassicalMode ? (
                  <aside className="glass-panel rounded-3xl p-5 space-y-4">
                    <div className="flex items-center justify-between">
                      <h2 className="text-sm font-bold uppercase tracking-wider text-teal-800">
                        Classical Mode Details
                      </h2>
                      <span className="rounded-full border border-teal-400/60 bg-teal-100/80 px-2.5 py-0.5 text-[11px] font-semibold text-teal-800">
                        Deterministic
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-slate-700">
                      Classical Tic-Tac-Toe places one permanent mark per turn. Unlike Quantum
                      Tic-Tac-Toe, there are <strong>no superposition states</strong>,{' '}
                      <strong>no entanglement graph</strong>, and{' '}
                      <strong>no measurement collapse</strong>.
                    </p>
                    <div className="glass-card rounded-2xl p-3.5 text-xs text-slate-700 space-y-1.5">
                      <div>
                        <strong className="text-slate-900">Opponent:</strong>{' '}
                        {currentOpponent === 'ai'
                          ? 'Optimal Minimax AI (O)'
                          : 'Local Human vs Human'}
                      </div>
                      <div>
                        <strong className="text-slate-900">State Space:</strong> 3⁹ deterministic
                        board configurations
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveView('modes')}
                      className="w-full rounded-xl border border-sky-300 bg-sky-100/80 px-4 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-100 cursor-pointer"
                    >
                      Compare Classical vs Quantum →
                    </button>
                  </aside>
                ) : (
                  <SidePanel
                    graph={gameState?.graph}
                    collapsingEdges={collapsingEdges}
                    collapseNodes={collapseNodes}
                    circuitData={circuitData}
                    onRefreshCircuit={refreshCircuit}
                  />
                )}
              </div>
            </div>
          </>
        )}
        </div>
      </div>

      {/* Winner / Draw Modal */}
      {showWinnerModal && (
        <WinnerModal
          winner={gameState?.winner}
          winningLine={gameState?.winning_line}
          onPlayAgain={handleNewGame}
          onOpenReplay={() => {
            setShowWinnerModal(false);
            setActiveView('replay');
          }}
          onClose={() => setShowWinnerModal(false)}
        />
      )}
    </div>
  );
}
