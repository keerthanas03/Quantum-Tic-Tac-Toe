import { toSubscript } from './BoardCell';

const SVG_WIDTH = 380;
const SVG_HEIGHT = 330;
const CENTER_X = SVG_WIDTH / 2;
const CENTER_Y = SVG_HEIGHT / 2;
const RADIUS = 122;

function getNodePosition(index) {
  // Start at top (-90 deg) and arrange cells 0-8 clockwise so no 3 nodes are collinear.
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

  // Offset parallel edges on the same pair (e.g. a 2-cycle) in opposite arcs.
  let curveOffset = 0;
  if (parallelTotal > 1) {
    const centered = parallelIndex - (parallelTotal - 1) / 2;
    curveOffset = centered * 38;
  } else {
    // Gentle deterministic curve so labels stay crisp near the chord midpoint.
    curveOffset = 10;
  }

  const midX = (sourcePos.x + targetPos.x) / 2 + nx * curveOffset;
  const midY = (sourcePos.y + targetPos.y) / 2 + ny * curveOffset;

  // Quadratic Bezier midpoint at t=0.5 is 0.25*P0 + 0.5*C + 0.25*P1.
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

  // Group edges by unordered endpoint pair to handle parallel edges cleanly.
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
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-4 rounded-full bg-blue-400" />
            Player X
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-4 rounded-full bg-purple-400" />
            Player O
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-4 rounded-full bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.85)]" />
            Cycle Collapse
          </span>
        </div>
        <span className="font-mono text-[11px] text-slate-500">
          {displayedEdges.length} {displayedEdges.length === 1 ? 'edge' : 'edges'}
        </span>
      </div>

      {/* SVG Network */}
      <div className="relative flex items-center justify-center rounded-2xl border border-slate-800 bg-slate-950/90 p-2">
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className="w-full max-w-[380px] h-auto select-none"
          role="img"
          aria-label="Quantum entanglement graph of board cells 0 to 8"
        >
          <defs>
            <filter id="cycle-glow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="3.5" result="blur" />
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
            stroke="#1e293b"
            strokeWidth="1"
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
                ? '#fbbf24'
                : isX
                ? '#3b82f6'
                : '#a855f7';
              const badgeFill = isCycleEdge
                ? '#451a03'
                : isX
                ? '#172554'
                : '#3b0764';
              const badgeText = isCycleEdge
                ? '#fde68a'
                : isX
                ? '#93c5fd'
                : '#e9d5ff';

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
                      strokeWidth="1.25"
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
              ? '#451a03'
              : mark === 'X'
              ? '#083344'
              : mark === 'O'
              ? '#4a044e'
              : '#0f172a';
            const stroke = isHighlightedNode
              ? '#fbbf24'
              : mark === 'X'
              ? '#22d3ee'
              : mark === 'O'
              ? '#e879f9'
              : hasActiveEdge
              ? '#64748b'
              : '#334155';

            return (
              <g key={idx} transform={`translate(${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})`}>
                <circle
                  r="19"
                  fill={fill}
                  stroke={stroke}
                  strokeWidth={isHighlightedNode || mark ? 2.5 : 1.5}
                  filter={isHighlightedNode ? 'url(#cycle-glow)' : undefined}
                />
                <text
                  y={mark ? -4 : 0}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fill="#f8fafc"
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
                    fill={mark === 'X' ? '#67e8f9' : '#f0abfc'}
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
            <span className="rounded-xl border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-400">
              No active entanglements yet — place a move to add an edge
            </span>
          </div>
        )}
      </div>

      {/* Active moves / collapse status note */}
      <p className="text-xs text-slate-400">
        {showCollapseSnapshot
          ? `Highlighting collapsed loop on cells [${collapseNodes.join(', ')}] before edges clear.`
          : 'Nodes 0–8 represent board cells; each edge links the two superposed cells of a move.'}
      </p>
    </div>
  );
}
