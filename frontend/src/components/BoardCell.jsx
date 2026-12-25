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
  onNavigateCell,
  buttonRef,
}) {
  const isCollapsed = classicalMark !== null;
  const isInteractive = !disabled && !isCollapsed;

  const row = Math.floor(index / 3) + 1;
  const col = (index % 3) + 1;

  const accessibleDescription = (() => {
    const base = `Row ${row}, Column ${col}, Cell ${index}`;
    if (isCollapsed) {
      return `${base}: Locked classical mark ${classicalMark}${isWinningCell ? ', winning square' : ''}`;
    }
    const marksText =
      quantumMarks.length > 0
        ? `, quantum marks ${quantumMarks
            .map((m) => `${m.player}${m.move_id} paired with cell ${m.paired_cell}`)
            .join(', ')}`
        : ', empty';
    const selectText = isSelected ? ', currently selected as first move cell' : '';
    return `${base}${marksText}${selectText}`;
  })();

  const handleKeyDown = (e) => {
    if (!onNavigateCell) return;
    let nextIndex = null;
    if (e.key === 'ArrowRight') nextIndex = (index + 1) % 9;
    else if (e.key === 'ArrowLeft') nextIndex = (index + 8) % 9;
    else if (e.key === 'ArrowDown') nextIndex = (index + 3) % 9;
    else if (e.key === 'ArrowUp') nextIndex = (index + 6) % 9;
    else if (e.key === 'Home') nextIndex = 0;
    else if (e.key === 'End') nextIndex = 8;

    if (nextIndex !== null) {
      e.preventDefault();
      onNavigateCell(nextIndex);
    }
  };

  const borderAndBg = (() => {
    if (isWinningCell) {
      return classicalMark === 'X'
        ? 'border-sky-600 bg-sky-100/95 shadow-[0_8px_28px_rgba(14,165,233,0.32)]'
        : 'border-indigo-600 border-dashed bg-indigo-100/95 shadow-[0_8px_28px_rgba(99,102,241,0.32)]';
    }
    if (isCollapsedFlash) {
      return 'border-amber-500 bg-amber-100/90 shadow-[0_6px_22px_rgba(245,158,11,0.28)]';
    }
    if (isSelected) {
      return currentPlayer === 'X'
        ? 'border-sky-600 bg-sky-100/90 ring-2 ring-sky-400 shadow-[0_8px_24px_rgba(14,165,233,0.28)]'
        : 'border-indigo-600 border-dashed bg-indigo-100/90 ring-2 ring-indigo-400 shadow-[0_8px_24px_rgba(99,102,241,0.28)]';
    }
    if (isEntangledHighlight) {
      return 'border-cyan-600 bg-cyan-50/95 shadow-[0_6px_18px_rgba(6,182,212,0.24)]';
    }
    if (isCollapsed) {
      return 'border-sky-300 bg-white/90 shadow-sm';
    }
    return 'border-sky-200/90 bg-white/75 hover:border-blue-500 hover:bg-white/95 shadow-[0_4px_16px_-4px_rgba(9,32,63,0.16)]';
  })();

  return (
    <button
      ref={buttonRef}
      type="button"
      role="gridcell"
      aria-disabled={!isInteractive && !isSelected}
      aria-pressed={isSelected}
      aria-label={accessibleDescription}
      onClick={() => {
        if (isInteractive || isSelected) {
          onSelect(index);
        }
      }}
      onKeyDown={handleKeyDown}
      onMouseEnter={() => onHoverCell(index)}
      onMouseLeave={() => onHoverCell(null)}
      onFocus={() => onHoverCell(index)}
      onBlur={() => onHoverCell(null)}
      className={`group relative flex aspect-square w-full flex-col justify-between rounded-2xl border-2 p-2.5 sm:p-3.5 text-left backdrop-blur-md transition-all duration-200 ${borderAndBg} ${
        isCollapsedFlash ? 'animate-collapse-flash' : ''
      } ${
        isInteractive || isSelected ? 'cursor-pointer active:scale-[0.98]' : 'cursor-not-allowed opacity-95'
      }`}
    >
      {/* Top bar: cell/qubit index and status tag */}
      <div className="flex w-full items-center justify-between gap-1">
        <span className="font-mono text-[11px] font-semibold tracking-tight text-slate-600 group-hover:text-blue-800">
          {index} · q{toSubscript(index)}
        </span>

        {isSelected && (
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
              currentPlayer === 'X'
                ? 'bg-sky-600 text-white'
                : 'bg-indigo-600 text-white border border-dashed border-white/80'
            }`}
          >
            1st
          </span>
        )}

        {!isSelected && isCollapsed && (
          <span className="rounded-full border border-sky-300 bg-sky-100 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase tracking-wider text-sky-900">
            Locked
          </span>
        )}
      </div>

      {/* Center: Classical bold mark OR Spooky pill badges */}
      <div className="flex flex-1 items-center justify-center overflow-hidden py-1">
        {isCollapsed ? (
          <span
            aria-hidden="true"
            className={`animate-classical-lock select-none text-5xl sm:text-6xl font-bold leading-none tracking-tight ${
              classicalMark === 'X'
                ? 'text-sky-700 drop-shadow-[0_2px_10px_rgba(2,132,199,0.28)]'
                : 'text-indigo-700 drop-shadow-[0_2px_10px_rgba(79,70,229,0.28)]'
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
                      ? 'border-sky-500/70 bg-sky-100 text-sky-950'
                      : 'border-dashed border-indigo-500/80 bg-indigo-100 text-indigo-950'
                  }`}
                >
                  <span>
                    {mark.player}
                    {toSubscript(mark.move_id)}
                  </span>
                  <span className="text-[10px] font-bold opacity-80">↔{mark.paired_cell}</span>
                </span>
              );
            })}
          </div>
        ) : (
          <span className="text-xs font-semibold text-blue-700/75 opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
            {isSelected ? 'Selected' : 'Select'}
          </span>
        )}
      </div>

      {/* Bottom subtle entanglement count */}
      <div className="flex h-3.5 w-full items-center justify-end">
        {!isCollapsed && quantumMarks.length > 0 && (
          <span className="font-mono text-[10px] font-semibold text-slate-600">
            |ψ⟩ ×{quantumMarks.length}
          </span>
        )}
      </div>
    </button>
  );
}
