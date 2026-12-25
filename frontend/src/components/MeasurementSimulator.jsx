import { useCallback, useEffect, useState } from 'react';
import { fetchQuantumState, runMeasurementExperiment } from '../api';
import { toSubscript } from './BoardCell';

const SHOT_OPTIONS = [1, 10, 100, 1000, 10000];
const BASIS_OPTIONS = [
  { id: 'Z', label: 'Z Basis (|0⟩, |1⟩)' },
  { id: 'X', label: 'X Basis (|+⟩, |−⟩)' },
  { id: 'Y', label: 'Y Basis (|+i⟩, |−i⟩)' },
];

export default function MeasurementSimulator({ gameId, moveCount, onBackToBoard }) {
  const [shots, setShots] = useState(1000);
  const [basis, setBasis] = useState('Z');
  const [selectedQubits, setSelectedQubits] = useState([]);
  const [qubitMetadata, setQubitMetadata] = useState([]);
  const [experiment, setExperiment] = useState(null);
  const [runNumber, setRunNumber] = useState(0);
  const [isRunning, setIsRunning] = useState(false);
  const [progressPct, setProgressPct] = useState(0);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!gameId) return;
    let cancelled = false;
    fetchQuantumState(gameId)
      .then((data) => {
        if (!cancelled) {
          setQubitMetadata(data.qubit_metadata || []);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [gameId, moveCount]);

  const executeSimulation = useCallback(async () => {
    if (!gameId) return;
    setIsRunning(true);
    setProgressPct(25);
    setErrorMsg('');

    const progressTimer = setInterval(() => {
      setProgressPct((prev) => (prev < 85 ? prev + 15 : prev));
    }, 80);

    try {
      const data = await runMeasurementExperiment(gameId, {
        qubits: selectedQubits.length > 0 ? selectedQubits : null,
        shots,
        basis,
      });
      setProgressPct(100);
      setExperiment(data);
      setRunNumber((n) => n + 1);
    } catch (err) {
      setErrorMsg(err.message || 'Measurement simulation failed.');
      setProgressPct(0);
    } finally {
      clearInterval(progressTimer);
      setIsRunning(false);
    }
  }, [gameId, selectedQubits, shots, basis]);

  useEffect(() => {
    executeSimulation();
  }, [executeSimulation]);

  const toggleQubit = (idx) => {
    setErrorMsg('');
    setSelectedQubits((prev) => {
      if (prev.includes(idx)) return prev.filter((q) => q !== idx);
      if (prev.length >= 8) {
        setErrorMsg('Select up to 8 qubits for measurement simulation.');
        return prev;
      }
      return [...prev, idx].sort((a, b) => a - b);
    });
  };

  const outcomes = experiment?.outcomes || [];
  const maxScale = Math.max(
    0.05,
    ...outcomes.map((o) => Math.max(o.theoretical_probability, o.observed_frequency))
  );

  const cellQubits = qubitMetadata.filter((q) => q.register_type === 'cell');
  const ancillaQubits = qubitMetadata.filter((q) => q.register_type === 'ancilla_move');

  return (
    <div className="flex flex-col gap-5">
      {/* Header */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-slate-900">
            Quantum Measurement Probability Simulator
          </h2>
          <p className="text-xs text-slate-600">
            Independent repeated-shot sampling on session{' '}
            <code className="font-mono font-semibold text-sky-800">{gameId || '—'}</code> — never mutates the
            active game.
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

      {/* Separation Notice */}
      <div className="glass-card flex flex-wrap items-center justify-between gap-2 rounded-2xl border-teal-300/80 bg-teal-50/80 px-4 py-2.5 text-xs text-teal-900">
        <span>
          <strong>Isolated Experiment Mode:</strong> Unlike a game collapse (which runs{' '}
          <code className="font-mono">shots=1</code> and locks board squares), this simulator runs{' '}
          <code className="font-mono">N</code> shots on a copy of the circuit.
        </span>
        {experiment && (
          <span className="font-mono text-[11px] font-semibold text-teal-800">
            {experiment.sampler_backend} · Run #{runNumber}
          </span>
        )}
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {/* Experiment Controls */}
      <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-4">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-end">
          {/* Shot Selector */}
          <div className="space-y-1.5 lg:col-span-5">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
              Shot Count
            </label>
            <div className="flex flex-wrap gap-1.5">
              {SHOT_OPTIONS.map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setShots(opt)}
                  className={`rounded-xl border px-3 py-1.5 font-mono text-xs font-semibold transition cursor-pointer ${
                    shots === opt
                      ? 'border-sky-400 bg-sky-100/90 text-sky-900'
                      : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                  }`}
                >
                  {opt.toLocaleString()}
                </button>
              ))}
            </div>
          </div>

          {/* Measurement Basis Selector */}
          <div className="space-y-1.5 lg:col-span-5">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
              Measurement Basis
            </label>
            <div className="flex flex-wrap gap-1.5">
              {BASIS_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setBasis(opt.id)}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                    basis === opt.id
                      ? 'border-indigo-400 bg-indigo-100/90 text-indigo-900'
                      : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Run / Rerun Button */}
          <div className="lg:col-span-2 flex justify-end">
            <button
              type="button"
              onClick={executeSimulation}
              disabled={isRunning}
              className="w-full rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-4 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 transition hover:brightness-105 active:scale-[0.98] disabled:opacity-50 cursor-pointer"
            >
              {isRunning
                ? 'Simulating…'
                : runNumber > 0
                ? 'Rerun Experiment'
                : 'Run Simulation'}
            </button>
          </div>
        </div>

        {/* Simulation Progress Bar */}
        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px] text-slate-600">
            <span>
              {isRunning
                ? `Sampling ${shots.toLocaleString()} shots in ${basis}-basis…`
                : experiment
                ? `Completed ${experiment.shots.toLocaleString()} shots in ${experiment.basis}-basis (${experiment.basis_description})`
                : 'Ready to run experiment'}
            </span>
            <span className="font-mono font-semibold text-sky-800">{progressPct}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-sky-100">
            <div
              className="h-full rounded-full bg-gradient-to-r from-sky-500 via-indigo-500 to-teal-500 transition-all duration-200"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>

        {/* Qubit Target Selection */}
        {qubitMetadata.length > 0 && (
          <div className="space-y-2 border-t border-sky-200/70 pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
                Measured Qubits ({selectedQubits.length === 0 ? 'Auto: Active Cells' : `${selectedQubits.length} selected`})
              </span>
              {selectedQubits.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedQubits([])}
                  className="rounded-lg border border-sky-200 bg-white/80 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-white cursor-pointer"
                >
                  Auto-Select Active
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {cellQubits.map((q) => {
                const picked = selectedQubits.includes(q.index);
                return (
                  <button
                    key={q.index}
                    type="button"
                    onClick={() => toggleQubit(q.index)}
                    className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold transition cursor-pointer ${
                      picked
                        ? 'border-sky-400 bg-sky-100 text-sky-900'
                        : 'border-sky-200/80 bg-white/80 text-slate-700 hover:bg-white'
                    }`}
                  >
                    {q.active_in_circuit && (
                      <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
                    )}
                    q{toSubscript(q.index)}
                  </button>
                );
              })}
              <span className="mx-1 text-slate-400">|</span>
              {ancillaQubits.map((q) => {
                const picked = selectedQubits.includes(q.index);
                return (
                  <button
                    key={q.index}
                    type="button"
                    onClick={() => toggleQubit(q.index)}
                    className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold transition cursor-pointer ${
                      picked
                        ? 'border-indigo-400 bg-indigo-100 text-indigo-900'
                        : 'border-sky-200/80 bg-white/80 text-slate-700 hover:bg-white'
                    }`}
                  >
                    {q.active_in_circuit && (
                      <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
                    )}
                    m{toSubscript(q.index - 9)}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {experiment && (
        <>
          {/* Summary Stats */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">Shots</div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900">
                {experiment.shots.toLocaleString()}
              </div>
            </div>
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">Basis</div>
              <div className="mt-1 font-mono text-xl font-bold text-indigo-700">
                {experiment.basis}-Basis
              </div>
            </div>
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">
                Total Variation Dist.
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-sky-700">
                {experiment.total_variation_distance.toFixed(4)}
              </div>
            </div>
            <div className="glass-panel rounded-3xl p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-600">
                Max Abs Error
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-teal-700">
                {experiment.max_abs_error.toFixed(4)}
              </div>
            </div>
          </div>

          {/* Probability Histogram: Theoretical vs Observed */}
          <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                Probability Histogram (Theoretical vs Observed)
              </h3>
              <div className="flex items-center gap-4 text-xs text-slate-700">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" />
                  Theoretical |α|²
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-teal-500" />
                  Observed (Count / Shots)
                </span>
              </div>
            </div>

            <div className="font-mono text-[11px] text-slate-600">
              Measured qubits (MSB→LSB): [{[...experiment.measured_qubit_labels].reverse().join(' · ')}]
            </div>

            <div className="max-h-80 space-y-3 overflow-y-auto pr-1">
              {outcomes.map((item) => {
                const theoPct = (item.theoretical_probability / maxScale) * 100;
                const obsPct = (item.observed_frequency / maxScale) * 100;
                return (
                  <div
                    key={item.binary}
                    className="glass-card rounded-2xl p-3 space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-xs">
                      <span className="font-bold text-slate-900">{item.ket}</span>
                      <span className="text-slate-600">
                        Count: <strong className="text-teal-700">{item.observed_count}</strong> /{' '}
                        {experiment.shots} · Theo:{' '}
                        <strong className="text-sky-700">
                          {(item.theoretical_probability * 100).toFixed(2)}%
                        </strong>{' '}
                        vs Obs:{' '}
                        <strong className="text-teal-700">
                          {(item.observed_frequency * 100).toFixed(2)}%
                        </strong>
                      </span>
                    </div>

                    <div className="space-y-1">
                      <div className="h-2 w-full overflow-hidden rounded-full bg-sky-100">
                        <div
                          className="h-full rounded-full bg-sky-500 transition-all duration-300"
                          style={{
                            width: `${Math.max(theoPct, item.theoretical_probability > 0 ? 1.5 : 0)}%`,
                          }}
                        />
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-teal-100">
                        <div
                          className="h-full rounded-full bg-teal-500 transition-all duration-300"
                          style={{
                            width: `${Math.max(obsPct, item.observed_count > 0 ? 1.5 : 0)}%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Counts Table & Outcome Explanation */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <section className="glass-panel rounded-3xl p-4 sm:p-5 lg:col-span-7">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-700">
                Measurement Counts Table
              </h3>
              <div className="glass-card max-h-72 overflow-auto rounded-2xl">
                <table className="w-full border-collapse text-left font-mono text-xs">
                  <thead className="sticky top-0 bg-sky-100/95 text-[11px] uppercase text-slate-700">
                    <tr>
                      <th className="px-3 py-2">Outcome</th>
                      <th className="px-3 py-2 text-right">Count</th>
                      <th className="px-3 py-2 text-right">Observed Freq</th>
                      <th className="px-3 py-2 text-right">Theoretical Prob</th>
                      <th className="px-3 py-2 text-right">|Δ|</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sky-200/70">
                    {outcomes.map((item) => (
                      <tr key={item.binary} className="text-slate-700">
                        <td className="px-3 py-2 font-semibold text-sky-800">{item.ket}</td>
                        <td className="px-3 py-2 text-right">{item.observed_count}</td>
                        <td className="px-3 py-2 text-right font-semibold text-teal-700">
                          {item.observed_frequency.toFixed(4)}
                        </td>
                        <td className="px-3 py-2 text-right font-semibold text-sky-700">
                          {item.theoretical_probability.toFixed(4)}
                        </td>
                        <td className="px-3 py-2 text-right text-slate-500">
                          {item.abs_difference.toFixed(4)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-2.5 lg:col-span-5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-800">
                Understanding Measurement Outcomes
              </h3>
              <p className="text-xs leading-relaxed text-slate-700">
                According to the <strong>Born rule</strong>, measuring a quantum state yields basis
                state <code className="font-mono">|k⟩</code> with exact theoretical probability{' '}
                <code className="font-mono">P(k) = |αₖ|²</code>.
              </p>
              <p className="text-xs leading-relaxed text-slate-700">
                With <strong>{experiment.shots.toLocaleString()}</strong> independent shots, random
                sampling noise scales roughly as <code className="font-mono">1 / √N</code>. Try
                comparing <code className="font-mono">10</code> shots vs{' '}
                <code className="font-mono">10,000</code> shots: notice how{' '}
                <strong>Max Abs Error</strong> (currently{' '}
                <code className="font-mono font-semibold text-teal-700">
                  {experiment.max_abs_error.toFixed(4)}
                </code>
                ) shrinks as shots increase.
              </p>
              <p className="text-xs leading-relaxed text-slate-700">
                Changing the <strong>Measurement Basis</strong> (<code className="font-mono">Z</code>
                , <code className="font-mono">X</code>, or <code className="font-mono">Y</code>)
                rotates the qubits prior to readout, revealing interference patterns invisible in
                the computational basis alone.
              </p>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
