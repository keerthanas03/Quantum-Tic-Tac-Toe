export default function CollapseBanner({ collapse, onDismiss }) {
  if (!collapse) return null;

  const collapsedSummary = Object.entries(collapse.collapsed_cells || {})
    .sort(([a], [b]) => Number(a) - Number(b))
    .map(([cell, mark]) => `Cell ${cell} = ${mark}`)
    .join(', ');

  return (
    <div
      role="status"
      aria-live="polite"
      className="animate-spooky-pop flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border border-amber-400/45 bg-gradient-to-r from-amber-500/15 via-slate-900/95 to-cyan-500/10 px-4 py-3 shadow-[0_0_28px_rgba(251,191,36,0.18)]"
    >
      <div className="flex items-start sm:items-center gap-3">
        <span className="mt-0.5 sm:mt-0 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-amber-400/40 bg-amber-400/20 text-amber-300 font-bold">
          ⚡
        </span>
        <div className="space-y-0.5 text-sm">
          <p className="font-semibold text-amber-200">
            Loop detected! Qubits collapsed →{' '}
            <span className="text-white">{collapsedSummary}</span>
          </p>
          <p className="font-mono text-xs text-slate-400">
            Cycle [{(collapse.cycle_nodes || []).join(' – ')}] · StatevectorSampler shot:{' '}
            <span className="text-amber-300">|{collapse.bitstring}⟩</span>
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={onDismiss}
        className="self-end sm:self-center rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:border-slate-500 hover:text-white cursor-pointer"
      >
        Dismiss
      </button>
    </div>
  );
}
