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
        ? 'border-cyan-400 bg-cyan-950/50 shadow-[0_0_28px_rgba(34,211,238,0.35)]'
        : 'border-fuchsia-400 bg-fuchsia-950/50 shadow-[0_0_28px_rgba(232,121,249,0.35)]';
    }
    if (isCollapsedFlash) {
      return 'border-amber-400 bg-amber-950/35';
    }
    if (isSelected) {
      return currentPlayer === 'X'
        ? 'border-cyan-400 bg-cyan-950/40 ring-2 ring-cyan-400/70 shadow-[0_0_26px_rgba(34,211,238,0.45)]'
        : 'border-fuchsia-400 bg-fuchsia-950/40 ring-2 ring-fuchsia-400/70 shadow-[0_0_26px_rgba(232,121,249,0.45)]';
    }
    if (isEntangledHighlight) {
      return 'border-indigo-400/80 bg-indigo-950/35 shadow-[0_0_16px_rgba(129,140,248,0.28)]';
    }
    if (isCollapsed) {
      return 'border-slate-700/80 bg-slate-900/90';
    }
    return 'border-slate-800 bg-slate-900/65 hover:border-slate-600 hover:bg-slate-800/75';
  })();

  return (
    <button
      type="button"
      disabled={!isInteractive && !isSelected}
      onClick={() => onSelect(index)}
      onMouseEnter={() => onHoverCell(index)}
      onMouseLeave={() => onHoverCell(null)}
      aria-label={`Cell ${index}${classicalMark ? `, classical ${classicalMark}` : ''}`}
      className={`group relative flex aspect-square w-full flex-col justify-between rounded-2xl border-2 p-2.5 sm:p-3.5 text-left transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${borderAndBg} ${
        isCollapsedFlash ? 'animate-collapse-flash' : ''
      } ${
        isInteractive || isSelected ? 'cursor-pointer active:scale-[0.98]' : 'cursor-default'
      }`}
    >
      {/* Top bar: cell/qubit index and status tag */}
      <div className="flex w-full items-center justify-between gap-1">
        <span className="font-mono text-[11px] font-semibold tracking-tight text-slate-500 group-hover:text-slate-400">
          {index} · q{toSubscript(index)}
        </span>

        {isSelected && (
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
              currentPlayer === 'X'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-400/40'
                : 'bg-fuchsia-500/20 text-fuchsia-300 border border-fuchsia-400/40'
            }`}
          >
            1st
          </span>
        )}

        {!isSelected && isCollapsed && (
          <span className="rounded-full border border-slate-700 bg-slate-800/90 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-slate-400">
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
                ? 'text-cyan-400 drop-shadow-[0_0_16px_rgba(34,211,238,0.45)]'
                : 'text-fuchsia-400 drop-shadow-[0_0_16px_rgba(232,121,249,0.45)]'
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
                  className={`animate-spooky-pop inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-xs sm:text-sm font-semibold shadow-sm ${
                    isX
                      ? 'border-cyan-400/45 bg-cyan-500/15 text-cyan-200'
                      : 'border-fuchsia-400/45 bg-fuchsia-500/15 text-fuchsia-200'
                  }`}
                >
                  <span>
                    {mark.player}
                    {toSubscript(mark.move_id)}
                  </span>
                  <span className="text-[10px] opacity-65">↔{mark.paired_cell}</span>
                </span>
              );
            })}
          </div>
        ) : (
          <span className="text-xs font-medium text-slate-600 opacity-0 transition-opacity group-hover:opacity-100">
            {isSelected ? 'Selected' : 'Select'}
          </span>
        )}
      </div>

      {/* Bottom subtle entanglement count */}
      <div className="flex h-3.5 w-full items-center justify-end">
        {!isCollapsed && quantumMarks.length > 0 && (
          <span className="font-mono text-[10px] text-slate-500">
            |ψ⟩ ×{quantumMarks.length}
          </span>
        )}
      </div>
    </button>
  );
}
