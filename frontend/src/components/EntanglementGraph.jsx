import { toSubscript } from './BoardCell';

const SVG_WIDTH = 380;
const SVG_HEIGHT = 330;
const CENTER_X = SVG_WIDTH / 2;
const CENTER_Y = SVG_HEIGHT / 2;
const RADIUS = 122;

function getNodePosition(index) {
  const angle = -Math.PI / 2 + (index * 2 * Math.PI) / 9;
  return {
    x: CENTER_X + RADIUS * Math.cos(angle),
    y: CENTER_Y + RADIUS * Math.sin(angle),
  };
}

function buildEdgeGeometry(sourcePos, targetPos, parallelIndex, parallelTotal) {
  const dx = targetPos.x - sourcePos.x;
  const dy = targetPos.y - sourcePos.y;
  const dist = Math.hypot(dx, dy) || 1;
  const nx = -dy / dist;
  const ny = dx / dist;

  let curveOffset = 0;
  if (parallelTotal > 1) {
    const centered = parallelIndex - (parallelTotal - 1) / 2;
    curveOffset = centered * 38;
  } else {
    curveOffset = 10;
  }

  const midX = (sourcePos.x + targetPos.x) / 2 + nx * curveOffset;
  const midY = (sourcePos.y + targetPos.y) / 2 + ny * curveOffset;

  const labelX = 0.25 * sourcePos.x + 0.5 * midX + 0.25 * targetPos.x;
  const labelY = 0.25 * sourcePos.y + 0.5 * midY + 0.25 * targetPos.y;

  const path = `M ${sourcePos.x.toFixed(1)} ${sourcePos.y.toFixed(1)} Q ${midX.toFixed(
    1
  )} ${midY.toFixed(1)} ${targetPos.x.toFixed(1)} ${targetPos.y.toFixed(1)}`;

  return { path, labelX, labelY };
}

