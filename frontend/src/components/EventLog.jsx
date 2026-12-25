import { useEffect, useRef } from 'react';

const TYPE_STYLES = {
  move: {
    badge: 'Move',
    pill: 'border-sky-300/70 bg-sky-100/80 text-sky-800',
    row: 'border-white/80 bg-white/65 text-slate-700',
  },
  collapse: {
    badge: 'Collapse',
    pill: 'border-amber-400/70 bg-amber-100/85 text-amber-800',
    row: 'border-amber-300/70 bg-amber-50/85 text-amber-950',
  },
  win: {
    badge: 'Win',
    pill: 'border-teal-400/70 bg-teal-100/85 text-teal-800',
    row: 'border-teal-300/70 bg-teal-50/85 text-teal-950',
  },
  draw: {
    badge: 'Draw',
    pill: 'border-amber-400/65 bg-amber-100/80 text-amber-800',
    row: 'border-amber-300/65 bg-amber-50/80 text-amber-950',
  },
  info: {
    badge: 'Start',
    pill: 'border-sky-300/70 bg-sky-100/80 text-sky-800',
    row: 'border-white/80 bg-white/60 text-slate-600',
  },
};

export default function EventLog({ events = [] }) {
  const listRef = useRef(null);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [events.length]);

  return (
    <section
      aria-label="Move history and event log"
      className="glass-panel rounded-3xl p-4 sm:p-5"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
          Move History &amp; Event Log
        </h2>
        <span className="rounded-full border border-sky-200 bg-white/80 px-2.5 py-0.5 font-mono text-[11px] font-medium text-sky-800">
          {events.length} {events.length === 1 ? 'event' : 'events'}
        </span>
      </div>

      <ol
        ref={listRef}
        className="max-h-52 space-y-1.5 overflow-y-auto pr-1 text-xs leading-relaxed"
      >
        {events.map((entry) => {
          const style = TYPE_STYLES[entry.type] || TYPE_STYLES.info;
          const badgeColor =
            entry.type === 'move' && entry.player === 'X'
              ? 'border-sky-400/60 bg-sky-100/90 text-sky-800'
              : entry.type === 'move' && entry.player === 'O'
              ? 'border-indigo-400/60 bg-indigo-100/90 text-indigo-800'
              : style.pill;

          return (
            <li
              key={entry.id}
              className={`flex items-start gap-2.5 rounded-xl border px-3 py-2 backdrop-blur-xs ${style.row}`}
            >
              <span
                className={`mt-0.5 shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide ${badgeColor}`}
              >
                {style.badge}
              </span>
              <span className="flex-1">{entry.message}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
