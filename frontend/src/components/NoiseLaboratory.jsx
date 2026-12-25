import { useCallback, useEffect, useState } from 'react';
import { fetchQuantumState, runNoiseExperiment } from '../api';
import { toSubscript } from './BoardCell';

const CHANNEL_OPTIONS = [
  {
    id: 'bit_flip',
    label: 'Bit-Flip',
    param: 'p',
    summary: 'Flips |0⟩ ↔ |1⟩ with probability p (Pauli-X error).',
  },
  {
    id: 'phase_flip',
    label: 'Phase-Flip',
    param: 'p',
    summary: 'Flips phase |+⟩ ↔ |−⟩ with probability p (Pauli-Z error).',
  },
  {
    id: 'depolarizing',
    label: 'Depolarizing',
    param: 'p',
    summary: 'Mixes toward maximally mixed I/2 with probability p.',
  },
  {
    id: 'amplitude_damping',
    label: 'Amplitude Damping',
    param: 'γ',
    summary: 'T₁ energy relaxation decaying |1⟩ → |0⟩ with rate γ.',
  },
  {
    id: 'phase_damping',
    label: 'Phase Damping',
    param: 'λ',
    summary: 'T₂ pure dephasing shrinking X/Y coherences without energy loss.',
  },
];

const SOURCE_OPTIONS = [
  { id: 'session', label: 'Active Session Circuit' },
  { id: 'superposition', label: '|+⟩ Superposition Probe' },
  { id: 'bell', label: 'Bell Pair Probe' },
];

function projectBloch(pt) {
  const yaw = -0.58;
  const pitch = 0.34;
  const center = 100;
  const radius = 70;
  const x1 = pt.x * Math.cos(yaw) - pt.y * Math.sin(yaw);
  const y1 = pt.x * Math.sin(yaw) + pt.y * Math.cos(yaw);
  const z1 = pt.z;
  return {
    x: center + radius * y1,
    y: center - radius * (z1 * Math.cos(pitch) - x1 * Math.sin(pitch)),
  };
}

