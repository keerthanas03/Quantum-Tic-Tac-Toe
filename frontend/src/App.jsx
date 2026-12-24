import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchCircuit, fetchState, postMove, startNewGame } from './api';
import BoardCell, { toSubscript } from './components/BoardCell';
import CollapseBanner from './components/CollapseBanner';
import EventLog from './components/EventLog';
import SidePanel from './components/SidePanel';
import WinnerModal from './components/WinnerModal';

export default function App() {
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

  const flashTimerRef = useRef(null);

  const refreshCircuit = useCallback(async () => {
    try {
      const data = await fetchCircuit();
      setCircuitData(data);
    } catch {
      // Keep existing state; main error banner handles connectivity issues.
    }
  }, []);

  const loadGameState = useCallback(async () => {
    try {
      setErrorMsg('');
      const state = await fetchState();
      setGameState(state);
      if (state.winner) {
        setShowWinnerModal(true);
      }
      await refreshCircuit();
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
      const freshState = await startNewGame();
      setGameState(freshState);
      setSelectedCell(null);
      setHoveredCell(null);
      setBannerCollapse(null);
      setCollapsedFlashCells([]);
      setCollapsingEdges([]);
      setCollapseNodes([]);
      setShowWinnerModal(false);
      await refreshCircuit();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to start a new game.');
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

    // Deselect if clicking the first selected cell again.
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
      const updatedState = await postMove(firstCell, cellIndex);
      setGameState(updatedState);
      await refreshCircuit();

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

  const currentPlayer = gameState?.current_player || 'X';
  const nextMoveId = (gameState?.move_count || 0) + 1;
  const isXTurn = currentPlayer === 'X';

  return (
    <div className="min-h-screen bg-[radial-gradient(ellipse_at_top,_rgba(34,211,238,0.12),_transparent_50%),radial-gradient(ellipse_at_bottom_right,_rgba(217,70,239,0.10),_transparent_50%)] bg-slate-950 px-4 py-6 sm:px-6 sm:py-8">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-5">
        {/* Header */}
        <header className="flex flex-col gap-4 rounded-2xl border border-slate-800/90 bg-slate-900/75 px-5 py-4 backdrop-blur-md sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500/25 to-fuchsia-500/25 border border-cyan-400/30 font-mono text-sm font-bold text-cyan-300">
                |ψ⟩
              </span>
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white">
                Quantum Tic-Tac-Toe
              </h1>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Superposition moves entangle two squares until a closed loop collapses them.
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 sm:justify-end">
            {/* Turn indicator */}
            <div
              className={`flex items-center gap-2.5 rounded-xl border px-3.5 py-2 text-sm font-semibold transition-colors ${
                gameState?.winner
                  ? 'border-amber-400/40 bg-amber-500/10 text-amber-200'
                  : isXTurn
                  ? 'border-cyan-400/45 bg-cyan-500/15 text-cyan-200 shadow-[0_0_16px_rgba(34,211,238,0.18)]'
                  : 'border-fuchsia-400/45 bg-fuchsia-500/15 text-fuchsia-200 shadow-[0_0_16px_rgba(232,121,249,0.18)]'
              }`}
            >
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  gameState?.winner
                    ? 'bg-amber-400'
                    : isXTurn
                    ? 'bg-cyan-400 animate-pulse'
                    : 'bg-fuchsia-400 animate-pulse'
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
                <span className="rounded-md bg-slate-950/60 px-1.5 py-0.5 font-mono text-xs">
                  {currentPlayer}
                  {toSubscript(nextMoveId)}
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={handleNewGame}
              disabled={isSubmitting}
              className="rounded-xl border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-semibold text-white transition hover:border-cyan-400/60 hover:bg-slate-700 active:scale-[0.98] disabled:opacity-50 cursor-pointer"
            >
              New Game
            </button>
          </div>
        </header>

        {/* Error notice */}
        {errorMsg && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-2xl border border-rose-500/45 bg-rose-500/15 px-4 py-3 text-sm text-rose-200"
          >
            <span>{errorMsg}</span>
            <button
              type="button"
              onClick={loadGameState}
              className="shrink-0 rounded-lg border border-rose-400/40 bg-rose-500/20 px-3 py-1 text-xs font-semibold text-rose-100 hover:bg-rose-500/30 cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {/* Collapse Banner */}
        <CollapseBanner
          collapse={bannerCollapse}
          onDismiss={() => setBannerCollapse(null)}
        />

        {/* Main 2-column area: 3x3 Board + Tabbed Side Panel */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
          {/* Left column: 3x3 Board & status */}
          <main className="flex flex-col gap-4 lg:col-span-7">
            {/* Instruction / Status bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-slate-900/50 px-4 py-2.5 text-xs sm:text-sm text-slate-300">
              {gameState?.game_over ? (
                <div className="flex w-full items-center justify-between gap-2">
                  <span>{gameState.last_event}</span>
                  <button
                    type="button"
                    onClick={() => setShowWinnerModal(true)}
                    className="shrink-0 font-semibold text-cyan-300 hover:underline cursor-pointer"
                  >
                    Show Result
                  </button>
                </div>
              ) : selectedCell !== null ? (
                <div className="flex w-full items-center justify-between gap-2">
                  <span>
                    First cell{' '}
                    <strong className="font-mono text-white">#{selectedCell}</strong>{' '}
                    selected. Click a second empty cell to entangle{' '}
                    <span className="font-mono font-semibold text-white">
                      {currentPlayer}
                      {toSubscript(nextMoveId)}
                    </span>
                    .
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedCell(null)}
                    className="shrink-0 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300 hover:text-white cursor-pointer"
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <span>
                  Click <strong>two</strong> non-collapsed cells to place quantum mark{' '}
                  <span className="font-mono font-semibold text-white">
                    {currentPlayer}
                    {toSubscript(nextMoveId)}
                  </span>
                  .
                </span>
              )}
            </div>

            {/* 3x3 Quantum Board */}
            <div className="mx-auto w-full max-w-[540px] lg:max-w-none">
              {gameState ? (
                <div className="grid grid-cols-3 gap-3 sm:gap-4 rounded-3xl border border-slate-800/90 bg-slate-900/45 p-3 sm:p-4 shadow-2xl">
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
                    />
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-3 gap-3 sm:gap-4 rounded-3xl border border-slate-800 bg-slate-900/45 p-4">
                  {Array.from({ length: 9 }, (_, idx) => (
                    <div
                      key={idx}
                      className="aspect-square animate-pulse rounded-2xl border-2 border-slate-800 bg-slate-900/70"
                    />
                  ))}
                </div>
              )}
            </div>

            {/* Event log / move history below board */}
            {gameState?.event_log && <EventLog events={gameState.event_log} />}
          </main>

          {/* Right column: Tabbed Side Panel */}
          <div className="lg:col-span-5">
            <SidePanel
              graph={gameState?.graph}
              collapsingEdges={collapsingEdges}
              collapseNodes={collapseNodes}
              circuitData={circuitData}
              onRefreshCircuit={refreshCircuit}
            />
          </div>
        </div>
      </div>

      {/* Winner / Draw Modal */}
      {showWinnerModal && (
        <WinnerModal
          winner={gameState?.winner}
          winningLine={gameState?.winning_line}
          onPlayAgain={handleNewGame}
          onClose={() => setShowWinnerModal(false)}
        />
      )}
    </div>
  );
}
