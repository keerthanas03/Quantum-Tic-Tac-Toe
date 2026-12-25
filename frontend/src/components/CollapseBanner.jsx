import { useEffect } from 'react';

export default function CollapseBanner({ collapse, onDismiss }) {
  useEffect(() => {
    if (!collapse) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        onDismiss();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [collapse, onDismiss]);

  if (!collapse) return null;

  const collapsedSummary = Object.entries(collapse.collapsed_cells || {})
    .sort(([a], [b]) => Number(a) - Number(b))
    .map(([cell, mark]) => `Cell ${cell} = ${mark}`)
    .join(', ');

  return (
    <div
      role="status"
      aria-live="polite"
      className="animate-spooky-pop glass-panel flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border-amber-400 bg-gradient-to-r from-amber-100/95 via-white/90 to-sky-100/90 px-5 py-3.5 shadow-[0_10px_28px_rgba(245,158,11,0.22)]"
    >
      <div className="flex items-start sm:items-center gap-3">
        <span
          aria-hidden="true"
          className="mt-0.5 sm:mt-0 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-amber-500/70 bg-amber-100 text-amber-800 font-bold"
        >
          ⚡
        </span>
        <div className="space-y-0.5 text-sm">
          <p className="font-semibold text-amber-950">
            Loop detected! Qubits collapsed →{' '}
            <span className="text-slate-950">{collapsedSummary}</span>
          </p>
          <p className="font-mono text-xs text-slate-700">
            Cycle [{(collapse.cycle_nodes || []).join(' – ')}] · StatevectorSampler shot:{' '}
            <span className="font-semibold text-amber-900">|{collapse.bitstring}⟩</span>
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss collapse notification"
        className="self-end sm:self-center rounded-xl border border-sky-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-800 transition hover:bg-sky-50 cursor-pointer"
      >
        Dismiss
      </button>
    </div>
  );
}
