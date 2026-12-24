export default function WinnerModal({ winner, winningLine, onPlayAgain, onClose }) {
  if (!winner) return null;

  const isDraw = winner === 'DRAW';
  const isX = winner === 'X';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="winner-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
    >
      <div className="animate-spooky-pop w-full max-w-md rounded-3xl border border-slate-700/80 bg-slate-900 p-7 text-center shadow-[0_24px_64px_rgba(0,0,0,0.65)]">
        <div
          className={`mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl border text-3xl font-bold ${
            isDraw
              ? 'border-amber-400/40 bg-amber-500/15 text-amber-300'
              : isX
              ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-300 shadow-[0_0_24px_rgba(34,211,238,0.3)]'
              : 'border-fuchsia-400/50 bg-fuchsia-500/15 text-fuchsia-300 shadow-[0_0_24px_rgba(232,121,249,0.3)]'
          }`}
        >
          {isDraw ? '⚖' : winner}
        </div>

        <h2 id="winner-modal-title" className="text-2xl font-bold tracking-tight text-white">
          {isDraw ? "It's a Quantum Draw!" : `Player ${winner} Wins!`}
        </h2>

        <p className="mt-2 text-sm text-slate-400">
          {isDraw
            ? 'No classical three-in-a-row winner emerged from the collapsed board.'
            : `Classical three-in-a-row locked on cells (${(winningLine || []).join(', ')}).`}
        </p>

        <div className="mt-6 flex flex-col sm:flex-row gap-3">
          <button
            type="button"
            onClick={onPlayAgain}
            className="flex-1 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-cyan-500/20 transition hover:brightness-110 active:scale-[0.98] cursor-pointer"
          >
            Play Again
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-700 bg-slate-800/80 px-5 py-3 text-sm font-medium text-slate-300 transition hover:border-slate-500 hover:text-white cursor-pointer"
          >
            Inspect Board
          </button>
        </div>
      </div>
    </div>
  );
}
