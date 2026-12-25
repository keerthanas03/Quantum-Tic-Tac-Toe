import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchBlochSphere, postBlochGateDemo } from '../api';
import { toSubscript } from './BoardCell';

const SVG_SIZE = 340;
const CENTER = SVG_SIZE / 2;
const SPHERE_RADIUS = 118;
const DEFAULT_YAW = -0.58;
const DEFAULT_PITCH = 0.34;

function rotateRodrigues(vec, axis, theta) {
  const cosT = Math.cos(theta);
  const sinT = Math.sin(theta);
  const dot = axis.x * vec.x + axis.y * vec.y + axis.z * vec.z;
  const cross = {
    x: axis.y * vec.z - axis.z * vec.y,
    y: axis.z * vec.x - axis.x * vec.z,
    z: axis.x * vec.y - axis.y * vec.x,
  };
  return {
    x: vec.x * cosT + cross.x * sinT + axis.x * dot * (1 - cosT),
    y: vec.y * cosT + cross.y * sinT + axis.y * dot * (1 - cosT),
    z: vec.z * cosT + cross.z * sinT + axis.z * dot * (1 - cosT),
  };
}

function projectPoint(pt, yaw, pitch) {
  const cosY = Math.cos(yaw);
  const sinY = Math.sin(yaw);
  const cosP = Math.cos(pitch);
  const sinP = Math.sin(pitch);

  const x1 = pt.x * cosY - pt.y * sinY;
  const y1 = pt.x * sinY + pt.y * cosY;
  const z1 = pt.z;

  return {
    x: CENTER + SPHERE_RADIUS * y1,
    y: CENTER - SPHERE_RADIUS * (z1 * cosP - x1 * sinP),
    depth: x1 * cosP + z1 * sinP,
  };
}

