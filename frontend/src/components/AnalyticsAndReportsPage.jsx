import { useCallback, useEffect, useState } from 'react';
import {
  downloadExperimentReport,
  fetchAnalyticsDashboard,
  fetchExperimentReport,
  fetchReportExperiments,
  getActivePlayerId,
  setActivePlayerId,
} from '../api';

function formatPercent(val) {
  return `${(Number(val || 0) * 100).toFixed(1)}%`;
}

function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

export default function AnalyticsAndReportsPage({
  onBackToBoard,
  onOpenStudio,
}) {
  const [playerId, setPlayerId] = useState(() => getActivePlayerId());
  const [playerDraft, setPlayerDraft] = useState(() => getActivePlayerId());
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [subTab, setSubTab] = useState('dashboard');

  const [dashboard, setDashboard] = useState(null);
  const [reportList, setReportList] = useState([]);
  const [selectedExpId, setSelectedExpId] = useState('');
  const [report, setReport] = useState(null);

  const [isLoading, setIsLoading] = useState(false);
  const [isReportLoading, setIsReportLoading] = useState(false);
  const [exportStatus, setExportStatus] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const loadAnalyticsAndList = useCallback(
    async ({ targetPlayer = playerId, sDate = startDate, eDate = endDate } = {}) => {
      setIsLoading(true);
      setErrorMsg('');
      try {
        const [dashData, listData] = await Promise.all([
          fetchAnalyticsDashboard({
            startDate: sDate,
            endDate: eDate,
            playerId: targetPlayer,
          }),
          fetchReportExperiments({
            startDate: sDate,
            endDate: eDate,
            playerId: targetPlayer,
          }),
        ]);
        setDashboard(dashData);
        const experiments = listData?.experiments || [];
        setReportList(experiments);

        if (experiments.length > 0) {
          const nextId = experiments.some((e) => e.experiment_id === selectedExpId)
            ? selectedExpId
            : experiments[0].experiment_id;
          setSelectedExpId(nextId);
        } else {
          setSelectedExpId('');
          setReport(null);
        }
      } catch (err) {
        setErrorMsg(err.message || 'Unable to load persisted analytics.');
      } finally {
        setIsLoading(false);
      }
    },
    [playerId, startDate, endDate, selectedExpId]
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setIsLoading(true);
      setErrorMsg('');
      try {
        const [dashData, listData] = await Promise.all([
          fetchAnalyticsDashboard({ startDate, endDate, playerId }),
          fetchReportExperiments({ startDate, endDate, playerId }),
        ]);
        if (cancelled) return;
        setDashboard(dashData);
        const experiments = listData?.experiments || [];
        setReportList(experiments);
        if (experiments.length > 0) {
          setSelectedExpId((prev) =>
            experiments.some((e) => e.experiment_id === prev)
              ? prev
              : experiments[0].experiment_id
          );
        } else {
          setSelectedExpId('');
          setReport(null);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err.message || 'Unable to load persisted analytics.');
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [playerId, startDate, endDate]);

  useEffect(() => {
    if (!selectedExpId) return;
    let cancelled = false;
    (async () => {
      setIsReportLoading(true);
      try {
        const rep = await fetchExperimentReport(selectedExpId, playerId);
        if (!cancelled) {
          setReport(rep);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err.message || 'Unable to generate experiment report.');
        }
      } finally {
        if (!cancelled) {
          setIsReportLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedExpId, playerId]);

  const handleApplyPlayer = (e) => {
    e.preventDefault();
    const cleaned = setActivePlayerId(playerDraft);
    setPlayerDraft(cleaned);
    setPlayerId(cleaned);
    setExportStatus('');
  };

  const handleClearFilters = () => {
    setStartDate('');
    setEndDate('');
    setExportStatus('');
  };

  const handleExport = async (format) => {
    if (!selectedExpId) return;
    setErrorMsg('');
    setExportStatus(`Exporting ${format.toUpperCase()} report...`);
    try {
      const filename = await downloadExperimentReport(selectedExpId, format, playerId);
      setExportStatus(`Downloaded ${filename}`);
    } catch (err) {
      setExportStatus('');
      setErrorMsg(err.message || `Unable to export ${format.toUpperCase()} report.`);
    }
  };

  const m = dashboard?.metrics;
  const totalGames = m?.total_games_played || 0;
  const winRate = totalGames > 0 ? ((m.wins / totalGames) * 100).toFixed(1) : '—';

  return (
    <div className="space-y-5">
      {/* Top Hero & Controls */}
      <section className="glass-panel rounded-3xl p-5 sm:p-6 space-y-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-bold text-slate-900">
                Analytics Dashboard &amp; Experiment Reports
              </h2>
              <span className="rounded-full border border-sky-400/60 bg-sky-100/80 px-2.5 py-0.5 text-[11px] font-semibold text-sky-900">
                SQLite Persistent · Player Isolated
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Live statistics computed strictly from completed games and saved Qiskit Experiment
              Studio records for player <strong className="font-mono text-sky-900">{playerId}</strong>.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setSubTab('dashboard')}
              className={`rounded-xl px-4 py-2 text-xs font-semibold transition cursor-pointer ${
                subTab === 'dashboard'
                  ? 'bg-gradient-to-r from-sky-500 to-cyan-500 text-white shadow-sm'
                  : 'border border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
              }`}
            >
              Analytics Dashboard
            </button>
            <button
              type="button"
              onClick={() => setSubTab('reports')}
              className={`rounded-xl px-4 py-2 text-xs font-semibold transition cursor-pointer ${
                subTab === 'reports'
                  ? 'bg-gradient-to-r from-sky-500 to-cyan-500 text-white shadow-sm'
                  : 'border border-sky-200 bg-white/80 text-slate-700 hover:bg-white'
              }`}
            >
              Experiment Reports ({reportList.length})
            </button>
            {onBackToBoard && (
              <button
                type="button"
                onClick={onBackToBoard}
                className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
              >
                ← Play Board
              </button>
            )}
          </div>
        </div>

        {/* Player Profile Isolation + Date Filters Bar */}
        <div className="glass-card rounded-2xl p-4 grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-end">
          <form onSubmit={handleApplyPlayer} className="lg:col-span-5 flex flex-col gap-1.5">
            <label htmlFor="analytics-player-id" className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              Isolated Player Profile ID
            </label>
            <div className="flex gap-2">
              <input
                id="analytics-player-id"
                type="text"
                value={playerDraft}
                onChange={(e) => setPlayerDraft(e.target.value)}
                placeholder="e.g. default, alice, lab-user"
                className="w-full rounded-xl border border-sky-200 bg-white/90 px-3 py-2 text-xs font-mono text-slate-900 focus:border-sky-400 focus:outline-none"
              />
              <button
                type="submit"
                className="shrink-0 rounded-xl border border-sky-300 bg-sky-100/90 px-3.5 py-2 text-xs font-semibold text-sky-900 hover:bg-sky-100 cursor-pointer"
              >
                Switch Profile
              </button>
            </div>
          </form>

          <div className="lg:col-span-2 flex flex-col gap-1.5">
            <label htmlFor="analytics-start-date" className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              Start Date
            </label>
            <input
              id="analytics-start-date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-xl border border-sky-200 bg-white/90 px-3 py-2 text-xs text-slate-900 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div className="lg:col-span-2 flex flex-col gap-1.5">
            <label htmlFor="analytics-end-date" className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              End Date
            </label>
            <input
              id="analytics-end-date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-xl border border-sky-200 bg-white/90 px-3 py-2 text-xs text-slate-900 focus:border-sky-400 focus:outline-none"
            />
          </div>

          <div className="lg:col-span-3 flex flex-wrap gap-2 lg:justify-end">
            <button
              type="button"
              onClick={() => loadAnalyticsAndList()}
              disabled={isLoading}
              className="rounded-xl bg-sky-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-sky-700 disabled:opacity-50 cursor-pointer"
            >
              {isLoading ? 'Refreshing...' : 'Refresh Data'}
            </button>
            {(startDate || endDate) && (
              <button
                type="button"
                onClick={handleClearFilters}
                className="rounded-xl border border-sky-200 bg-white/85 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
              >
                Clear Dates
              </button>
            )}
          </div>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="rounded-2xl border border-rose-300 bg-rose-100/85 px-4 py-3 text-xs font-medium text-rose-900"
          >
            {errorMsg}
          </div>
        )}
      </section>

      {/* DASHBOARD TAB */}
      {subTab === 'dashboard' && dashboard && (
        <>
          {!dashboard.has_data ? (
            <section className="glass-panel rounded-3xl p-8 text-center space-y-4">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-sky-200 bg-sky-100/80 font-mono text-lg font-bold text-sky-700">
                ∅
              </div>
              <h3 className="text-lg font-bold text-slate-900">
                No Stored Analytics Yet for &ldquo;{dashboard.player_id}&rdquo;
              </h3>
              <p className="mx-auto max-w-xl text-xs leading-relaxed text-slate-600">
                {dashboard.empty_state_message}
                {m?.incomplete_games_excluded > 0 && (
                  <span className="mt-2 block font-medium text-sky-800">
                    ({m.incomplete_games_excluded} in-progress game(s) are excluded until completed so
                    statistics remain accurate.)
                  </span>
                )}
              </p>
              <div className="flex flex-wrap justify-center gap-3 pt-1">
                {onBackToBoard && (
                  <button
                    type="button"
                    onClick={onBackToBoard}
                    className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 cursor-pointer"
                  >
                    Play a Match
                  </button>
                )}
                {onOpenStudio && (
                  <button
                    type="button"
                    onClick={onOpenStudio}
                    className="rounded-xl border border-sky-300 bg-white/85 px-5 py-2.5 text-xs font-semibold text-sky-900 hover:bg-white cursor-pointer"
                  >
                    Create Experiment in Studio
                  </button>
                )}
              </div>
            </section>
          ) : (
            <div className="space-y-5">
              {/* KPI Grid */}
              <section className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
                <div className="glass-card rounded-2xl p-4 space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Total Games Played
                  </div>
                  <div className="text-2xl font-bold text-slate-900">{m.total_games_played}</div>
                  <div className="text-[11px] text-slate-600">
                    Classical: <strong>{m.classical_games}</strong> · Quantum:{' '}
                    <strong>{m.quantum_games}</strong>
                  </div>
                  {m.incomplete_games_excluded > 0 && (
                    <div className="text-[10px] text-sky-700">
                      {m.incomplete_games_excluded} incomplete round(s) excluded
                    </div>
                  )}
                </div>

                <div className="glass-card rounded-2xl p-4 space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Match Outcomes (W / L / D)
                  </div>
                  <div className="text-2xl font-bold text-slate-900">
                    <span className="text-emerald-700">{m.wins}</span>
                    <span className="mx-1 text-slate-400">/</span>
                    <span className="text-rose-700">{m.losses}</span>
                    <span className="mx-1 text-slate-400">/</span>
                    <span className="text-amber-700">{m.draws}</span>
                  </div>
                  <div className="text-[11px] text-slate-600">
                    Win Rate: <strong>{winRate === '—' ? '—' : `${winRate}%`}</strong>
                  </div>
                </div>

                <div className="glass-card rounded-2xl p-4 space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Opponent Breakdown
                  </div>
                  <div className="text-2xl font-bold text-slate-900">
                    {m.ai_matches} <span className="text-sm font-semibold text-slate-500">AI</span>
                    <span className="mx-2 text-slate-300">·</span>
                    {m.multiplayer_matches}{' '}
                    <span className="text-sm font-semibold text-slate-500">Multiplayer</span>
                  </div>
                  <div className="text-[11px] text-slate-600">
                    Local Solo 2P:{' '}
                    <strong>
                      {Math.max(0, m.total_games_played - m.ai_matches - m.multiplayer_matches)}
                    </strong>
                  </div>
                </div>

                <div className="glass-card rounded-2xl p-4 space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Experiment Studio Count
                  </div>
                  <div className="text-2xl font-bold text-cyan-900">{m.experiment_count}</div>
                  <div className="text-[11px] text-slate-600">
                    Saved reports ready for PDF / CSV export
                  </div>
                </div>
              </section>

              {/* Quantum Operations Counters */}
              <section className="glass-panel rounded-3xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-sky-900">
                    Quantum Gameplay Telemetry
                  </h3>
                  <span className="text-[11px] text-slate-600">
                    Aggregated across completed quantum rounds
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="glass-subtle rounded-2xl p-3.5">
                    <div className="text-[11px] font-semibold text-slate-600">
                      Total Quantum Moves
                    </div>
                    <div className="mt-1 text-xl font-bold text-sky-900">
                      {m.total_quantum_moves}
                    </div>
                  </div>
                  <div className="glass-subtle rounded-2xl p-3.5">
                    <div className="text-[11px] font-semibold text-slate-600">
                      Entanglement Events
                    </div>
                    <div className="mt-1 text-xl font-bold text-indigo-900">
                      {m.entanglement_events}
                    </div>
                  </div>
                  <div className="glass-subtle rounded-2xl p-3.5">
                    <div className="text-[11px] font-semibold text-slate-600">
                      Measurement Events
                    </div>
                    <div className="mt-1 text-xl font-bold text-cyan-900">
                      {m.measurement_events}
                    </div>
                  </div>
                  <div className="glass-subtle rounded-2xl p-3.5">
                    <div className="text-[11px] font-semibold text-slate-600">
                      Collapse Events
                    </div>
                    <div className="mt-1 text-xl font-bold text-teal-900">
                      {m.collapse_events}
                    </div>
                  </div>
                </div>
              </section>

              {/* Recent Completed Matches Table */}
              <section className="glass-panel rounded-3xl p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
                    Recent Completed Matches
                  </h3>
                  <span className="text-[11px] text-slate-600">
                    Showing up to 20 most recent completed games
                  </span>
                </div>

                {dashboard.recent_games.length === 0 ? (
                  <p className="text-xs text-slate-600">
                    No completed games recorded yet in this filter window (experiments exist).
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-2xl border border-sky-200/80 bg-white/75">
                    <table className="min-w-full text-left text-xs">
                      <thead className="bg-sky-50/90 text-[11px] font-semibold uppercase tracking-wider text-slate-600">
                        <tr>
                          <th className="px-3.5 py-2.5">Game / Match</th>
                          <th className="px-3.5 py-2.5">Mode</th>
                          <th className="px-3.5 py-2.5">Opponent</th>
                          <th className="px-3.5 py-2.5">Result</th>
                          <th className="px-3.5 py-2.5">Quantum Moves</th>
                          <th className="px-3.5 py-2.5">Collapses</th>
                          <th className="px-3.5 py-2.5">Completed</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-sky-100 text-slate-800">
                        {dashboard.recent_games.map((g) => (
                          <tr key={g.match_uid} className="hover:bg-sky-50/50">
                            <td className="px-3.5 py-2.5 font-mono text-[11px]">{g.game_id}</td>
                            <td className="px-3.5 py-2.5 capitalize">{g.mode}</td>
                            <td className="px-3.5 py-2.5">
                              {g.is_multiplayer ? 'Multiplayer' : g.opponent === 'ai' ? 'AI' : 'Local 2P'}
                            </td>
                            <td className="px-3.5 py-2.5 font-semibold">
                              {g.outcome === 'win' ? (
                                <span className="text-emerald-700">Win ({g.player_symbol})</span>
                              ) : g.outcome === 'loss' ? (
                                <span className="text-rose-700">Loss ({g.winner} won)</span>
                              ) : (
                                <span className="text-amber-700">Draw</span>
                              )}
                            </td>
                            <td className="px-3.5 py-2.5 font-mono">{g.quantum_moves}</td>
                            <td className="px-3.5 py-2.5 font-mono">{g.collapse_events}</td>
                            <td className="px-3.5 py-2.5 text-[11px] text-slate-600">
                              {formatDateTime(g.completed_at)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          )}
        </>
      )}

      {/* EXPERIMENT REPORTS TAB */}
      {subTab === 'reports' && (
        <>
          {reportList.length === 0 ? (
            <section className="glass-panel rounded-3xl p-8 text-center space-y-4">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-sky-200 bg-sky-100/80 font-mono text-lg font-bold text-sky-700">
                ∅
              </div>
              <h3 className="text-lg font-bold text-slate-900">
                No Saved Experiments Found for &ldquo;{playerId}&rdquo;
              </h3>
              <p className="mx-auto max-w-xl text-xs leading-relaxed text-slate-600">
                Save an experiment in the Quantum Experiment Studio under profile{' '}
                <strong className="font-mono">{playerId}</strong> to generate technical reports and
                export PDF or CSV summaries.
              </p>
              {onOpenStudio && (
                <button
                  type="button"
                  onClick={onOpenStudio}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2.5 text-xs font-bold text-white shadow-md shadow-sky-500/20 cursor-pointer"
                >
                  Open Experiment Studio
                </button>
              )}
            </section>
          ) : (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              {/* Left Sidebar: Saved Experiments Picker */}
              <aside className="lg:col-span-4 glass-panel rounded-3xl p-4 space-y-3 h-fit">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                    Saved Experiments ({reportList.length})
                  </h3>
                </div>
                <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
                  {reportList.map((item) => {
                    const active = item.experiment_id === selectedExpId;
                    return (
                      <button
                        key={item.experiment_id}
                        type="button"
                        onClick={() => {
                          setSelectedExpId(item.experiment_id);
                          setExportStatus('');
                        }}
                        className={`w-full rounded-2xl border p-3 text-left transition cursor-pointer ${
                          active
                            ? 'border-sky-400 bg-white shadow-sm'
                            : 'border-sky-200/70 bg-white/60 hover:bg-white/90'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-slate-900 truncate">
                            {item.name}
                          </span>
                          <span className="shrink-0 rounded-full bg-sky-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-sky-900">
                            {item.num_qubits}Q
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap gap-2 text-[10px] text-slate-600">
                          <span>{item.gate_count} gates</span>
                          <span>·</span>
                          <span>Basis {item.measurement_basis}</span>
                          <span>·</span>
                          <span>{item.shots} shots</span>
                        </div>
                        {item.noise_enabled && (
                          <div className="mt-1 text-[10px] font-medium text-rose-700">
                            Noise: {item.noise_channel}
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              </aside>

              {/* Right Panel: Full Structured Experiment Report */}
              <main className="lg:col-span-8 glass-panel rounded-3xl p-5 sm:p-6 space-y-5">
                {isReportLoading || !report ? (
                  <div className="py-12 text-center text-xs font-medium text-slate-600">
                    Generating report from persisted Qiskit state...
                  </div>
                ) : (
                  <>
                    {/* Report Header + Export Buttons */}
                    <div className="flex flex-col gap-3 border-b border-sky-200/70 pb-4 sm:flex-row sm:items-center sm:justify-between">
                      <div>
                        <div className="text-[10px] font-semibold uppercase tracking-wider text-sky-700">
                          Report ID: {report.report_id}
                        </div>
                        <h3 className="text-lg font-bold text-slate-900">{report.name}</h3>
                        {report.description && (
                          <p className="mt-0.5 text-xs text-slate-600">{report.description}</p>
                        )}
                      </div>

                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleExport('csv')}
                          className="rounded-xl border border-sky-300 bg-white/90 px-3.5 py-2 text-xs font-semibold text-sky-900 hover:bg-white cursor-pointer"
                        >
                          Export CSV
                        </button>
                        <button
                          type="button"
                          onClick={() => handleExport('pdf')}
                          className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:brightness-105 cursor-pointer"
                        >
                          Export PDF
                        </button>
                      </div>
                    </div>

                    {exportStatus && (
                      <div className="rounded-xl border border-teal-300 bg-teal-50/90 px-3.5 py-2 text-xs font-medium text-teal-900">
                        {exportStatus}
                      </div>
                    )}

                    {/* Configuration + Measurement + Noise Summary Cards */}
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                      <div className="glass-card rounded-2xl p-3.5 space-y-1.5 text-xs">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-sky-900">
                          Configuration
                        </div>
                        <div>Qubits: <strong>{report.experiment_configuration.num_qubits}</strong></div>
                        <div>Gates: <strong>{report.experiment_configuration.gate_count}</strong></div>
                        <div>Depth: <strong>{report.experiment_configuration.total_depth}</strong></div>
                        <div className="text-[10px] text-slate-500">
                          Executed: {formatDateTime(report.experiment_configuration.executed_at)}
                        </div>
                      </div>

                      <div className="glass-card rounded-2xl p-3.5 space-y-1.5 text-xs">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-sky-900">
                          Measurement Settings
                        </div>
                        <div>Basis: <strong>{report.measurement_settings.basis}</strong></div>
                        <div>Shots: <strong>{report.measurement_settings.shots}</strong></div>
                        <div>
                          TVD:{' '}
                          <strong>
                            {report.observed_measurement_results.total_variation_distance.toFixed(4)}
                          </strong>
                        </div>
                        <div className="text-[10px] text-slate-500 truncate">
                          {report.measurement_settings.sampler_backend}
                        </div>
                      </div>

                      <div className="glass-card rounded-2xl p-3.5 space-y-1.5 text-xs">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-sky-900">
                          Noise Configuration
                        </div>
                        <div>
                          Status:{' '}
                          <strong>
                            {report.noise_configuration.enabled
                              ? `${report.noise_configuration.channel_name} (p=${report.noise_configuration.probability})`
                              : 'Ideal (No Noise)'}
                          </strong>
                        </div>
                        <div>
                          Purity Tr(ρ²):{' '}
                          <strong>{Number(report.final_state.purity).toFixed(4)}</strong>
                        </div>
                        <div>
                          Fidelity:{' '}
                          <strong>
                            {Number(report.noise_configuration.state_fidelity).toFixed(4)}
                          </strong>
                        </div>
                      </div>
                    </div>

                    {/* Initial Quantum State */}
                    <div className="glass-subtle rounded-2xl p-4 space-y-2">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                        Initial Quantum State
                      </h4>
                      <div className="flex flex-wrap gap-2">
                        {report.initial_quantum_state.map((st) => (
                          <div
                            key={st.qubit}
                            className="rounded-xl border border-sky-200 bg-white/85 px-3 py-1.5 text-xs"
                          >
                            <span className="font-mono font-bold text-sky-900">{st.qubit}</span>:{' '}
                            <span className="font-mono font-semibold text-slate-900">{st.label}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Circuit Operations */}
                    <div className="glass-subtle rounded-2xl p-4 space-y-3">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                        Circuit Operations
                      </h4>
                      <div className="flex flex-wrap gap-1.5">
                        {report.circuit_operations.operations.length === 0 ? (
                          <span className="text-xs text-slate-600">
                            Identity circuit (no user gates applied).
                          </span>
                        ) : (
                          report.circuit_operations.operations.map((op) => (
                            <span
                              key={op.step}
                              className="rounded-lg border border-sky-200 bg-white/85 px-2.5 py-1 font-mono text-[11px] text-slate-800"
                            >
                              {op.step}. {op.label}
                            </span>
                          ))
                        )}
                      </div>
                      <pre className="overflow-x-auto rounded-xl border border-sky-200/80 bg-white/90 p-3 font-mono text-[11px] leading-snug text-slate-800">
                        {report.circuit_operations.circuit_diagram}
                      </pre>
                    </div>

                    {/* Probability Comparison Visualization & Outcomes Table */}
                    <div className="glass-subtle rounded-2xl p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                          Theoretical vs Observed Probabilities
                        </h4>
                        <div className="flex items-center gap-3 text-[11px] text-slate-700">
                          <span className="flex items-center gap-1">
                            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-sky-500" />
                            Theoretical
                          </span>
                          <span className="flex items-center gap-1">
                            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-teal-500" />
                            Observed ({report.measurement_settings.shots} shots)
                          </span>
                        </div>
                      </div>

                      <div className="space-y-2.5">
                        {report.observed_measurement_results.outcomes.slice(0, 16).map((o) => (
                          <div key={o.binary} className="space-y-1 text-xs">
                            <div className="flex justify-between font-mono text-[11px] text-slate-700">
                              <span className="font-bold text-slate-900">{o.ket}</span>
                              <span>
                                T: {formatPercent(o.theoretical_probability)} · O:{' '}
                                {formatPercent(o.observed_frequency)} ({o.observed_count})
                              </span>
                            </div>
                            <div className="space-y-1">
                              <div className="h-2 w-full overflow-hidden rounded-full bg-sky-100">
                                <div
                                  className="h-full rounded-full bg-sky-500"
                                  style={{
                                    width: `${Math.max(
                                      o.theoretical_probability > 0 ? 2 : 0,
                                      o.theoretical_probability * 100
                                    )}%`,
                                  }}
                                />
                              </div>
                              <div className="h-2 w-full overflow-hidden rounded-full bg-teal-50">
                                <div
                                  className="h-full rounded-full bg-teal-500"
                                  style={{
                                    width: `${Math.max(
                                      o.observed_frequency > 0 ? 2 : 0,
                                      o.observed_frequency * 100
                                    )}%`,
                                  }}
                                />
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Per-Qubit Bloch Visualization */}
                    {Array.isArray(report.qubit_bloch_states) &&
                      report.qubit_bloch_states.length > 0 && (
                        <div className="glass-subtle rounded-2xl p-4 space-y-2.5">
                          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                            Reduced Qubit Bloch Vectors
                          </h4>
                          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 md:grid-cols-3">
                            {report.qubit_bloch_states.map((qb) => (
                              <div
                                key={qb.qubit_label}
                                className="rounded-xl border border-sky-200 bg-white/85 p-3 text-xs space-y-1"
                              >
                                <div className="flex items-center justify-between font-mono font-bold text-sky-900">
                                  <span>{qb.qubit_label}</span>
                                  <span className="text-[10px] font-semibold text-slate-600">
                                    Purity {Number(qb.purity).toFixed(3)}
                                  </span>
                                </div>
                                <div className="font-mono text-[10px] text-slate-600">
                                  ⟨X⟩={Number(qb.bloch_vector.x).toFixed(2)} · ⟨Y⟩=
                                  {Number(qb.bloch_vector.y).toFixed(2)} · ⟨Z⟩=
                                  {Number(qb.bloch_vector.z).toFixed(2)}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                    {/* Experiment Conclusions */}
                    <div className="glass-card rounded-2xl p-4 space-y-2">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-sky-900">
                        Experiment Conclusions
                      </h4>
                      <ul className="list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-slate-700">
                        {report.conclusions.map((c, idx) => (
                          <li key={idx}>{c}</li>
                        ))}
                      </ul>
                    </div>
                  </>
                )}
              </main>
            </div>
          )}
        </>
      )}
    </div>
  );
}