function MiniBlochComparison({ idealBloch, noisyBloch, qubitLabel }) {
  const origin = projectBloch({ x: 0, y: 0, z: 0 });
  const idealTip = projectBloch(idealBloch.coordinates);
  const noisyTip = projectBloch(noisyBloch.coordinates);

  const eqPts = Array.from({ length: 49 }, (_, i) => {
    const a = (i / 48) * 2 * Math.PI;
    const p = projectBloch({ x: Math.cos(a), y: Math.sin(a), z: 0 });
    return `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
  }).join(' ');

  const axes = [
    { a: { x: -1, y: 0, z: 0 }, b: { x: 1, y: 0, z: 0 }, color: '#38bdf8' },
    { a: { x: 0, y: -1, z: 0 }, b: { x: 0, y: 1, z: 0 }, color: '#c084fc' },
    { a: { x: 0, y: 0, z: -1 }, b: { x: 0, y: 0, z: 1 }, color: '#34d399' },
  ];

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-12 sm:items-center">
      <div className="glass-card flex justify-center rounded-2xl p-2 sm:col-span-5">
        <svg viewBox="0 0 200 200" className="w-44 h-44 select-none">
          <circle
            cx="100"
            cy="100"
            r="70"
            fill="rgba(224, 242, 254, 0.55)"
            stroke="#7dd3fc"
            strokeWidth="1.25"
          />
          <path
            d={eqPts}
            fill="none"
            stroke="#0ea5e9"
            strokeOpacity="0.4"
            strokeWidth="1"
            strokeDasharray="3 3"
          />
          {axes.map((ax, idx) => {
            const pA = projectBloch(ax.a);
            const pB = projectBloch(ax.b);
            return (
              <line
                key={idx}
                x1={pA.x}
                y1={pA.y}
                x2={pB.x}
                y2={pB.y}
                stroke={ax.color}
                strokeOpacity="0.35"
                strokeWidth="1"
              />
            );
          })}

          {/* Ideal vector (cyan) */}
          {idealBloch.bloch_length > 1e-4 ? (
            <>
              <line
                x1={origin.x}
                y1={origin.y}
                x2={idealTip.x}
                y2={idealTip.y}
                stroke="#22d3ee"
                strokeWidth="2.5"
                strokeDasharray="3 2"
              />
              <circle cx={idealTip.x} cy={idealTip.y} r="4.5" fill="#22d3ee" />
            </>
          ) : (
            <circle cx={origin.x} cy={origin.y} r="4" fill="#22d3ee" />
          )}

          {/* Noisy vector (amber/rose) */}
          {noisyBloch.bloch_length > 1e-4 ? (
            <>
              <line
                x1={origin.x}
                y1={origin.y}
                x2={noisyTip.x}
                y2={noisyTip.y}
                stroke="#fb7185"
                strokeWidth="3"
              />
              <circle cx={noisyTip.x} cy={noisyTip.y} r="4.5" fill="#fb7185" />
            </>
          ) : (
            <circle
              cx={origin.x}
              cy={origin.y}
              r="7"
              fill="rgba(251, 113, 133, 0.3)"
              stroke="#fb7185"
              strokeWidth="1.5"
            />
          )}
        </svg>
      </div>

      <div className="space-y-2.5 sm:col-span-7 text-xs">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
          Bloch Vector Comparison ({qubitLabel})
        </div>

        <div className="rounded-xl border border-sky-300 bg-sky-50/90 p-2.5 font-mono">
          <div className="flex items-center justify-between text-sky-800 font-semibold">
            <span>Ideal State</span>
            <span>{idealBloch.state_label}</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-700">
            r = ({idealBloch.coordinates.x.toFixed(3)}, {idealBloch.coordinates.y.toFixed(3)},{' '}
            {idealBloch.coordinates.z.toFixed(3)}) · |r| = {idealBloch.bloch_length.toFixed(3)} ·
            Purity = {idealBloch.purity.toFixed(3)}
          </div>
        </div>

        <div className="rounded-xl border border-rose-300 bg-rose-50/90 p-2.5 font-mono">
          <div className="flex items-center justify-between text-rose-800 font-semibold">
            <span>Noisy State</span>
            <span>{noisyBloch.state_label}</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-700">
            r = ({noisyBloch.coordinates.x.toFixed(3)}, {noisyBloch.coordinates.y.toFixed(3)},{' '}
            {noisyBloch.coordinates.z.toFixed(3)}) · |r| = {noisyBloch.bloch_length.toFixed(3)} ·
            Purity = {noisyBloch.purity.toFixed(3)}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function NoiseLaboratory({ gameId, moveCount, onBackToBoard }) {
  const [channel, setChannel] = useState('depolarizing');
  const [probability, setProbability] = useState(0.25);
  const [shots, setShots] = useState(1000);
  const [seed, setSeed] = useState(42);
  const [source, setSource] = useState('session');
  const [blochQubit, setBlochQubit] = useState(0);
  const [qubitMetadata, setQubitMetadata] = useState([]);
  const [result, setResult] = useState(null);
  const [isRunning, setIsRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!gameId) return;
    let cancelled = false;
    fetchQuantumState(gameId)
      .then((data) => {
        if (!cancelled) setQubitMetadata(data.qubit_metadata || []);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [gameId, moveCount]);

  const executeNoiseRun = useCallback(async () => {
    if (!gameId) return;
    setIsRunning(true);
    setErrorMsg('');
    try {
      const data = await runNoiseExperiment(gameId, {
        channel,
        probability,
        blochQubit: source === 'session' ? blochQubit : 0,
        shots,
        seed: seed === '' ? null : Number(seed),
        source,
      });
      setResult(data);
    } catch (err) {
      setErrorMsg(err.message || 'Noise simulation failed.');
    } finally {
      setIsRunning(false);
    }
  }, [gameId, channel, probability, blochQubit, shots, seed, source]);

  useEffect(() => {
    executeNoiseRun();
  }, [executeNoiseRun]);

  const activeChannelMeta = CHANNEL_OPTIONS.find((c) => c.id === channel) || CHANNEL_OPTIONS[0];
  const cellQubits = qubitMetadata.filter((q) => q.register_type === 'cell');
  const outcomes = result?.outcomes || [];

  return (
    <div className="flex flex-col gap-5">
      {/* Header */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-slate-900">
            Quantum Noise &amp; Decoherence Laboratory
          </h2>
          <p className="text-xs text-slate-600">
            Simulate Qiskit Kraus noise channels without altering normal Quantum Tic-Tac-Toe rules.
          </p>
        </div>

        <button
          type="button"
          onClick={onBackToBoard}
          className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-white cursor-pointer"
        >
          ← Back to Board
        </button>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {/* Noise Controls */}
      <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-4">
        {/* Channel Selector */}
        <div className="space-y-2">
          <span className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
            1. Select Noise Channel
          </span>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {CHANNEL_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setChannel(opt.id)}
                className={`rounded-2xl border p-2.5 text-left transition cursor-pointer ${
                  channel === opt.id
                    ? 'border-rose-400 bg-rose-100/85 text-slate-900 shadow-xs'
                    : 'border-sky-200/80 bg-white/70 text-slate-700 hover:bg-white'
                }`}
              >
                <div className="text-xs font-bold">{opt.label}</div>
                <div className="mt-1 text-[11px] leading-snug text-slate-600">{opt.summary}</div>
              </button>
            ))}
          </div>
        </div>

        {/* Strength Slider, Source, Shots, Seed, Run */}
        <div className="grid grid-cols-1 gap-4 border-t border-sky-200/70 pt-4 lg:grid-cols-12 lg:items-end">
          <div className="space-y-1.5 lg:col-span-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-slate-700">
                2. Noise Strength ({activeChannelMeta.param})
              </span>
              <span className="font-mono font-bold text-rose-700">
                {probability.toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={probability}
              onChange={(e) => setProbability(Number(e.target.value))}
              className="w-full accent-rose-500 cursor-pointer"
              aria-label="Noise strength probability"
            />
          </div>

          <div className="space-y-1.5 lg:col-span-3">
            <label className="block text-xs font-semibold text-slate-700">
              Circuit Source
            </label>
            <select
              value={source}
              onChange={(e) => setSource(e.target.value)}
              className="w-full rounded-xl border border-sky-200 bg-white/85 px-3 py-2 text-xs text-slate-800 focus:border-sky-400 focus:outline-none"
            >
              {SOURCE_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5 lg:col-span-2">
            <label className="block text-xs font-semibold text-slate-700">Shots</label>
            <select
              value={shots}
              onChange={(e) => setShots(Number(e.target.value))}
              className="w-full rounded-xl border border-sky-200 bg-white/85 px-3 py-2 font-mono text-xs text-slate-800 focus:border-sky-400 focus:outline-none"
            >
              {[100, 500, 1000, 5000, 10000].map((s) => (
                <option key={s} value={s}>
                  {s.toLocaleString()}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5 lg:col-span-1">
            <label className="block text-xs font-semibold text-slate-700">Seed</label>
            <input
              type="number"
              min="0"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
              className="w-full rounded-xl border border-sky-200 bg-white/85 px-2.5 py-2 font-mono text-xs text-slate-800 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div className="lg:col-span-2">
            <button
              type="button"
              onClick={executeNoiseRun}
              disabled={isRunning}
              className="w-full rounded-xl bg-gradient-to-r from-rose-500 to-amber-500 px-4 py-2 text-xs font-bold text-white shadow-md shadow-rose-500/20 transition hover:brightness-105 active:scale-[0.98] disabled:opacity-50 cursor-pointer"
            >
              {isRunning ? 'Simulating…' : 'Run Experiment'}
            </button>
          </div>
        </div>

        {/* Bloch Qubit Picker when in Session mode */}
        {source === 'session' && cellQubits.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 border-t border-sky-200/70 pt-3">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-600 mr-1">
              Bloch Qubit:
            </span>
            {cellQubits.map((q) => (
              <button
                key={q.index}
                type="button"
                onClick={() => setBlochQubit(q.index)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold transition cursor-pointer ${
                  blochQubit === q.index
                    ? 'border-rose-400 bg-rose-100 text-rose-900'
                    : 'border-sky-200/80 bg-white/80 text-slate-700 hover:bg-white'
                }`}
              >
                {q.active_in_circuit && (
                  <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
                )}
                q{toSubscript(q.index)}
              </button>
            ))}
          </div>
        )}
      </section>

      {result && (
        <>
          {/* Purity & Fidelity KPI Row */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">
                State Fidelity
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900">
                {result.state_fidelity.toFixed(4)}
              </div>
            </div>
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">
                Ideal Purity
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-sky-700">
                {result.ideal.density_matrix.purity.toFixed(4)}
              </div>
            </div>
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">
                Noisy Purity
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-rose-700">
                {result.noisy.density_matrix.purity.toFixed(4)}
              </div>
            </div>
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">
                Prob. Shift (TVD)
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-amber-700">
                {result.total_variation_distance.toFixed(4)}
              </div>
            </div>
          </div>

          {/* Bloch Sphere & Probability Changes */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <section className="glass-panel rounded-3xl p-4 sm:p-5 lg:col-span-6">
              <MiniBlochComparison
                idealBloch={result.ideal.bloch}
                noisyBloch={result.noisy.bloch}
                qubitLabel={result.bloch_qubit_label}
              />
            </section>

            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3 lg:col-span-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Ideal vs Noisy Measurement Probabilities
                </h3>
                <span className="font-mono text-[11px] text-slate-600">
                  [{[...result.measured_qubit_labels].reverse().join(' · ')}] ·{' '}
                  {result.application_mode}
                </span>
              </div>

              <div className="max-h-60 space-y-2.5 overflow-y-auto pr-1">
                {outcomes.map((o) => (
                  <div
                    key={o.binary}
                    className="glass-card rounded-2xl p-2.5 space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-xs">
                      <span className="font-bold text-slate-900">{o.ket}</span>
                      <span className="text-slate-600">
                        Ideal:{' '}
                        <strong className="text-sky-700">
                          {(o.ideal_probability * 100).toFixed(1)}%
                        </strong>{' '}
                        ({o.ideal_count}) → Noisy:{' '}
                        <strong className="text-rose-700">
                          {(o.noisy_probability * 100).toFixed(1)}%
                        </strong>{' '}
                        ({o.noisy_count}){' '}
                        <span className="font-semibold text-amber-700">
                          [{o.probability_delta >= 0 ? '+' : ''}
                          {(o.probability_delta * 100).toFixed(1)}%]
                        </span>
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-1">
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-sky-100">
                        <div
                          className="h-full rounded-full bg-sky-500"
                          style={{ width: `${o.ideal_probability * 100}%` }}
                        />
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-rose-100">
                        <div
                          className="h-full rounded-full bg-rose-500"
                          style={{ width: `${o.noisy_probability * 100}%` }}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {/* Channel Physics Explanation */}
          <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-rose-800">
              How Each Quantum Noise Channel Works
            </h3>
            <p className="text-xs text-slate-700">
              <strong>Active Channel ({result.channel_name}):</strong> {result.channel_description}
            </p>
            <div className="grid grid-cols-1 gap-2 pt-1 text-xs text-slate-700 sm:grid-cols-2 lg:grid-cols-5">
              {CHANNEL_OPTIONS.map((ch) => (
                <div
                  key={ch.id}
                  className={`rounded-xl border p-2.5 ${
                    ch.id === result.channel
                      ? 'border-rose-400 bg-rose-100/85 text-slate-900'
                      : 'border-sky-200/80 bg-white/70 text-slate-600'
                  }`}
                >
                  <div className="font-semibold text-slate-900">{ch.label}</div>
                  <div className="mt-1 text-[11px] leading-snug">{ch.summary}</div>
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
