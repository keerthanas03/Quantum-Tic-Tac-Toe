import { useState } from 'react';
import EntanglementGraph from './EntanglementGraph';

export default function SidePanel({
  graph,
  collapsingEdges,
  collapseNodes,
  circuitData,
  onRefreshCircuit,
}) {
  const [activeTab, setActiveTab] = useState('graph');

  const handleSelectTab = (tab) => {
    setActiveTab(tab);
    if (tab === 'circuit') {
      onRefreshCircuit();
    }
  };

  return (
    <aside className="flex flex-col rounded-3xl border border-slate-800/90 bg-slate-900/65 p-4 backdrop-blur-md shadow-2xl">
      {/* Tab Bar */}
      <div
        role="tablist"
        aria-label="Quantum visualization tabs"
        className="grid grid-cols-2 gap-1.5 rounded-2xl border border-slate-800 bg-slate-950/80 p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'graph'}
          onClick={() => handleSelectTab('graph')}
          className={`rounded-xl px-3 py-2 text-xs sm:text-sm font-semibold transition cursor-pointer ${
            activeTab === 'graph'
              ? 'bg-slate-800 text-white shadow-sm border border-slate-700'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          Entanglement Graph
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'circuit'}
          onClick={() => handleSelectTab('circuit')}
          className={`rounded-xl px-3 py-2 text-xs sm:text-sm font-semibold transition cursor-pointer ${
            activeTab === 'circuit'
              ? 'bg-slate-800 text-white shadow-sm border border-slate-700'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          Quantum Circuit &amp; Rules
        </button>
      </div>

      {/* Tab Content */}
      <div className="mt-4 flex-1">
        {activeTab === 'graph' ? (
          <EntanglementGraph
            nodes={graph?.nodes || []}
            edges={graph?.edges || []}
            collapsingEdges={collapsingEdges}
            collapseNodes={collapseNodes}
          />
        ) : (
          <div className="flex flex-col gap-4">
            {/* Live Qiskit Circuit */}
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Live Qiskit Circuit
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={onRefreshCircuit}
                  className="rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition hover:border-slate-500 hover:text-white cursor-pointer"
                >
                  Refresh
                </button>
              </div>

              {circuitData ? (
                <>
                  <div className="flex flex-wrap gap-3 font-mono text-[11px] text-slate-400">
                    <span>Qubits: {circuitData.num_qubits}</span>
                    <span>Classical bits: {circuitData.num_clbits}</span>
                    <span>Depth: {circuitData.depth}</span>
                  </div>
                  <pre className="max-h-64 overflow-auto rounded-2xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-emerald-300">
                    {circuitData.circuit}
                  </pre>
                </>
              ) : (
                <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-xs text-slate-400">
                  Loading Qiskit circuit diagram…
                </div>
              )}
            </div>

            {/* 3-bullet plain-English explainer card */}
            <div className="rounded-2xl border border-cyan-500/25 bg-gradient-to-br from-cyan-500/10 via-slate-900 to-purple-500/10 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-cyan-200">
                How Quantum Tic-Tac-Toe Works
              </h3>
              <ul className="mt-2.5 space-y-2 text-xs sm:text-sm leading-relaxed text-slate-300">
                <li className="flex items-start gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                  <span>
                    <strong className="text-white">Superposition:</strong> You place a mark in
                    2 boxes at once (<code className="font-mono text-cyan-300">H</code> gate).
                  </span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-purple-400" />
                  <span>
                    <strong className="text-white">Entanglement:</strong> Overlapping moves link
                    boxes together (<code className="font-mono text-purple-300">CX</code> gate).
                  </span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                  <span>
                    <strong className="text-white">Collapse:</strong> Closing a loop forces a
                    measurement (<code className="font-mono text-amber-300">shots=1</code>) and
                    locks the marks.
                  </span>
                </li>
              </ul>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