export default function EntanglementGraph({
  nodes = [],
  edges = [],
  collapsingEdges = [],
  collapseNodes = [],
}) {
  const showCollapseSnapshot = collapsingEdges.length > 0;
  const displayedEdges = showCollapseSnapshot ? collapsingEdges : edges;
  const cycleNodeSet = new Set(collapseNodes);

  const pairGroups = new Map();
  for (const edge of displayedEdges) {
    const a = Math.min(edge.source, edge.target);
    const b = Math.max(edge.source, edge.target);
    const key = `${a}-${b}`;
    if (!pairGroups.has(key)) pairGroups.set(key, []);
    pairGroups.get(key).push(edge);
  }

  const positions = Array.from({ length: 9 }, (_, i) => getNodePosition(i));

  return (
    <div className="flex flex-col gap-3">
      {/* Legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <span className="h-2.5 w-4 rounded-full bg-sky-500" />
            Player X
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium">
            <span className="h-2.5 w-4 rounded-full bg-indigo-500" />
            Player O
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium">
            <span className="h-2.5 w-4 rounded-full bg-amber-500 shadow-[0_0_8px_rgba(245,158,11,0.55)]" />
            Cycle Collapse
          </span>
        </div>
        <span className="font-mono text-[11px] font-medium text-slate-500">
          {displayedEdges.length} {displayedEdges.length === 1 ? 'edge' : 'edges'}
        </span>
      </div>

      {/* SVG Network */}
      <div className="glass-card relative flex items-center justify-center rounded-2xl p-2">
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className="w-full max-w-[380px] h-auto select-none"
          role="img"
          aria-label="Quantum entanglement graph of board cells 0 to 8"
        >
          <defs>
            <filter id="cycle-glow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="3.2" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Subtle orbital ring */}
          <circle
            cx={CENTER_X}
            cy={CENTER_Y}
            r={RADIUS}
            fill="none"
            stroke="#bae6fd"
            strokeWidth="1.25"
            strokeDasharray="4 5"
          />

          {/* Edges */}
          {Array.from(pairGroups.entries()).flatMap(([pairKey, groupEdges]) =>
            groupEdges.map((edge, idx) => {
              const sourcePos = positions[edge.source];
              const targetPos = positions[edge.target];
              const { path, labelX, labelY } = buildEdgeGeometry(
                sourcePos,
                targetPos,
                idx,
                groupEdges.length
              );

              const isCycleEdge =
                showCollapseSnapshot &&
                (edge.isCycleEdge ||
                  (cycleNodeSet.has(edge.source) && cycleNodeSet.has(edge.target)));

              const isX = edge.player === 'X';
              const strokeColor = isCycleEdge
                ? '#d97706'
                : isX
                ? '#0284c7'
                : '#4f46e5';
              const badgeFill = isCycleEdge
                ? '#fef3c7'
                : isX
                ? '#e0f2fe'
                : '#e0e7ff';
              const badgeText = isCycleEdge
                ? '#92400e'
                : isX
                ? '#075985'
                : '#3730a3';

              return (
                <g key={`${pairKey}-${edge.move_id}`}>
                  <path
                    d={path}
                    fill="none"
                    stroke={strokeColor}
                    strokeWidth={isCycleEdge ? 3.5 : 2.4}
                    strokeOpacity={isCycleEdge ? 1 : 0.85}
                    filter={isCycleEdge ? 'url(#cycle-glow)' : undefined}
                    className={isCycleEdge ? 'animate-pulse' : ''}
                  />
                  <g transform={`translate(${labelX.toFixed(1)}, ${labelY.toFixed(1)})`}>
                    <rect
                      x="-14"
                      y="-10"
                      width="28"
                      height="20"
                      rx="6"
                      fill={badgeFill}
                      stroke={strokeColor}
                      strokeWidth="1.35"
                    />
                    <text
                      textAnchor="middle"
                      dominantBaseline="central"
                      fill={badgeText}
                      fontSize="10.5"
                      fontWeight="700"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {edge.player}
                      {toSubscript(edge.move_id)}
                    </text>
                  </g>
                </g>
              );
            })
          )}

          {/* Nodes 0-8 */}
          {positions.map((pos, idx) => {
            const nodeData = nodes.find((n) => n.id === idx);
            const mark = nodeData?.classical_mark ?? null;
            const isHighlightedNode = showCollapseSnapshot && cycleNodeSet.has(idx);
            const hasActiveEdge = displayedEdges.some(
              (e) => e.source === idx || e.target === idx
            );

            const fill = isHighlightedNode
              ? '#fef3c7'
              : mark === 'X'
              ? '#e0f2fe'
              : mark === 'O'
              ? '#e0e7ff'
              : '#ffffff';
            const stroke = isHighlightedNode
              ? '#d97706'
              : mark === 'X'
              ? '#0284c7'
              : mark === 'O'
              ? '#4f46e5'
              : hasActiveEdge
              ? '#38bdf8'
              : '#94a3b8';

            return (
              <g key={idx} transform={`translate(${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})`}>
                <circle
                  r="19"
                  fill={fill}
                  stroke={stroke}
                  strokeWidth={isHighlightedNode || mark ? 2.5 : 1.6}
                  filter={isHighlightedNode ? 'url(#cycle-glow)' : undefined}
                />
                <text
                  y={mark ? -4 : 0}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fill="#0f2942"
                  fontSize={mark ? '9.5' : '12'}
                  fontWeight="700"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {idx}
                </text>
                {mark && (
                  <text
                    y="7"
                    textAnchor="middle"
                    dominantBaseline="central"
                    fill={mark === 'X' ? '#0369a1' : '#4338ca'}
                    fontSize="10"
                    fontWeight="700"
                    fontFamily="Space Grotesk, sans-serif"
                  >
                    {mark}
                  </text>
                )}
              </g>
            );
          })}
        </svg>

        {displayedEdges.length === 0 && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <span className="glass-subtle rounded-xl px-3.5 py-1.5 text-xs font-medium text-slate-600 shadow-sm">
              No active entanglements yet — place a move to add an edge
            </span>
          </div>
        )}
      </div>

      {/* Active moves / collapse status note */}
      <p className="text-xs text-slate-600">
        {showCollapseSnapshot
          ? `Highlighting collapsed loop on cells [${collapseNodes.join(', ')}] before edges clear.`
          : 'Nodes 0–8 represent board cells; each edge links the two superposed cells of a move.'}
      </p>
    </div>
  );
}
