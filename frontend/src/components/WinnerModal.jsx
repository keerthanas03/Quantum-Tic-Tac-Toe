import { useEffect, useRef } from 'react';

export default function WinnerModal({ winner, winningLine, onPlayAgain, onOpenReplay, onClose }) {
  const playAgainBtnRef = useRef(null);

  useEffect(() => {
    if (!winner) return undefined;
    playAgainBtnRef.current?.focus();

    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [winner, onClose]);

  if (!winner) return null;

  const isDraw = winner === 'DRAW';
  const isX = winner === 'X';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="winner-modal-title"
      aria-describedby="winner-modal-desc"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-md"
    >
      <div className="animate-spooky-pop glass-panel relative w-full max-w-md rounded-3xl bg-white/95 p-7 text-center shadow-[0_24px_64px_rgba(3,12,34,0.55)]">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close result dialog"
          className="absolute right-4 top-4 inline-flex h-8 w-8 items-center justify-center rounded-full border border-sky-200 bg-sky-50 text-sm font-bold text-slate-700 hover:bg-sky-100 cursor-pointer"
        >
          ×
        </button>

        <div
          aria-hidden="true"
          className={`mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl border-2 text-3xl font-bold ${
            isDraw
              ? 'border-amber-500 bg-amber-100 text-amber-800'
              : isX
              ? 'border-sky-600 bg-sky-100 text-sky-800 shadow-[0_6px_24px_rgba(14,165,233,0.25)]'
              : 'border-dashed border-indigo-600 bg-indigo-100 text-indigo-800 shadow-[0_6px_24px_rgba(99,102,241,0.25)]'
          }`}
        >
          {isDraw ? '⚖' : winner}
        </div>

        <h2 id="winner-modal-title" className="text-2xl font-bold tracking-tight text-slate-900">
          {isDraw ? "It's a Quantum Draw!" : `Player ${winner} Wins!`}
        </h2>

        <p id="winner-modal-desc" className="mt-2 text-sm text-slate-700">
          {isDraw
            ? 'No classical three-in-a-row winner emerged from the collapsed board.'
            : `Classical three-in-a-row locked on cells (${(winningLine || []).join(', ')}).`}
        </p>

        <div className="mt-6 flex flex-col sm:flex-row gap-2.5">
          <button
            ref={playAgainBtnRef}
            type="button"
            onClick={onPlayAgain}
            className="flex-1 rounded-xl bg-gradient-to-r from-blue-600 via-sky-500 to-cyan-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-900/25 transition hover:brightness-110 active:scale-[0.98] cursor-pointer"
          >
            Play Again
          </button>
          {onOpenReplay && (
            <button
              type="button"
              onClick={onOpenReplay}
              className="rounded-xl border border-amber-500/80 bg-amber-100 px-4 py-3 text-sm font-semibold text-amber-950 transition hover:bg-amber-200 cursor-pointer"
            >
              Watch Replay
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-sky-300 bg-white px-5 py-3 text-sm font-semibold text-slate-800 transition hover:bg-sky-50 cursor-pointer"
          >
            Inspect Board
          </button>
        </div>
      </div>
    </div>
  );
}
