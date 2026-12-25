export default function WinnerModal({ winner, winningLine, onPlayAgain, onOpenReplay, onClose }) {
  if (!winner) return null;

  const isDraw = winner === 'DRAW';
  const isX = winner === 'X';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="winner-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-sky-950/35 p-4 backdrop-blur-md"
    >
      <div className="animate-spooky-pop glass-panel w-full max-w-md rounded-3xl bg-white/85 p-7 text-center shadow-[0_24px_64px_rgba(14,116,144,0.28)]">
        <div
          className={`mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl border text-3xl font-bold ${
            isDraw
              ? 'border-amber-400/60 bg-amber-100 text-amber-700'
              : isX
              ? 'border-sky-400/60 bg-sky-100 text-sky-700 shadow-[0_6px_24px_rgba(14,165,233,0.25)]'
              : 'border-indigo-400/60 bg-indigo-100 text-indigo-700 shadow-[0_6px_24px_rgba(99,102,241,0.25)]'
          }`}
        >
          {isDraw ? '⚖' : winner}
        </div>

        <h2 id="winner-modal-title" className="text-2xl font-bold tracking-tight text-slate-900">
          {isDraw ? "It's a Quantum Draw!" : `Player ${winner} Wins!`}
        </h2>

        <p className="mt-2 text-sm text-slate-600">
          {isDraw
            ? 'No classical three-in-a-row winner emerged from the collapsed board.'
            : `Classical three-in-a-row locked on cells (${(winningLine || []).join(', ')}).`}
        </p>

        <div className="mt-6 flex flex-col sm:flex-row gap-2.5">
          <button
            type="button"
            onClick={onPlayAgain}
            className="flex-1 rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-sky-500/25 transition hover:brightness-105 active:scale-[0.98] cursor-pointer"
          >
            Play Again
          </button>
          {onOpenReplay && (
            <button
              type="button"
              onClick={onOpenReplay}
              className="rounded-xl border border-amber-400/70 bg-amber-100/90 px-4 py-3 text-sm font-semibold text-amber-900 transition hover:bg-amber-200/80 cursor-pointer"
            >
              Watch Replay
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-sky-200 bg-white/80 px-5 py-3 text-sm font-semibold text-slate-700 transition hover:bg-white cursor-pointer"
          >
            Inspect Board
          </button>
        </div>
      </div>
    </div>
  );
}
