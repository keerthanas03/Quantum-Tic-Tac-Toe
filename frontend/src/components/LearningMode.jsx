import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  fetchLearningModule,
  fetchLearningModules,
  resetLearningProgress,
  runLearningExperiment,
  submitLearningQuiz,
} from '../api';

const INIT_LABEL_MAP = {
  0: '|0⟩',
  1: '|1⟩',
  '+': '|+⟩',
  '-': '|−⟩',
  '+i': '|+i⟩',
  '-i': '|−i⟩',
};

function MiniCircuitVisual({ circuit }) {
  const numQubits = circuit?.num_qubits || 1;
  const initialStates = circuit?.initial_states || [];
  const operations = circuit?.operations || [];

  const labelWidth = 82;
  const colWidth = 50;
  const rowHeight = 36;
  const topPad = 20;
  const svgWidth = Math.max(340, labelWidth + (operations.length + 1) * colWidth);
  const svgHeight = topPad + numQubits * rowHeight + 12;
  const wireY = (qIdx) => topPad + qIdx * rowHeight;

  return (
    <div className="glass-card overflow-x-auto rounded-2xl p-2.5">
      <svg
        width={svgWidth}
        height={svgHeight}
        viewBox={`0 0 ${svgWidth} ${svgHeight}`}
        className="select-none"
        role="img"
        aria-label="Lesson Qiskit circuit visualization"
      >
        {Array.from({ length: numQubits }, (_, qIdx) => {
          const y = wireY(qIdx);
          const initTxt = INIT_LABEL_MAP[initialStates[qIdx] || '0'] || '|0⟩';
          return (
            <g key={`w-${qIdx}`}>
              <text
                x={8}
                y={y}
                dominantBaseline="central"
                fill="#0369a1"
                fontSize="11"
                fontWeight="700"
                fontFamily="JetBrains Mono, monospace"
              >
                q{qIdx}
              </text>
              <rect
                x={28}
                y={y - 9}
                width="32"
                height="18"
                rx="5"
                fill="#e0f2fe"
                stroke="#7dd3fc"
                strokeWidth="1"
              />
              <text
                x={44}
                y={y}
                textAnchor="middle"
                dominantBaseline="central"
                fill="#075985"
                fontSize="9.5"
                fontWeight="700"
                fontFamily="JetBrains Mono, monospace"
              >
                {initTxt}
              </text>
              <line
                x1={labelWidth - 14}
                y1={y}
                x2={svgWidth - 12}
                y2={y}
                stroke="#94a3b8"
                strokeWidth="1.5"
              />
            </g>
          );
        })}

        {operations.map((op, idx) => {
          const cx = labelWidth + idx * colWidth + colWidth / 2;
          const targetY = wireY(op.target);
          const gate = op.gate;

          if ((gate === 'CX' || gate === 'CZ' || gate === 'SWAP') && op.control !== null) {
            const controlY = wireY(op.control);
            return (
              <g key={`g-${idx}`}>
                <line
                  x1={cx}
                  y1={controlY}
                  x2={cx}
                  y2={targetY}
                  stroke="#0284c7"
                  strokeWidth="2"
                />
                {gate === 'SWAP' ? (
                  <>
                    <path
                      d={`M ${cx - 5} ${controlY - 5} L ${cx + 5} ${controlY + 5} M ${cx + 5} ${controlY - 5} L ${cx - 5} ${controlY + 5}`}
                      stroke="#0284c7"
                      strokeWidth="2"
                    />
                    <path
                      d={`M ${cx - 5} ${targetY - 5} L ${cx + 5} ${targetY + 5} M ${cx + 5} ${targetY - 5} L ${cx - 5} ${targetY + 5}`}
                      stroke="#0284c7"
                      strokeWidth="2"
                    />
                  </>
                ) : (
                  <>
                    <circle cx={cx} cy={controlY} r="4.5" fill="#0284c7" />
                    <circle
                      cx={cx}
                      cy={targetY}
                      r="10"
                      fill="#ffffff"
                      stroke="#0284c7"
                      strokeWidth="2"
                    />
                    <line
                      x1={cx - 5.5}
                      y1={targetY}
                      x2={cx + 5.5}
                      y2={targetY}
                      stroke="#0369a1"
                      strokeWidth="1.8"
                    />
                    <line
                      x1={cx}
                      y1={targetY - 5.5}
                      x2={cx}
                      y2={targetY + 5.5}
                      stroke="#0369a1"
                      strokeWidth="1.8"
                    />
                  </>
                )}
              </g>
            );
          }

          const isH = gate === 'H';
          return (
            <g key={`g-${idx}`}>
              <rect
                x={cx - 12}
                y={targetY - 11}
                width="24"
                height="22"
                rx="5"
                fill={isH ? '#e0f2fe' : '#e0e7ff'}
                stroke={isH ? '#0284c7' : '#4f46e5'}
                strokeWidth="1.5"
              />
              <text
                x={cx}
                y={targetY}
                textAnchor="middle"
                dominantBaseline="central"
                fill={isH ? '#075985' : '#3730a3'}
                fontSize="10.5"
                fontWeight="700"
                fontFamily="JetBrains Mono, monospace"
              >
                {gate}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default function LearningMode({ onBackToBoard }) {
  const [modules, setModules] = useState([]);
  const [progress, setProgress] = useState(null);
  const [selectedLessonId, setSelectedLessonId] = useState('intro-qubits');
  const [lessonDetail, setLessonDetail] = useState(null);
  const [experimentOutput, setExperimentOutput] = useState(null);

  const [showExpHint, setShowExpHint] = useState(false);
  const [showQuizHint, setShowQuizHint] = useState(false);
  const [selectedAnswer, setSelectedAnswer] = useState(null);
  const [quizFeedback, setQuizFeedback] = useState(null);

  const [customNoiseProb, setCustomNoiseProb] = useState(0.2);
  const [loadingLesson, setLoadingLesson] = useState(false);
  const [runningExp, setRunningExp] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const loadModuleList = useCallback(async () => {
    const data = await fetchLearningModules();
    setModules(data.modules || []);
    setProgress(data.progress || null);
    return data;
  }, []);

  const loadLesson = useCallback(
    async (lessonId) => {
      setLoadingLesson(true);
      setErrorMsg('');
      setShowExpHint(false);
      setShowQuizHint(false);
      try {
        const [detail] = await Promise.all([
          fetchLearningModule(lessonId),
          loadModuleList(),
        ]);
        setLessonDetail(detail.lesson);
        setExperimentOutput(detail.initial_experiment);
        setProgress(detail.progress);

        const q = detail.lesson.quiz;
        if (q.answered) {
          setSelectedAnswer(q.selected_index);
          setQuizFeedback({
            correct: q.is_correct,
            correct_index: q.correct_index,
            explanation: q.explanation,
          });
        } else {
          setSelectedAnswer(null);
          setQuizFeedback(null);
        }
      } catch (err) {
        setErrorMsg(err.message || 'Unable to load learning module.');
      } finally {
        setLoadingLesson(false);
      }
    },
    [loadModuleList]
  );

  useEffect(() => {
    let active = true;
    (async () => {
      if (!active) return;
      await loadLesson(selectedLessonId);
    })();
    return () => {
      active = false;
    };
  }, [selectedLessonId, loadLesson]);

  const handleRunOption = async (
    optionId,
    { shots = null, noiseProbability = null } = {}
  ) => {
    if (!lessonDetail) return;
    setRunningExp(true);
    setErrorMsg('');
    try {
      const res = await runLearningExperiment(lessonDetail.lesson_id, {
        optionId,
        shots,
        noiseProbability,
      });
      setExperimentOutput(res);
      setProgress(res.progress);
      await loadModuleList();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to run Qiskit lesson experiment.');
    } finally {
      setRunningExp(false);
    }
  };

  const handleCheckQuiz = async () => {
    if (!lessonDetail || selectedAnswer === null) return;
    setErrorMsg('');
    try {
      const res = await submitLearningQuiz(lessonDetail.lesson_id, selectedAnswer);
      setQuizFeedback({
        correct: res.correct,
        correct_index: res.correct_index,
        explanation: res.explanation,
      });
      setProgress(res.progress);
      await loadModuleList();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to submit quiz answer.');
    }
  };

  const handleResetAll = async () => {
    setErrorMsg('');
    try {
      const resetProg = await resetLearningProgress();
      setProgress(resetProg);
      await loadLesson(selectedLessonId);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to reset progress.');
    }
  };

  const sim = experimentOutput?.simulation || null;
  const outcomes = useMemo(() => sim?.measurement?.outcomes || [], [sim]);
  const maxProbScale = useMemo(
    () =>
      Math.max(
        0.1,
        ...outcomes.map((o) => Math.max(o.theoretical_probability, o.observed_frequency))
      ),
    [outcomes]
  );

  const currentIdx = modules.findIndex((m) => m.lesson_id === selectedLessonId);
  const prevLesson = currentIdx > 0 ? modules[currentIdx - 1] : null;
  const nextLesson =
    currentIdx >= 0 && currentIdx < modules.length - 1 ? modules[currentIdx + 1] : null;

  return (
    <div className="flex flex-col gap-5">
      {/* Top Progress & Score Header */}
      <section className="glass-panel rounded-3xl px-5 py-4 space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg sm:text-xl font-bold text-slate-900">
                Quantum Learning Mode
              </h2>
              <span className="rounded-full border border-teal-400/60 bg-teal-100/80 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-teal-800">
                10 Guided Interactive Lessons · Real Qiskit
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Learn qubits, gates, entanglement, collapse, and noise by running live quantum simulations.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
            <div className="glass-card rounded-xl px-3 py-1.5 font-mono text-xs font-semibold text-sky-900">
              Quiz Score:{' '}
              <span className="text-teal-700">
                {progress?.quiz_score ?? 0} / {progress?.total_questions ?? 10}
              </span>
            </div>
            <button
              type="button"
              onClick={handleResetAll}
              className="rounded-xl border border-sky-200 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
            >
              Reset Progress
            </button>
            <button
              type="button"
              onClick={onBackToBoard}
              className="rounded-xl border border-sky-200 bg-white/80 px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-white cursor-pointer"
            >
              ← Back to Board
            </button>
          </div>
        </div>

        {/* Overall Lesson Progress Bar */}
        <div className="space-y-1.5 border-t border-sky-200/70 pt-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold text-slate-700">
              Lesson Progress: {progress?.completed_count ?? 0} of{' '}
              {progress?.total_lessons ?? 10} completed
            </span>
            <span className="font-mono font-bold text-sky-800">
              {progress?.completion_percentage ?? 0}%
            </span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full bg-sky-100">
            <div
              className="h-full rounded-full bg-gradient-to-r from-sky-500 via-cyan-500 to-teal-500 transition-all duration-300"
              style={{ width: `${progress?.completion_percentage ?? 0}%` }}
            />
          </div>
        </div>
      </section>

      {errorMsg && (
        <div
          role="alert"
          className="glass-card rounded-2xl border-rose-300 bg-rose-100/80 px-4 py-3 text-sm text-rose-900"
        >
          {errorMsg}
        </div>
      )}

      {/* Main Layout: 10-Module Sidebar (4 cols) + Interactive Lesson Workspace (8 cols) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
        {/* Module List */}
        <aside className="glass-panel rounded-3xl p-4 lg:col-span-4">
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-700">
            Curriculum Modules
          </h3>
          <ol className="space-y-1.5">
            {modules.map((mod) => {
              const isSelected = mod.lesson_id === selectedLessonId;
              return (
                <li key={mod.lesson_id}>
                  <button
                    type="button"
                    onClick={() => setSelectedLessonId(mod.lesson_id)}
                    className={`flex w-full items-center justify-between gap-2.5 rounded-2xl border px-3 py-2.5 text-left transition cursor-pointer ${
                      isSelected
                        ? 'border-sky-400 bg-white/95 text-slate-900 shadow-sm'
                        : 'border-white/75 bg-white/55 text-slate-700 hover:bg-white/85'
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <span
                        className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg font-mono text-[11px] font-bold ${
                          mod.completed
                            ? 'bg-teal-500 text-white'
                            : isSelected
                            ? 'bg-sky-600 text-white'
                            : 'bg-sky-100 text-sky-800'
                        }`}
                      >
                        {mod.completed ? '✓' : String(mod.order).padStart(2, '0')}
                      </span>
                      <div className="min-w-0">
                        <div className="truncate text-xs font-bold">{mod.title}</div>
                        <div className="truncate text-[10px] text-slate-500">
                          {mod.subtitle}
                        </div>
                      </div>
                    </div>

                    <div className="flex shrink-0 items-center gap-1">
                      {mod.experiment_explored && (
                        <span
                          title="Interactive experiment explored"
                          className="rounded-md bg-sky-100 px-1.5 py-0.5 text-[10px] text-sky-800"
                        >
                          Lab
                        </span>
                      )}
                      {mod.completed && (
                        <span className="rounded-full border border-teal-300 bg-teal-100 px-2 py-0.5 text-[10px] font-semibold text-teal-800">
                          Done
                        </span>
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ol>
        </aside>

        {/* Active Lesson Workspace */}
        <main className="flex flex-col gap-5 lg:col-span-8">
          {loadingLesson || !lessonDetail ? (
            <div className="glass-panel rounded-3xl p-8 text-center text-sm text-slate-600">
              Loading interactive Qiskit lesson…
            </div>
          ) : (
            <>
              {/* Lesson Overview & Beginner Terminology */}
              <section className="glass-panel rounded-3xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded-full border border-sky-300 bg-sky-100/85 px-3 py-0.5 font-mono text-xs font-bold text-sky-900">
                    Lesson {lessonDetail.order} of 10
                  </span>
                  {lessonDetail.completed && (
                    <span className="rounded-full border border-teal-400 bg-teal-100/85 px-3 py-0.5 text-xs font-semibold text-teal-800">
                      ✓ Lesson Completed
                    </span>
                  )}
                </div>

                <div>
                  <h3 className="text-xl font-bold text-slate-900">{lessonDetail.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
                    {lessonDetail.short_explanation}
                  </p>
                </div>

                {/* Beginner-Friendly Key Terms */}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {lessonDetail.key_terms.map((item) => (
                    <div key={item.term} className="glass-card rounded-2xl p-3">
                      <div className="text-xs font-bold text-sky-800">{item.term}</div>
                      <div className="mt-0.5 text-[11px] leading-snug text-slate-600">
                        {item.meaning}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* Visual Demonstration + Interactive Experiment */}
              <section className="glass-panel rounded-3xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-sky-800">
                      Interactive Experiment &amp; Visual Demonstration
                    </h4>
                    <p className="text-xs text-slate-600">{lessonDetail.experiment_prompt}</p>
                  </div>

                  <button
                    type="button"
                    onClick={() => setShowExpHint((v) => !v)}
                    className="rounded-xl border border-amber-300 bg-amber-50/90 px-3 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100 cursor-pointer"
                  >
                    {showExpHint ? 'Hide Hint' : '💡 Interactive Hint'}
                  </button>
                </div>

                {showExpHint && (
                  <div className="rounded-2xl border border-amber-300 bg-amber-50/90 px-4 py-2.5 text-xs text-amber-950">
                    <strong>Hint:</strong> {lessonDetail.hint}
                  </div>
                )}

                {/* Experiment Action Buttons */}
                <div className="flex flex-wrap gap-2">
                  {lessonDetail.experiment_options.map((opt) => {
                    const isActive = experimentOutput?.option_id === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        disabled={runningExp}
                        onClick={() => handleRunOption(opt.id)}
                        className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition cursor-pointer disabled:opacity-50 ${
                          isActive
                            ? 'bg-gradient-to-r from-sky-500 to-cyan-500 border-sky-500 text-white shadow-sm'
                            : 'border-sky-200 bg-white/80 text-slate-800 hover:bg-white'
                        }`}
                      >
                        ▶ {opt.label}
                      </button>
                    );
                  })}
                </div>

                {/* Extra Lesson-Specific Interactive Controls */}
                {lessonDetail.lesson_id === 'quantum-noise' && (
                  <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-3 text-xs">
                    <div className="flex items-center gap-3 flex-1 min-w-[220px]">
                      <span className="font-semibold text-slate-700">
                        Try Custom Noise Strength:
                      </span>
                      <input
                        type="range"
                        min="0"
                        max="0.6"
                        step="0.05"
                        value={customNoiseProb}
                        onChange={(e) => setCustomNoiseProb(Number(e.target.value))}
                        className="flex-1 accent-rose-500 cursor-pointer"
                      />
                      <span className="font-mono font-bold text-rose-700">
                        {customNoiseProb.toFixed(2)}
                      </span>
                    </div>
                    <button
                      type="button"
                      disabled={runningExp}
                      onClick={() =>
                        handleRunOption('depol_mild', { noiseProbability: customNoiseProb })
                      }
                      className="rounded-xl border border-rose-300 bg-rose-100/85 px-3 py-1.5 text-xs font-semibold text-rose-900 hover:bg-rose-100 cursor-pointer"
                    >
                      Apply Noise ({customNoiseProb.toFixed(2)})
                    </button>
                  </div>
                )}

                {lessonDetail.lesson_id === 'quantum-measurement' && (
                  <div className="glass-card flex flex-wrap items-center gap-2 rounded-2xl p-3 text-xs">
                    <span className="font-semibold text-slate-700 mr-1">Try Custom Shots:</span>
                    {[1, 10, 100, 1000, 5000].map((s) => (
                      <button
                        key={s}
                        type="button"
                        disabled={runningExp}
                        onClick={() =>
                          handleRunOption(
                            experimentOutput?.option_id || 'few_shots',
                            { shots: s }
                          )
                        }
                        className="rounded-lg border border-sky-200 bg-white/85 px-2.5 py-1 font-mono text-xs font-semibold text-sky-900 hover:bg-white cursor-pointer"
                      >
                        {s} shots
                      </button>
                    ))}
                  </div>
                )}

                {/* Live Qiskit Simulation Output */}
                {sim && (
                  <div className="space-y-4">
                    {/* Takeaway Note */}
                    <div className="rounded-2xl border border-sky-300 bg-sky-100/75 px-4 py-3 text-xs leading-relaxed text-sky-950">
                      <strong>What Just Happened:</strong> {experimentOutput.takeaway}
                    </div>

                    <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
                      {/* Left: Circuit + Per-Qubit Bloch */}
                      <div className="space-y-3 md:col-span-6">
                        <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-600">
                          <span>Live Qiskit Circuit</span>
                          <span className="font-mono">Depth: {sim.circuit.total_depth}</span>
                        </div>
                        <MiniCircuitVisual circuit={sim.circuit} />

                        <div className="grid grid-cols-1 gap-2">
                          {(sim.qubit_bloch_states || []).map((qb) => (
                            <div
                              key={qb.qubit_index}
                              className="glass-card rounded-xl px-3 py-2 font-mono text-[11px]"
                            >
                              <div className="flex items-center justify-between font-semibold text-slate-900">
                                <span>{qb.qubit_label}</span>
                                <span className="text-sky-700">{qb.state_label}</span>
                              </div>
                              <div className="mt-0.5 text-slate-600">
                                ⟨X⟩={qb.coordinates.x.toFixed(2)}, ⟨Y⟩={qb.coordinates.y.toFixed(2)}, ⟨Z⟩=
                                {qb.coordinates.z.toFixed(2)} · Purity {qb.purity.toFixed(3)}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Right: Probability Histogram & Purity/Fidelity */}
                      <div className="space-y-3 md:col-span-6">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                          <span className="font-semibold uppercase tracking-wider text-slate-600">
                            Outcomes ({sim.measurement.basis}-Basis · {sim.measurement.shots} shots)
                          </span>
                          <span className="font-mono font-semibold text-teal-800">
                            Purity {sim.final_state.purity.toFixed(3)}
                            {sim.noise_summary
                              ? ` · Fidelity ${sim.noise_summary.state_fidelity.toFixed(3)}`
                              : ''}
                          </span>
                        </div>

                        <div className="glass-card max-h-56 space-y-2 overflow-y-auto rounded-2xl p-3">
                          {outcomes.map((o) => (
                            <div key={o.binary} className="space-y-1 font-mono text-xs">
                              <div className="flex items-center justify-between">
                                <span className="font-bold text-slate-900">{o.ket}</span>
                                <span className="text-[11px] text-slate-700">
                                  Theo{' '}
                                  <strong className="text-sky-700">
                                    {(o.theoretical_probability * 100).toFixed(0)}%
                                  </strong>{' '}
                                  · Obs{' '}
                                  <strong className="text-teal-700">
                                    {o.observed_count}/{sim.measurement.shots}
                                  </strong>
                                </span>
                              </div>
                              <div className="h-1.5 w-full overflow-hidden rounded-full bg-sky-100">
                                <div
                                  className="h-full rounded-full bg-sky-500"
                                  style={{
                                    width: `${Math.max(
                                      (o.theoretical_probability / maxProbScale) * 100,
                                      o.theoretical_probability > 0 ? 2 : 0
                                    )}%`,
                                  }}
                                />
                              </div>
                              <div className="h-1.5 w-full overflow-hidden rounded-full bg-teal-100">
                                <div
                                  className="h-full rounded-full bg-teal-500"
                                  style={{
                                    width: `${Math.max(
                                      (o.observed_frequency / maxProbScale) * 100,
                                      o.observed_count > 0 ? 2 : 0
                                    )}%`,
                                  }}
                                />
                              </div>
                            </div>
                          ))}
                        </div>

                        {/* Active basis amplitudes */}
                        <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                          {(sim.final_state.basis_states || [])
                            .filter((b) => b.probability > 1e-12)
                            .slice(0, 8)
                            .map((b) => (
                              <span
                                key={b.index}
                                className="rounded-lg border border-sky-200 bg-white/80 px-2 py-0.5 text-slate-800"
                              >
                                <strong className="text-sky-800">{b.ket}</strong>:{' '}
                                {b.amplitude_real !== null
                                  ? `${b.amplitude_real.toFixed(2)}${
                                      b.amplitude_imag >= 0 ? '+' : '−'
                                    }${Math.abs(b.amplitude_imag).toFixed(2)}i`
                                  : `${(b.probability * 100).toFixed(1)}%`}
                              </span>
                            ))}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </section>

              {/* Practical Example */}
              <section className="glass-panel rounded-3xl border-indigo-200/80 bg-indigo-50/70 p-4 sm:p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-indigo-800">
                  Practical Example · In Quantum Tic-Tac-Toe
                </div>
                <p className="mt-1 text-xs sm:text-sm leading-relaxed text-slate-700">
                  {lessonDetail.practical_example}
                </p>
              </section>

              {/* Knowledge-Check Question */}
              <section className="glass-panel rounded-3xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Knowledge Check
                  </h4>
                  <button
                    type="button"
                    onClick={() => setShowQuizHint((v) => !v)}
                    className="rounded-xl border border-amber-300 bg-amber-50/90 px-2.5 py-1 text-[11px] font-semibold text-amber-900 hover:bg-amber-100 cursor-pointer"
                  >
                    {showQuizHint ? 'Hide Quiz Hint' : '💡 Quiz Hint'}
                  </button>
                </div>

                {showQuizHint && (
                  <div className="rounded-xl border border-amber-300 bg-amber-50/90 px-3 py-2 text-xs text-amber-950">
                    <strong>Hint:</strong> {lessonDetail.quiz.hint}
                  </div>
                )}

                <p className="text-sm font-bold text-slate-900">{lessonDetail.quiz.question}</p>

                <div className="space-y-2">
                  {lessonDetail.quiz.options.map((optText, idx) => {
                    const isPicked = selectedAnswer === idx;
                    const isCorrectOpt =
                      quizFeedback && quizFeedback.correct_index === idx;
                    const isWrongPicked =
                      quizFeedback && isPicked && !quizFeedback.correct;

                    return (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => setSelectedAnswer(idx)}
                        className={`flex w-full items-center gap-3 rounded-2xl border px-4 py-2.5 text-left text-xs sm:text-sm transition cursor-pointer ${
                          isCorrectOpt
                            ? 'border-teal-500 bg-teal-100/85 text-teal-950 font-semibold'
                            : isWrongPicked
                            ? 'border-rose-400 bg-rose-100/85 text-rose-950'
                            : isPicked
                            ? 'border-sky-500 bg-sky-100/90 text-sky-950 font-semibold'
                            : 'border-sky-200/80 bg-white/75 text-slate-800 hover:bg-white'
                        }`}
                      >
                        <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg border border-sky-200 bg-white font-mono text-xs font-bold text-sky-800">
                          {String.fromCharCode(65 + idx)}
                        </span>
                        <span>{optText}</span>
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <button
                    type="button"
                    onClick={handleCheckQuiz}
                    disabled={selectedAnswer === null}
                    className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-5 py-2 text-xs font-bold text-white shadow-md shadow-sky-500/20 hover:brightness-105 disabled:opacity-45 cursor-pointer"
                  >
                    Check Answer
                  </button>

                  {quizFeedback && (
                    <span
                      className={`text-xs font-bold ${
                        quizFeedback.correct ? 'text-teal-700' : 'text-rose-700'
                      }`}
                    >
                      {quizFeedback.correct
                        ? '✓ Correct! Lesson marked complete.'
                        : '✕ Not quite — review the explanation below and try again.'}
                    </span>
                  )}
                </div>

                {quizFeedback?.explanation && (
                  <div
                    className={`rounded-2xl border p-3.5 text-xs leading-relaxed ${
                      quizFeedback.correct
                        ? 'border-teal-300 bg-teal-50/85 text-teal-950'
                        : 'border-amber-300 bg-amber-50/85 text-amber-950'
                    }`}
                  >
                    <strong>Explanation:</strong> {quizFeedback.explanation}
                  </div>
                )}
              </section>

              {/* Bottom Previous / Next Lesson Bar */}
              <div className="flex items-center justify-between gap-3">
                <button
                  type="button"
                  disabled={!prevLesson}
                  onClick={() => prevLesson && setSelectedLessonId(prevLesson.lesson_id)}
                  className="rounded-xl border border-sky-200 bg-white/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-white disabled:opacity-40 cursor-pointer"
                >
                  ← {prevLesson ? prevLesson.title : 'Start'}
                </button>
                <button
                  type="button"
                  disabled={!nextLesson}
                  onClick={() => nextLesson && setSelectedLessonId(nextLesson.lesson_id)}
                  className="rounded-xl bg-gradient-to-r from-sky-500 to-cyan-500 px-4 py-2 text-xs font-bold text-white shadow-sm hover:brightness-105 disabled:opacity-40 cursor-pointer"
                >
                  {nextLesson ? `Next: ${nextLesson.title} →` : 'All 10 Lessons Explored'}
                </button>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
