import { useEffect, useRef } from 'react';

const TYPE_STYLES = {
  move: {
    badge: 'Move',
    pill: 'border-slate-700 bg-slate-800 text-slate-300',
    row: 'border-slate-800/80 bg-slate-900/50 text-slate-300',
  },
  collapse: {
    badge: 'Collapse',
    pill: 'border-amber-400/40 bg-amber-500/15 text-amber-300',
    row: 'border-amber-400/30 bg-amber-500/10 text-amber-100',
  },
  win: {
    badge: 'Win',
    pill: 'border-emerald-400/45 bg-emerald-500/15 text-emerald-300',
    row: 'border-emerald-400/35 bg-emerald-500/10 text-emerald-100',
  },
  draw: {
    badge: 'Draw',
    pill: 'border-amber-400/40 bg-amber-500/15 text-amber-200',
    row: 'border-amber-400/30 bg-amber-500/10 text-amber-100',
  },
  info: {
    badge: 'Start',
    pill: 'border-cyan-400/35 bg-cyan-500/10 text-cyan-300',
    row: 'border-slate-800/80 bg-slate-900/40 text-slate-400',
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
      className="rounded-2xl border border-slate-800/90 bg-slate-900/60 p-3.5 backdrop-blur-md"
    >
      <div className="mb-2.5 flex items-center justify-between">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
          Move History &amp; Event Log
        </h2>
        <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-400">
          {events.length} {events.length === 1 ? 'event' : 'events'}
        </span>
      </div>

      <ol
        ref={listRef}
        className="max-h-48 space-y-1.5 overflow-y-auto pr-1 text-xs leading-relaxed"
      >
        {events.map((entry) => {
          const style = TYPE_STYLES[entry.type] || TYPE_STYLES.info;
          const badgeColor =
            entry.type === 'move' && entry.player === 'X'
              ? 'border-cyan-400/40 bg-cyan-500/15 text-cyan-300'
              : entry.type === 'move' && entry.player === 'O'
              ? 'border-fuchsia-400/40 bg-fuchsia-500/15 text-fuchsia-300'
              : style.pill;

          return (
            <li
              key={entry.id}
              className={`flex items-start gap-2.5 rounded-xl border px-3 py-2 ${style.row}`}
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
