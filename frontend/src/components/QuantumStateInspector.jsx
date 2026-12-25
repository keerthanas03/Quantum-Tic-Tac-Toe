import { useCallback, useEffect, useState } from 'react';
import { fetchQuantumState } from '../api';
import BlochSphere3D from './BlochSphere3D';
import { toSubscript } from './BoardCell';

function formatNum(val, digits = 6) {
  if (val === null || val === undefined) return '—';
  const num = Number(val);
  if (Math.abs(num) < 1e-12) return '0.000000';
  return num.toFixed(digits);
}

export default function QuantumStateInspector({ gameId, moveCount, onBackToBoard }) {
  const [selectedQubits, setSelectedQubits] = useState([]);
  const [blochQubit, setBlochQubit] = useState(0);
  const [inspection, setInspection] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const loadInspection = useCallback(
    async (qubitsOverride = selectedQubits) => {
      if (!gameId) return;
      setLoading(true);
      setErrorMsg('');
      try {
        const data = await fetchQuantumState(
          gameId,
          qubitsOverride.length > 0 ? qubitsOverride : null
        );
        setInspection(data);
      } catch (err) {
        setErrorMsg(err.message || 'Failed to inspect quantum state.');
      } finally {
        setLoading(false);
      }
    },
    [gameId, selectedQubits]
  );

  useEffect(() => {
    loadInspection(selectedQubits);
  }, [loadInspection, selectedQubits, moveCount]);

  const toggleQubit = (idx) => {
    setErrorMsg('');
    setBlochQubit(idx);
    setSelectedQubits((prev) => {
      if (prev.includes(idx)) {
        return prev.filter((q) => q !== idx);
      }
      if (prev.length >= 8) {
        setErrorMsg(
          'Select up to 8 qubits for reduced subsystem inspection, or choose "All 18 Qubits".'
        );
        return prev;
      }
      return [...prev, idx].sort((a, b) => a - b);
    });
  };

  const selectActiveQubits = () => {
    if (!inspection?.qubit_metadata) return;
    const active = inspection.qubit_metadata
      .filter((q) => q.active_in_circuit)
      .map((q) => q.index);
    if (active.length === 0) {
      setSelectedQubits([0, 1]);
      return;
    }
    if (active.length > 8) {
      setSelectedQubits([]);
      return;
    }
    setSelectedQubits(active);
  };

  const cellQubits = (inspection?.qubit_metadata || []).filter((q) => q.register_type === 'cell');
  const ancillaQubits = (inspection?.qubit_metadata || []).filter(
    (q) => q.register_type === 'ancilla_move'
  );

  const basisStates = inspection?.basis_states || [];
  const summary = inspection?.game_summary;
  const maxProb = Math.max(0.01, ...basisStates.map((s) => s.probability));

  return (
    <div className="flex flex-col gap-5">
      {/* Top Status & Navigation Bar */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-4">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-slate-900">
            Quantum State Inspector
          </h2>
          <p className="text-xs text-slate-600">
            Live Qiskit Statevector &amp; Density Matrix inspection for session{' '}
            <code className="font-mono font-semibold text-sky-800">{gameId || '—'}</code>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => loadInspection(selectedQubits)}
            disabled={loading}
            className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-sky-800 transition hover:bg-white disabled:opacity-50 cursor-pointer"
          >
            {loading ? 'Refreshing…' : 'Refresh State'}
          </button>
          <button
            type="button"
            onClick={onBackToBoard}
            className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-white cursor-pointer"
          >
            ← Back to Board
          </button>
        </div>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {inspection && (
        <>
          {/* Current Game State Indicator + Key Quantum Metrics */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Game Context Card */}
            <div className="glass-panel rounded-3xl p-4 sm:p-5 lg:col-span-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Current Game State
                </span>
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                    summary?.game_over
                      ? 'border-amber-400/70 bg-amber-100/85 text-amber-900'
                      : 'border-teal-400/65 bg-teal-100/80 text-teal-800'
                  }`}
                >
                  {summary?.game_over
                    ? summary.winner === 'DRAW'
                      ? 'Game Over: Draw'
                      : `Winner: Player ${summary.winner}`
                    : `Player ${summary?.current_player}'s Turn`}
                </span>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2 text-center font-mono text-xs">
                <div className="glass-card rounded-xl p-2">
                  <div className="text-[10px] text-slate-500">Moves</div>
                  <div className="mt-0.5 text-base font-bold text-slate-900">
                    {summary?.move_count ?? 0}
                  </div>
                </div>
                <div className="glass-card rounded-xl p-2">
                  <div className="text-[10px] text-slate-500">Active Edges</div>
                  <div className="mt-0.5 text-base font-bold text-sky-700">
                    {summary?.active_entanglement_edges ?? 0}
                  </div>
                </div>
                <div className="glass-card rounded-xl p-2">
                  <div className="text-[10px] text-slate-500">Collapses</div>
                  <div className="mt-0.5 text-base font-bold text-amber-700">
                    {inspection.measurement_results?.length ?? 0}
                  </div>
                </div>
              </div>

              <div className="mt-3">
                <div className="mb-1.5 text-[11px] text-slate-600">
                  Classical Board Marks (collapsed cells only, separate from qubits):
                </div>
                <div className="grid grid-cols-9 gap-1 font-mono text-xs">
                  {(summary?.classical_marks || []).map((mark, i) => (
                    <div
                      key={i}
                      className={`flex h-7 items-center justify-center rounded-lg border ${
                        mark === 'X'
                          ? 'border-sky-400/65 bg-sky-100/90 text-sky-800 font-bold'
                          : mark === 'O'
                          ? 'border-indigo-400/65 bg-indigo-100/90 text-indigo-800 font-bold'
                          : 'border-sky-200/80 bg-white/70 text-slate-400'
                      }`}
                      title={`Cell ${i}: ${mark || 'uncollapsed'}`}
                    >
                      {mark || i}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Quantum System Metrics */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-7">
              <div className="glass-panel rounded-3xl p-4">
                <div className="text-[11px] uppercase tracking-wider text-slate-600">
                  Qubit Count
                </div>
                <div className="mt-1.5 font-mono text-2xl font-bold text-slate-900">
                  {inspection.inspected_qubits.length}
                  <span className="text-sm font-normal text-slate-500">
                    {' '}
                    / {inspection.total_qubits}
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-slate-600">
                  {inspection.total_basis_states.toLocaleString()} basis states
                </div>
              </div>

              <div className="glass-panel rounded-3xl p-4">
                <div className="text-[11px] uppercase tracking-wider text-slate-600">
                  Representation
                </div>
                <div
                  className={`mt-1.5 text-lg font-bold ${
                    inspection.is_pure ? 'text-sky-700' : 'text-amber-700'
                  }`}
                >
                  {inspection.is_pure ? 'Pure |ψ⟩' : 'Mixed ρ'}
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-600">
                  {inspection.state_type}
                </div>
              </div>

              <div className="glass-panel rounded-3xl p-4">
                <div className="text-[11px] uppercase tracking-wider text-slate-600">
                  Purity Tr(ρ²)
                </div>
                <div className="mt-1.5 font-mono text-2xl font-bold text-slate-900">
                  {inspection.purity.toFixed(4)}
                </div>
                <div className="mt-1 text-[11px] text-slate-600">
                  {inspection.is_pure ? 'Coherent pure state' : 'Non-pure (entangled/mixed)'}
                </div>
              </div>

              <div className="glass-panel rounded-3xl p-4">
                <div className="text-[11px] uppercase tracking-wider text-slate-600">
                  Normalization
                </div>
                <div className="mt-1.5 font-mono text-2xl font-bold text-teal-700">
                  {inspection.norm.toFixed(6)}
                </div>
                <div className="mt-1 text-[11px] text-slate-600">
                  {inspection.is_normalized ? 'Valid (norm = 1)' : 'Unnormalized'}
                </div>
              </div>
            </div>
          </div>

          {/* Qubit Selection Controls */}
          <section className="glass-panel rounded-3xl p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Qubit Selection
                </h3>
                <p className="text-xs text-slate-600">
                  Inspect the full 18-qubit Statevector or select 1–8 qubits to partial-trace into a
                  reduced Statevector / Density Matrix.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedQubits([])}
                  className={`rounded-xl border px-2.5 py-1 text-xs font-semibold transition cursor-pointer ${
                    selectedQubits.length === 0
                      ? 'border-sky-400 bg-sky-100/90 text-sky-900'
                      : 'border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
                  }`}
                >
                  All 18 Qubits
                </button>
                <button
                  type="button"
                  onClick={selectActiveQubits}
                  className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  Active Qubits
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedQubits([0, 1])}
                  className="rounded-xl border border-sky-200 bg-white/80 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
                >
                  q₀, q₁ Subset
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="glass-card rounded-2xl p-3">
                <div className="mb-2 text-[11px] font-semibold text-slate-600">
                  Board Cell Qubits (q₀–q₈)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {cellQubits.map((q) => {
                    const isPicked = selectedQubits.includes(q.index);
                    return (
                      <button
                        key={q.index}
                        type="button"
                        onClick={() => toggleQubit(q.index)}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-xs font-semibold transition cursor-pointer ${
                          isPicked
                            ? 'border-sky-400 bg-sky-100 text-sky-900'
                            : 'border-sky-200/80 bg-white/80 text-slate-700 hover:bg-white'
                        }`}
                      >
                        {q.active_in_circuit && (
                          <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
                        )}
                        q{toSubscript(q.cell_index)}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="glass-card rounded-2xl p-3">
                <div className="mb-2 text-[11px] font-semibold text-slate-600">
                  Move Ancilla Qubits (m₀–m₈)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {ancillaQubits.map((q) => {
                    const isPicked = selectedQubits.includes(q.index);
                    return (
                      <button
                        key={q.index}
                        type="button"
                        onClick={() => toggleQubit(q.index)}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-xs font-semibold transition cursor-pointer ${
                          isPicked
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
            </div>

            <div className="font-mono text-[11px] text-slate-600">
              Inspected order ({inspection.bit_order}): [
              {[...inspection.inspected_qubit_labels].reverse().join(' · ')}]
            </div>
          </section>

          {/* Interactive 3D Bloch Sphere */}
          <BlochSphere3D
            gameId={gameId}
            moveCount={moveCount}
            selectedQubit={blochQubit}
            qubitMetadata={inspection.qubit_metadata || []}
            onSelectQubit={setBlochQubit}
          />

          {/* Charts Row: Probability Distribution + Real/Imaginary Amplitudes or Density Matrix */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* Probability Distribution Chart */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Probability Distribution P(|k⟩)
                </h3>
                <span className="font-mono text-[11px] text-slate-600">
                  {inspection.non_zero_basis_states} non-zero states
                </span>
              </div>

              <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {basisStates.map((state) => {
                  const pct = (state.probability / maxProb) * 100;
                  return (
                    <div key={state.index} className="space-y-1">
                      <div className="flex items-center justify-between font-mono text-xs">
                        <span className="font-semibold text-slate-800">{state.ket}</span>
                        <span className="font-semibold text-sky-700">
                          {(state.probability * 100).toFixed(2)}% ({state.probability.toFixed(4)})
                        </span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-sky-100">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-sky-500 to-indigo-500 transition-all duration-300"
                          style={{ width: `${Math.max(pct, state.probability > 0 ? 1.5 : 0)}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            {/* Real & Imaginary Visualization */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                  {inspection.is_pure
                    ? 'Real & Imaginary Amplitudes (Re(α), Im(α))'
                    : 'Mixed State Density Matrix (Re(ρ), Im(ρ))'}
                </h3>
                <div className="flex items-center gap-3 text-[11px] text-slate-600">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-sky-500" />
                    Real
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-indigo-500" />
                    Imag
                  </span>
                </div>
              </div>

              {inspection.is_pure ? (
                <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1">
                  {basisStates.map((state) => {
                    const re = state.amplitude_real ?? 0;
                    const im = state.amplitude_imag ?? 0;
                    return (
                      <div
                        key={state.index}
                        className="glass-card rounded-xl p-2.5"
                      >
                        <div className="mb-1.5 flex items-center justify-between font-mono text-xs">
                          <span className="font-semibold text-slate-800">{state.ket}</span>
                          <span className="text-slate-600">
                            {formatNum(re, 4)} {im >= 0 ? '+' : '−'}{' '}
                            {formatNum(Math.abs(im), 4)}i
                          </span>
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[10px] font-semibold text-sky-700 w-5">Re</span>
                            <div className="relative h-2 flex-1 rounded-full bg-sky-100">
                              <div
                                className="h-full rounded-full bg-sky-500"
                                style={{ width: `${Math.min(100, Math.abs(re) * 100)}%` }}
                              />
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[10px] font-semibold text-indigo-700 w-5">Im</span>
                            <div className="relative h-2 flex-1 rounded-full bg-indigo-100">
                              <div
                                className="h-full rounded-full bg-indigo-500"
                                style={{ width: `${Math.min(100, Math.abs(im) * 100)}%` }}
                              />
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="rounded-xl border border-amber-300 bg-amber-50/90 p-3 text-xs text-amber-900">
                    This subsystem is <strong>non-pure (mixed)</strong> with purity{' '}
                    <code className="font-mono">{inspection.purity.toFixed(4)}</code> because it is
                    entangled with unselected qubits (or unconditioned across measurements). A mixed
                    state is described by its density matrix ρ rather than a single statevector.
                  </div>

                  {inspection.density_matrix?.real_matrix ? (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <div className="mb-1.5 font-mono text-[11px] font-semibold text-sky-800">
                          Re(ρ) ({inspection.density_matrix.dimension}×
                          {inspection.density_matrix.dimension})
                        </div>
                        <div className="glass-card overflow-auto rounded-xl p-2 font-mono text-[10px]">
                          {inspection.density_matrix.real_matrix.map((row, rIdx) => (
                            <div key={rIdx} className="flex gap-1.5 whitespace-nowrap">
                              {row.map((val, cIdx) => (
                                <span
                                  key={cIdx}
                                  className={`inline-block w-12 text-right ${
                                    Math.abs(val) > 1e-6 ? 'text-sky-800 font-semibold' : 'text-slate-400'
                                  }`}
                                >
                                  {val.toFixed(3)}
                                </span>
                              ))}
                            </div>
                          ))}
                        </div>
                      </div>
                      <div>
                        <div className="mb-1.5 font-mono text-[11px] font-semibold text-indigo-800">
                          Im(ρ) ({inspection.density_matrix.dimension}×
                          {inspection.density_matrix.dimension})
                        </div>
                        <div className="glass-card overflow-auto rounded-xl p-2 font-mono text-[10px]">
                          {inspection.density_matrix.imag_matrix.map((row, rIdx) => (
                            <div key={rIdx} className="flex gap-1.5 whitespace-nowrap">
                              {row.map((val, cIdx) => (
                                <span
                                  key={cIdx}
                                  className={`inline-block w-12 text-right ${
                                    Math.abs(val) > 1e-6 ? 'text-indigo-800 font-semibold' : 'text-slate-400'
                                  }`}
                                >
                                  {val.toFixed(3)}
                                </span>
                              ))}
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-slate-600">
                      Select ≤ 4 qubits to inspect the full ρ matrix entries; diagonal probabilities
                      are shown in the table below.
                    </p>
                  )}
                </div>
              )}
            </section>
          </div>

          {/* Statevector / Basis States Table */}
          <section className="glass-panel rounded-3xl p-4 sm:p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                {inspection.is_pure
                  ? 'Statevector Amplitudes Table'
                  : 'Computational Basis Probabilities (Mixed State)'}
              </h3>
              <span className="font-mono text-[11px] text-slate-600">
                Showing {basisStates.length} of {inspection.total_basis_states.toLocaleString()}{' '}
                basis states
              </span>
            </div>

            <div className="glass-card max-h-80 overflow-auto rounded-2xl">
              <table className="w-full border-collapse text-left font-mono text-xs">
                <thead className="sticky top-0 bg-sky-100/95 text-[11px] uppercase text-slate-700 backdrop-blur-md">
                  <tr>
                    <th className="px-3 py-2.5">Ket</th>
                    <th className="px-3 py-2.5">Binary (MSB→LSB)</th>
                    <th className="px-3 py-2.5 text-right">Re(α)</th>
                    <th className="px-3 py-2.5 text-right">Im(α)</th>
                    <th className="px-3 py-2.5 text-right">|α|</th>
                    <th className="px-3 py-2.5 text-right">Phase (rad)</th>
                    <th className="px-3 py-2.5 text-right">Probability</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-200/70">
                  {basisStates.map((state) => (
                    <tr
                      key={state.index}
                      className={
                        state.probability > 1e-12
                          ? 'bg-white/70 text-slate-800'
                          : 'text-slate-400'
                      }
                    >
                      <td className="px-3 py-2 font-semibold text-sky-800">{state.ket}</td>
                      <td className="px-3 py-2">{state.binary}</td>
                      <td className="px-3 py-2 text-right">{formatNum(state.amplitude_real)}</td>
                      <td className="px-3 py-2 text-right">{formatNum(state.amplitude_imag)}</td>
                      <td className="px-3 py-2 text-right">{formatNum(state.magnitude)}</td>
                      <td className="px-3 py-2 text-right">
                        {state.phase_radians !== null ? formatNum(state.phase_radians, 4) : '—'}
                      </td>
                      <td className="px-3 py-2 text-right font-semibold text-teal-700">
                        {formatNum(state.probability)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Session Measurement Results & Quantity Explainer */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* Measurement Results */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-700">
                Session Measurement Results (shots=1)
              </h3>
              {inspection.measurement_results.length === 0 ? (
                <p className="text-xs text-slate-600">
                  No loop collapses have occurred in this session yet.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {inspection.measurement_results.map((res, idx) => (
                    <div
                      key={`${res.bitstring}-${idx}`}
                      className="rounded-xl border border-amber-300 bg-amber-50/90 p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                        <span className="font-semibold text-amber-900">
                          Collapse #{idx + 1} · Cycle [{res.cycle_nodes.join(', ')}]
                        </span>
                        <span className="font-semibold text-amber-800">|{res.bitstring}⟩</span>
                      </div>
                      <div className="mt-1.5 font-mono text-[11px] text-slate-700">
                        Qubit bits:{' '}
                        {Object.entries(res.measured_bits)
                          .map(([q, b]) => `q${q}=${b}`)
                          .join(', ')}
                      </div>
                      <div className="mt-1 text-[11px] text-slate-700">
                        Board locks:{' '}
                        {Object.entries(res.collapsed_cells)
                          .map(([c, m]) => `Cell ${c} → ${m}`)
                          .join(', ')}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Explanation of Each Displayed Quantity */}
            <section className="glass-panel rounded-3xl p-4 sm:p-5">
              <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-sky-800">
                Quantity Guide
              </h3>
              <dl className="space-y-2 text-xs leading-relaxed text-slate-700">
                <div>
                  <dt className="font-semibold text-slate-900">Qubit Count</dt>
                  <dd>
                    9 board cell qubits (<code className="font-mono">q₀–q₈</code>) + 9 move ancillas (
                    <code className="font-mono">m₀–m₈</code>) = 18 total qubits.
                  </dd>
                </div>
                <div>
                  <dt className="font-semibold text-slate-900">Binary Notation (MSB→LSB)</dt>
                  <dd>
                    Qiskit bitstrings list the highest qubit index on the left and the lowest on
                    the right (e.g., for <code className="font-mono">[q₀, q₁, m₀]</code>,{' '}
                    <code className="font-mono">|101⟩</code> means <code className="font-mono">m₀=1, q₁=0, q₀=1</code>).
                  </dd>
                </div>
                <div>
                  <dt className="font-semibold text-slate-900">Statevector Amplitudes (Re &amp; Im)</dt>
                  <dd>
                    Complex probability amplitudes <code className="font-mono">α = Re + i·Im</code>{' '}
                    for pure states. Squaring their magnitude gives the outcome probability{' '}
                    <code className="font-mono">|α|²</code>.
                  </dd>
                </div>
                <div>
                  <dt className="font-semibold text-slate-900">Normalization &amp; Purity Tr(ρ²)</dt>
                  <dd>
                    Valid states satisfy <code className="font-mono">‖ψ‖₂ = 1</code> or{' '}
                    <code className="font-mono">Tr(ρ) = 1</code>. Purity equals{' '}
                    <code className="font-mono">1.0</code> for pure states and drops below{' '}
                    <code className="font-mono">1.0</code> for mixed (entangled subset) states.
                  </dd>
                </div>
                <div>
                  <dt className="font-semibold text-slate-900">Measurement Results</dt>
                  <dd>
                    Actual <code className="font-mono">shots=1</code> bitstrings sampled by
                    Qiskit&apos;s <code className="font-mono">StatevectorSampler</code> when a cycle
                    collapses, projecting the circuit onto the observed outcome.
                  </dd>
                </div>
              </dl>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
