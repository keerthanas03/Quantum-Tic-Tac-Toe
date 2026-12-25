const SUBSCRIPTS = ['₀', '₁', '₂', '₃', '₄', '₅', '₆', '₇', '₈', '₉'];

export function toSubscript(num) {
  return String(num)
    .split('')
    .map((digit) => SUBSCRIPTS[Number(digit)] ?? digit)
    .join('');
}

export default function BoardCell({
  index,
  classicalMark,
  quantumMarks,
  isSelected,
  isEntangledHighlight,
  isCollapsedFlash,
  isWinningCell,
  disabled,
  currentPlayer,
  onSelect,
  onHoverCell,
}) {
  const isCollapsed = classicalMark !== null;
  const isInteractive = !disabled && !isCollapsed;

  const borderAndBg = (() => {
    if (isWinningCell) {
      return classicalMark === 'X'
        ? 'border-sky-500 bg-sky-100/85 shadow-[0_8px_28px_rgba(14,165,233,0.28)]'
        : 'border-indigo-500 bg-indigo-100/85 shadow-[0_8px_28px_rgba(99,102,241,0.28)]';
    }
    if (isCollapsedFlash) {
      return 'border-amber-400 bg-amber-100/80 shadow-[0_6px_22px_rgba(245,158,11,0.22)]';
    }
    if (isSelected) {
      return currentPlayer === 'X'
        ? 'border-sky-500 bg-sky-100/80 ring-2 ring-sky-400/70 shadow-[0_8px_24px_rgba(14,165,233,0.25)]'
        : 'border-indigo-500 bg-indigo-100/80 ring-2 ring-indigo-400/70 shadow-[0_8px_24px_rgba(99,102,241,0.25)]';
    }
    if (isEntangledHighlight) {
      return 'border-cyan-500/80 bg-cyan-50/85 shadow-[0_6px_18px_rgba(6,182,212,0.18)]';
    }
    if (isCollapsed) {
      return 'border-sky-200/90 bg-white/85 shadow-sm';
    }
    return 'border-white/85 bg-white/62 hover:border-sky-300 hover:bg-white/82 shadow-[0_4px_16px_-4px_rgba(14,116,144,0.10)]';
  })();

  return (
    <button
      type="button"
      disabled={!isInteractive && !isSelected}
      onClick={() => onSelect(index)}
      onMouseEnter={() => onHoverCell(index)}
      onMouseLeave={() => onHoverCell(null)}
      aria-label={`Cell ${index}${classicalMark ? `, classical ${classicalMark}` : ''}`}
      className={`group relative flex aspect-square w-full flex-col justify-between rounded-2xl border-2 p-2.5 sm:p-3.5 text-left backdrop-blur-md transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 ${borderAndBg} ${
        isCollapsedFlash ? 'animate-collapse-flash' : ''
      } ${
        isInteractive || isSelected ? 'cursor-pointer active:scale-[0.98]' : 'cursor-default'
      }`}
    >
      {/* Top bar: cell/qubit index and status tag */}
      <div className="flex w-full items-center justify-between gap-1">
        <span className="font-mono text-[11px] font-semibold tracking-tight text-slate-500 group-hover:text-sky-700">
          {index} · q{toSubscript(index)}
        </span>

        {isSelected && (
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
              currentPlayer === 'X'
                ? 'bg-sky-500/15 text-sky-800 border border-sky-400/50'
                : 'bg-indigo-500/15 text-indigo-800 border border-indigo-400/50'
            }`}
          >
            1st
          </span>
        )}

        {!isSelected && isCollapsed && (
          <span className="rounded-full border border-sky-200 bg-sky-50/90 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-sky-700">
            Locked
          </span>
        )}
      </div>

      {/* Center: Classical bold mark OR Spooky pill badges */}
      <div className="flex flex-1 items-center justify-center overflow-hidden py-1">
        {isCollapsed ? (
          <span
            className={`animate-classical-lock select-none text-5xl sm:text-6xl font-bold leading-none tracking-tight ${
              classicalMark === 'X'
                ? 'text-sky-600 drop-shadow-[0_2px_10px_rgba(2,132,199,0.28)]'
                : 'text-indigo-600 drop-shadow-[0_2px_10px_rgba(79,70,229,0.28)]'
            }`}
          >
            {classicalMark}
          </span>
        ) : quantumMarks.length > 0 ? (
          <div className="flex max-h-full w-full flex-wrap items-center justify-center gap-1.5 overflow-y-auto py-0.5">
            {quantumMarks.map((mark) => {
              const isX = mark.player === 'X';
              return (
                <span
                  key={`${mark.move_id}-${mark.paired_cell}`}
                  title={`Move #${mark.move_id}: ${mark.player} entangled between Cell ${index} & Cell ${mark.paired_cell}`}
                  className={`animate-spooky-pop inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-xs sm:text-sm font-semibold shadow-xs ${
                    isX
                      ? 'border-sky-400/55 bg-sky-100/85 text-sky-800'
                      : 'border-indigo-400/50 bg-indigo-100/85 text-indigo-800'
                  }`}
                >
                  <span>
                    {mark.player}
                    {toSubscript(mark.move_id)}
                  </span>
                  <span className="text-[10px] opacity-70">↔{mark.paired_cell}</span>
                </span>
              );
            })}
          </div>
        ) : (
          <span className="text-xs font-medium text-sky-600/60 opacity-0 transition-opacity group-hover:opacity-100">
            {isSelected ? 'Selected' : 'Select'}
          </span>
        )}
      </div>

      {/* Bottom subtle entanglement count */}
      <div className="flex h-3.5 w-full items-center justify-end">
        {!isCollapsed && quantumMarks.length > 0 && (
          <span className="font-mono text-[10px] font-medium text-slate-500">
            |ψ⟩ ×{quantumMarks.length}
          </span>
        )}
      </div>
    </button>
  );
}
