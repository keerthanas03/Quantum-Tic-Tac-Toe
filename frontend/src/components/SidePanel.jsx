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
    <aside className="glass-panel flex flex-col rounded-3xl p-4 sm:p-5">
      {/* Tab Bar */}
      <div
        role="tablist"
        aria-label="Quantum visualization tabs"
        className="glass-nav grid grid-cols-2 gap-1.5 rounded-2xl p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'graph'}
          onClick={() => handleSelectTab('graph')}
          className={`rounded-xl px-3 py-2 text-xs sm:text-sm font-semibold transition cursor-pointer ${
            activeTab === 'graph'
              ? 'bg-white/95 text-sky-900 shadow-sm border border-sky-200/80'
              : 'text-sky-100/95 hover:bg-blue-400/25 hover:text-white'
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
              ? 'bg-white/95 text-sky-900 shadow-sm border border-sky-200/80'
              : 'text-sky-100/95 hover:bg-blue-400/25 hover:text-white'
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
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-teal-500 shadow-[0_0_8px_rgba(20,184,166,0.6)]" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Live Qiskit Circuit
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={onRefreshCircuit}
                  className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1 text-[11px] font-semibold text-sky-800 transition hover:bg-white cursor-pointer"
                >
                  Refresh
                </button>
              </div>

              {circuitData ? (
                <>
                  <div className="flex flex-wrap gap-3 font-mono text-[11px] text-slate-600">
                    <span>Qubits: {circuitData.num_qubits}</span>
                    <span>Classical bits: {circuitData.num_clbits}</span>
                    <span>Depth: {circuitData.depth}</span>
                  </div>
                  <pre className="max-h-64 overflow-auto rounded-2xl border border-sky-300/60 bg-sky-950/90 p-3.5 font-mono text-[11px] leading-relaxed text-cyan-200 shadow-inner">
                    {circuitData.circuit}
                  </pre>
                </>
              ) : (
                <div className="glass-subtle rounded-2xl p-4 text-xs text-slate-600">
                  Loading Qiskit circuit diagram…
                </div>
              )}
            </div>

            {/* 3-bullet plain-English explainer card */}
            <div className="glass-card rounded-2xl p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-800">
                How Quantum Tic-Tac-Toe Works
              </h3>
              <ul className="mt-2.5 space-y-2 text-xs sm:text-sm leading-relaxed text-slate-700">
                <li className="flex items-start gap-2">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-sky-500" />
                  <span>
                    <strong className="text-slate-900">Superposition:</strong> You place a mark in
                    2 boxes at once (<code className="font-mono font-semibold text-sky-700">H</code> gate).
                  </span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-indigo-500" />
                  <span>
                    <strong className="text-slate-900">Entanglement:</strong> Overlapping moves link
                    boxes together (<code className="font-mono font-semibold text-indigo-700">CX</code> gate).
                  </span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-amber-500" />
                  <span>
                    <strong className="text-slate-900">Collapse:</strong> Closing a loop forces a
                    measurement (<code className="font-mono font-semibold text-amber-700">shots=1</code>) and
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