function buildCurvePath(points3D, yaw, pitch) {
  if (points3D.length === 0) return '';
  return points3D
    .map((pt, idx) => {
      const p = projectPoint(pt, yaw, pitch);
      return `${idx === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
    })
    .join(' ');
}

function formatCoord(val) {
  if (val === null || val === undefined) return '0.000';
  const num = Number(val);
  return (Math.abs(num) < 1e-6 ? 0 : num).toFixed(3);
}

export default function BlochSphere3D({
  gameId,
  moveCount,
  selectedQubit,
  qubitMetadata = [],
  onSelectQubit,
}) {
  const [blochData, setBlochData] = useState(null);
  const [demoState, setDemoState] = useState(null);
  const [demoBase, setDemoBase] = useState('session');
  const [gateSequence, setGateSequence] = useState([]);
  const [animatedVector, setAnimatedVector] = useState(null);
  const [trajectoryPoints, setTrajectoryPoints] = useState([]);
  const [isAnimating, setIsAnimating] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [yaw, setYaw] = useState(DEFAULT_YAW);
  const [pitch, setPitch] = useState(DEFAULT_PITCH);
  const dragRef = useRef({ active: false, lastX: 0, lastY: 0 });
  const animFrameRef = useRef(null);

  const cancelAnimation = useCallback(() => {
    if (animFrameRef.current !== null) {
      cancelAnimationFrame(animFrameRef.current);
      animFrameRef.current = null;
    }
    setIsAnimating(false);
  }, []);

  const loadBloch = useCallback(async () => {
    if (!gameId) return;
    setErrorMsg('');
    try {
      const data = await fetchBlochSphere(gameId, selectedQubit);
      setBlochData(data);
      setDemoState(null);
      setGateSequence([]);
      setTrajectoryPoints([]);
      setAnimatedVector(data.coordinates);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load Bloch sphere coordinates.');
    }
  }, [gameId, selectedQubit]);

  useEffect(() => {
    cancelAnimation();
    loadBloch();
    return cancelAnimation;
  }, [loadBloch, moveCount, cancelAnimation]);

  const handleApplyGate = async (gate) => {
    if (!gameId) return;
    setErrorMsg('');
    cancelAnimation();

    const nextSeq = [...gateSequence, gate];
    try {
      const demo = await postBlochGateDemo(gameId, {
        qubit: selectedQubit,
        gates: nextSeq,
        baseState: demoBase,
      });

      setGateSequence(nextSeq);
      setDemoState(demo);

      const startVec = demo.initial_state.coordinates;
      const endVec = demo.final_state.coordinates;
      const axis = demo.rotation_axis;
      const totalAngle = demo.angle_radians;

      // Precompute exact SU(2)/SO(3) trajectory arc points along the rotation axis.
      const arc = Array.from({ length: 33 }, (_, i) =>
        rotateRodrigues(startVec, axis, (i / 32) * totalAngle)
      );
      setTrajectoryPoints(arc);

      const durationMs = 650;
      const startTime = performance.now();
      setIsAnimating(true);

      const step = (now) => {
        const t = Math.min(1, (now - startTime) / durationMs);
        // Smooth ease-in-out
        const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        const vec = rotateRodrigues(startVec, axis, eased * totalAngle);
        setAnimatedVector(vec);

        if (t < 1) {
          animFrameRef.current = requestAnimationFrame(step);
        } else {
          setAnimatedVector(endVec);
          setIsAnimating(false);
          animFrameRef.current = null;
        }
      };

      animFrameRef.current = requestAnimationFrame(step);
    } catch (err) {
      setErrorMsg(err.message || `Failed to simulate ${gate} gate.`);
    }
  };

  const handleResetDemo = async (targetBase = demoBase) => {
    cancelAnimation();
    setDemoBase(targetBase);
    setGateSequence([]);
    setTrajectoryPoints([]);
    setDemoState(null);
    if (targetBase === 'zero') {
      setAnimatedVector({ x: 0, y: 0, z: 1 });
    } else if (blochData) {
      setAnimatedVector(blochData.coordinates);
    }
  };

  // Drag-to-orbit handlers
  const handlePointerDown = (e) => {
    dragRef.current = { active: true, lastX: e.clientX, lastY: e.clientY };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };

  const handlePointerMove = (e) => {
    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.lastX;
    const dy = e.clientY - dragRef.current.lastY;
    dragRef.current.lastX = e.clientX;
    dragRef.current.lastY = e.clientY;
    setYaw((prev) => prev + dx * 0.01);
    setPitch((prev) => Math.max(-1.25, Math.min(1.25, prev + dy * 0.01)));
  };

  const handlePointerUp = () => {
    dragRef.current.active = false;
  };

  // Sphere geometry curves
  const equatorPoints = useMemo(
    () =>
      Array.from({ length: 65 }, (_, i) => {
        const a = (i / 64) * 2 * Math.PI;
        return { x: Math.cos(a), y: Math.sin(a), z: 0 };
      }),
    []
  );

  const meridianXZPoints = useMemo(
    () =>
      Array.from({ length: 65 }, (_, i) => {
        const a = (i / 64) * 2 * Math.PI;
        return { x: Math.cos(a), y: 0, z: Math.sin(a) };
      }),
    []
  );

  const meridianYZPoints = useMemo(
    () =>
      Array.from({ length: 65 }, (_, i) => {
        const a = (i / 64) * 2 * Math.PI;
        return { x: 0, y: Math.cos(a), z: Math.sin(a) };
      }),
    []
  );

  const activePayload = demoState ? demoState.final_state : blochData;
  const displayVec =
    animatedVector ||
    activePayload?.coordinates ||
    (demoBase === 'zero' ? { x: 0, y: 0, z: 1 } : { x: 0, y: 0, z: 0 });

  const originProj = projectPoint({ x: 0, y: 0, z: 0 }, yaw, pitch);
  const tipProj = projectPoint(displayVec, yaw, pitch);

  const axisEndpoints = [
    { label: '+X |+⟩', pt: { x: 1.18, y: 0, z: 0 }, color: '#38bdf8' },
    { label: '−X |−⟩', pt: { x: -1.18, y: 0, z: 0 }, color: '#64748b' },
    { label: '+Y |+i⟩', pt: { x: 0, y: 1.2, z: 0 }, color: '#c084fc' },
    { label: '−Y |−i⟩', pt: { x: 0, y: -1.2, z: 0 }, color: '#64748b' },
    { label: '|0⟩ (+Z)', pt: { x: 0, y: 0, z: 1.18 }, color: '#34d399' },
    { label: '|1⟩ (−Z)', pt: { x: 0, y: 0, z: -1.18 }, color: '#f472b6' },
  ];

  const poles = [
    { label: '|0⟩', pt: { x: 0, y: 0, z: 1 }, color: '#34d399' },
    { label: '|1⟩', pt: { x: 0, y: 0, z: -1 }, color: '#f472b6' },
  ];

  const displayedPurity =
    demoState?.final_state?.purity ??
    (demoBase === 'zero' && gateSequence.length === 0 ? 1.0 : blochData?.purity ?? 1.0);
  const displayedLength =
    demoState?.final_state?.bloch_length ??
    (demoBase === 'zero' && gateSequence.length === 0 ? 1.0 : blochData?.bloch_length ?? 1.0);
  const displayedLabel =
    demoState?.final_state?.state_label ??
    (demoBase === 'zero' && gateSequence.length === 0 ? '|0⟩' : blochData?.state_label ?? '—');
  const displayedNormCoords =
    demoState?.final_state?.normalized_coordinates ??
    (demoBase === 'zero' && gateSequence.length === 0
      ? { x: 0, y: 0, z: 1 }
      : blochData?.normalized_coordinates ?? { x: 0, y: 0, z: 0 });

  const cellQubits = qubitMetadata.filter((q) => q.register_type === 'cell');
  const ancillaQubits = qubitMetadata.filter((q) => q.register_type === 'ancilla_move');
  const selectedLabel =
    selectedQubit < 9
      ? `q${toSubscript(selectedQubit)}`
      : `m${toSubscript(selectedQubit - 9)}`;

  return (
    <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900">
            Interactive 3D Bloch Sphere (Single-Qubit Reduced State)
          </h3>
          <p className="text-xs text-slate-600">
            Computed from Qiskit&apos;s reduced 1-qubit density matrix ρ for{' '}
            <span className="font-mono font-semibold text-sky-800">{selectedLabel}</span>. Drag
            the sphere to orbit.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setYaw(DEFAULT_YAW);
              setPitch(DEFAULT_PITCH);
            }}
            className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
          >
            Reset View
          </button>
        </div>
      </div>

      {/* Single-qubit selector */}
      <div className="glass-card flex flex-wrap items-center gap-2 rounded-2xl p-2.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-600 mr-1">
          Target Qubit:
        </span>
        {cellQubits.map((q) => (
          <button
            key={q.index}
            type="button"
            onClick={() => onSelectQubit(q.index)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold transition cursor-pointer ${
              selectedQubit === q.index
                ? 'border-sky-400 bg-sky-100 text-sky-900'
                : 'border-sky-200/80 bg-white/80 text-slate-700 hover:bg-white'
            }`}
          >
            {q.active_in_circuit && <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />}
            q{toSubscript(q.index)}
          </button>
        ))}
        <span className="mx-1 text-slate-400">|</span>
        {ancillaQubits.map((q) => (
          <button
            key={q.index}
            type="button"
            onClick={() => onSelectQubit(q.index)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold transition cursor-pointer ${
              selectedQubit === q.index
                ? 'border-indigo-400 bg-indigo-100 text-indigo-900'
                : 'border-sky-200/80 bg-white/80 text-slate-700 hover:bg-white'
            }`}
          >
            {q.active_in_circuit && <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />}
            m{toSubscript(q.index - 9)}
          </button>
        ))}
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-rose-300 bg-rose-100/80 px-3 py-2 text-xs text-rose-900">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 lg:items-center">
        {/* 3D Interactive SVG Sphere */}
        <div className="glass-card flex flex-col items-center justify-center rounded-2xl p-2 lg:col-span-6">
          <svg
            viewBox={`0 0 ${SVG_SIZE} ${SVG_SIZE}`}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerCancel={handlePointerUp}
            className="w-full max-w-[340px] h-auto touch-none cursor-grab active:cursor-grabbing select-none"
            role="img"
            aria-label={`3D Bloch sphere for qubit ${selectedLabel}`}
          >
            <defs>
              <radialGradient id="bloch-shell" cx="38%" cy="32%" r="65%">
                <stop offset="0%" stopColor="rgba(255, 255, 255, 0.85)" />
                <stop offset="65%" stopColor="rgba(186, 230, 253, 0.45)" />
                <stop offset="100%" stopColor="rgba(56, 189, 248, 0.25)" />
              </radialGradient>
              <marker
                id="bloch-arrow"
                viewBox="0 0 10 10"
                refX="7"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706" />
              </marker>
            </defs>

            {/* Outer sphere boundary */}
            <circle
              cx={CENTER}
              cy={CENTER}
              r={SPHERE_RADIUS}
              fill="url(#bloch-shell)"
              stroke="#7dd3fc"
              strokeWidth="1.5"
            />

            {/* Meridians & Equator */}
            <path
              d={buildCurvePath(meridianXZPoints, yaw, pitch)}
              fill="none"
              stroke="#bae6fd"
              strokeWidth="1"
            />
            <path
              d={buildCurvePath(meridianYZPoints, yaw, pitch)}
              fill="none"
              stroke="#bae6fd"
              strokeWidth="1"
            />
            <path
              d={buildCurvePath(equatorPoints, yaw, pitch)}
              fill="none"
              stroke="#0284c7"
              strokeOpacity="0.45"
              strokeWidth="1.5"
              strokeDasharray="4 3"
            />

            {/* X, Y, Z Axes */}
            {[
              { a: { x: -1, y: 0, z: 0 }, b: { x: 1, y: 0, z: 0 }, color: '#0284c7' },
              { a: { x: 0, y: -1, z: 0 }, b: { x: 0, y: 1, z: 0 }, color: '#4f46e5' },
              { a: { x: 0, y: 0, z: -1 }, b: { x: 0, y: 0, z: 1 }, color: '#0d9488' },
            ].map((axis, idx) => {
              const pA = projectPoint(axis.a, yaw, pitch);
              const pB = projectPoint(axis.b, yaw, pitch);
              return (
                <line
                  key={idx}
                  x1={pA.x}
                  y1={pA.y}
                  x2={pB.x}
                  y2={pB.y}
                  stroke={axis.color}
                  strokeOpacity="0.45"
                  strokeWidth="1.25"
                />
              );
            })}

            {/* Poles */}
            {poles.map((pole) => {
              const p = projectPoint(pole.pt, yaw, pitch);
              return (
                <circle
                  key={pole.label}
                  cx={p.x}
                  cy={p.y}
                  r="3.5"
                  fill={pole.color}
                  fillOpacity="0.85"
                />
              );
            })}

            {/* Gate Rotation Trajectory Arc */}
            {trajectoryPoints.length > 1 && (
              <path
                d={buildCurvePath(trajectoryPoints, yaw, pitch)}
                fill="none"
                stroke="#d97706"
                strokeWidth="2"
                strokeDasharray="4 3"
                strokeOpacity="0.85"
              />
            )}

            {/* State Vector (or Origin Core when Maximally Mixed) */}
            {Math.hypot(displayVec.x, displayVec.y, displayVec.z) > 1e-4 ? (
              <>
                <line
                  x1={originProj.x}
                  y1={originProj.y}
                  x2={tipProj.x}
                  y2={tipProj.y}
                  stroke="#d97706"
                  strokeWidth="3"
                  markerEnd="url(#bloch-arrow)"
                />
                <circle
                  cx={tipProj.x}
                  cy={tipProj.y}
                  r="5.5"
                  fill="#f59e0b"
                  stroke="#ffffff"
                  strokeWidth="1.5"
                />
              </>
            ) : (
              <>
                <circle
                  cx={originProj.x}
                  cy={originProj.y}
                  r="11"
                  fill="rgba(245, 158, 11, 0.2)"
                  stroke="#d97706"
                  strokeWidth="1.5"
                  className="animate-pulse"
                />
                <circle cx={originProj.x} cy={originProj.y} r="4.5" fill="#d97706" />
              </>
            )}

            {/* Axis Labels */}
            {axisEndpoints.map((item) => {
              const p = projectPoint(item.pt, yaw, pitch);
              return (
                <text
                  key={item.label}
                  x={p.x}
                  y={p.y}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fill="#0f2942"
                  fontSize="10.5"
                  fontWeight="700"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {item.label}
                </text>
              );
            })}
          </svg>
        </div>

        {/* Right: Coordinates, Purity, Label & Interactive Gate Demo */}
        <div className="space-y-4 lg:col-span-6">
          {/* Coordinates & Metrics */}
          <div className="grid grid-cols-2 gap-2.5">
            <div className="glass-card rounded-2xl p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                Selected Qubit &amp; Label
              </div>
              <div className="mt-1 font-mono text-sm font-bold text-slate-900">
                {selectedLabel}{' '}
                <span className="text-sky-700 font-semibold">· {displayedLabel}</span>
              </div>
            </div>

            <div className="glass-card rounded-2xl p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                Purity Tr(ρ²) · Length r
              </div>
              <div className="mt-1 font-mono text-sm font-bold text-slate-900">
                {displayedPurity.toFixed(4)}{' '}
                <span className="text-xs font-normal text-amber-700">
                  (r = {displayedLength.toFixed(3)})
                </span>
              </div>
            </div>
          </div>

          {/* Expectation Values / Bloch Vector Coordinates */}
          <div className="glass-card rounded-2xl p-3 space-y-2">
            <div className="flex items-center justify-between text-[11px] text-slate-600">
              <span className="font-semibold uppercase tracking-wider">
                Bloch Vector (⟨X⟩, ⟨Y⟩, ⟨Z⟩)
              </span>
              {isAnimating && (
                <span className="font-mono font-semibold text-amber-700 animate-pulse">Rotating…</span>
              )}
            </div>

            <div className="grid grid-cols-3 gap-2 font-mono text-xs">
              <div className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-2 text-center">
                <div className="text-[10px] font-semibold text-sky-700">⟨X⟩</div>
                <div className="mt-0.5 font-bold text-slate-900">{formatCoord(displayVec.x)}</div>
              </div>
              <div className="rounded-xl border border-indigo-200 bg-white/80 px-2.5 py-2 text-center">
                <div className="text-[10px] font-semibold text-indigo-700">⟨Y⟩</div>
                <div className="mt-0.5 font-bold text-slate-900">{formatCoord(displayVec.y)}</div>
              </div>
              <div className="rounded-xl border border-teal-200 bg-white/80 px-2.5 py-2 text-center">
                <div className="text-[10px] font-semibold text-teal-700">⟨Z⟩</div>
                <div className="mt-0.5 font-bold text-slate-900">{formatCoord(displayVec.z)}</div>
              </div>
            </div>

            <div className="font-mono text-[11px] text-slate-600">
              Normalized direction n̂ = ({formatCoord(displayedNormCoords.x)},{' '}
              {formatCoord(displayedNormCoords.y)}, {formatCoord(displayedNormCoords.z)})
            </div>
          </div>

          {/* Mixed/Entangled explanation notice */}
          {displayedPurity < 1 - 1e-6 && (
            <div className="rounded-xl border border-amber-300 bg-amber-50/90 px-3 py-2.5 text-xs leading-relaxed text-amber-950">
              <strong>Entangled / Mixed Local State:</strong> A single Bloch sphere shows only this
              qubit&apos;s reduced state. Because {selectedLabel} is entangled with other qubits,
              its Bloch vector sits inside the sphere (<code className="font-mono">r &lt; 1</code>
              ). Single-qubit unitary gates leave the maximally mixed center invariant.
            </div>
          )}

          {/* Interactive Gate Demonstration */}
          <div className="glass-card rounded-2xl p-3 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                Interactive Gate Demonstration
              </span>
              <div className="glass-nav inline-flex rounded-lg p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => handleResetDemo('session')}
                  className={`rounded-md px-2 py-0.5 font-semibold transition cursor-pointer ${
                    demoBase === 'session'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-sky-100 hover:bg-blue-400/25 hover:text-white'
                  }`}
                >
                  From Live Qubit
                </button>
                <button
                  type="button"
                  onClick={() => handleResetDemo('zero')}
                  className={`rounded-md px-2 py-0.5 font-semibold transition cursor-pointer ${
                    demoBase === 'zero'
                      ? 'bg-white text-sky-800 shadow-xs'
                      : 'text-sky-100 hover:bg-blue-400/25 hover:text-white'
                  }`}
                >
                  From |0⟩
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {['H', 'X', 'Y', 'Z'].map((gate) => (
                <button
                  key={gate}
                  type="button"
                  onClick={() => handleApplyGate(gate)}
                  className="rounded-xl border border-sky-300 bg-sky-100/85 px-3.5 py-1.5 font-mono text-xs font-bold text-sky-900 transition hover:bg-sky-200/80 active:scale-95 cursor-pointer"
                >
                  {gate}
                </button>
              ))}
              {gateSequence.length > 0 && (
                <button
                  type="button"
                  onClick={() => handleResetDemo(demoBase)}
                  className="ml-auto rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  Reset Demo
                </button>
              )}
            </div>

            {demoState ? (
              <div className="space-y-1.5 rounded-xl border border-sky-200 bg-white/75 p-2.5 text-xs">
                <div className="font-semibold text-amber-800">
                  Gate Applied: {demoState.gate_name} (Sequence: {demoState.gate_sequence.join(' → ')})
                </div>
                <p className="text-[11px] text-slate-600">{demoState.gate_description}</p>
                <div className="grid grid-cols-1 gap-1 pt-1 font-mono text-[11px] sm:grid-cols-2">
                  <div className="text-slate-700">
                    Initial: ({formatCoord(demoState.initial_state.coordinates.x)},{' '}
                    {formatCoord(demoState.initial_state.coordinates.y)},{' '}
                    {formatCoord(demoState.initial_state.coordinates.z)}){' '}
                    <span className="text-slate-500">
                      [{demoState.initial_state.state_label}]
                    </span>
                  </div>
                  <div className="text-teal-700 font-semibold">
                    Final: ({formatCoord(demoState.final_state.coordinates.x)},{' '}
                    {formatCoord(demoState.final_state.coordinates.y)},{' '}
                    {formatCoord(demoState.final_state.coordinates.z)}){' '}
                    <span className="text-sky-700">
                      [{demoState.final_state.state_label}]
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-[11px] text-slate-600">
                Select <strong>H</strong>, <strong>X</strong>, <strong>Y</strong>, or{' '}
                <strong>Z</strong> to run a non-mutating Qiskit simulation and animate the exact
                Bloch rotation.
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
