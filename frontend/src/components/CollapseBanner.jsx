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
      className="animate-spooky-pop glass-panel flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border-amber-300/80 bg-gradient-to-r from-amber-100/85 via-white/75 to-sky-100/80 px-5 py-3.5 shadow-[0_10px_28px_rgba(245,158,11,0.16)]"
    >
      <div className="flex items-start sm:items-center gap-3">
        <span className="mt-0.5 sm:mt-0 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-amber-400/60 bg-amber-100 text-amber-700 font-bold">
          ⚡
        </span>
        <div className="space-y-0.5 text-sm">
          <p className="font-semibold text-amber-900">
            Loop detected! Qubits collapsed →{' '}
            <span className="text-slate-900">{collapsedSummary}</span>
          </p>
          <p className="font-mono text-xs text-slate-600">
            Cycle [{(collapse.cycle_nodes || []).join(' – ')}] · StatevectorSampler shot:{' '}
            <span className="font-semibold text-amber-800">|{collapse.bitstring}⟩</span>
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={onDismiss}
        className="self-end sm:self-center rounded-xl border border-sky-200 bg-white/80 px-3 py-1 text-xs font-semibold text-slate-700 transition hover:bg-white cursor-pointer"
      >
        Dismiss
      </button>
    </div>
  );
}
