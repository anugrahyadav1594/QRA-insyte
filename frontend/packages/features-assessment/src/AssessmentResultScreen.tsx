import React from 'react';
import type { AssessmentResultViewModel } from './types';

export interface AssessmentResultScreenProps {
  readonly result: AssessmentResultViewModel;
  readonly onRetryAssessment: () => void;
  readonly onBackToProfile?: () => void;
}

export function AssessmentResultScreen({
  result,
  onRetryAssessment,
  onBackToProfile,
}: AssessmentResultScreenProps) {
  const criticalItems = [
    {
      key: 'risk_budget_correct',
      label: 'Risk Budget',
      passed: result.critical_flags.risk_budget_correct,
      explanation: result.critical_flags.explanations?.risk_budget ?? null,
    },
    {
      key: 'risk_per_unit_correct',
      label: 'Risk Per Unit',
      passed: result.critical_flags.risk_per_unit_correct,
      explanation: result.critical_flags.explanations?.risk_per_unit ?? null,
    },
    {
      key: 'max_position_size_correct',
      label: 'Max Position Size',
      passed: result.critical_flags.max_position_size_correct,
      explanation: result.critical_flags.explanations?.max_position_size ?? null,
    },
  ];

  return (
    <section
      aria-label="Assessment Result"
      className="space-y-6 rounded-xl border border-slate-300 bg-white p-5 text-slate-900 shadow-sm sm:p-6"
    >
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Attempt {result.attempt_id} • Rubric {result.rubric_version}
          </p>
          <h1 className="text-2xl font-bold">Assessment Result</h1>
        </div>
      </header>

      {/* Score and graduation shown as separate items; zero arithmetic */}
      <dl className="grid grid-cols-2 gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-5">
        <div>
          <dt className="text-xs text-slate-700">Score</dt>
          <dd data-testid="result-score" className="text-lg font-bold">
            {result.score}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Graduation State</dt>
          <dd data-testid="result-graduated" className="flex items-center gap-1 font-bold">
            <span aria-hidden="true">{result.graduated ? '✓' : '✕'}</span>
            <span>{result.graduated ? 'Graduated' : 'Not Graduated'}</span>
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">XP Delta</dt>
          <dd data-testid="result-xp-delta" className="font-semibold">
            {result.xp_delta}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">XP Balance</dt>
          <dd data-testid="result-xp-balance" className="font-semibold">
            {result.xp_balance}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Best Score</dt>
          <dd data-testid="result-best-score" className="font-semibold">
            {result.best_score}
          </dd>
        </div>
      </dl>

      {/* Critical checks; explanations render ONLY when attempt_complete is true */}
      <div className="space-y-2">
        <h2 className="text-base font-semibold">Critical Checks</h2>
        <ul className="space-y-2">
          {criticalItems.map((item) => (
            <li
              key={item.key}
              className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm"
            >
              <div className="flex items-center justify-between gap-2 font-semibold">
                <span>{item.label}</span>
                <span className="inline-flex items-center gap-1">
                  <span aria-hidden="true">{item.passed ? '✓' : '✕'}</span>
                  <span>{item.passed ? 'Passed' : 'Failed'}</span>
                </span>
              </div>
              {result.attempt_complete && !item.passed && item.explanation ? (
                <p className="mt-1 text-xs text-slate-800">{item.explanation}</p>
              ) : null}
            </li>
          ))}
        </ul>
      </div>

      {/* Skill scores */}
      <div className="space-y-2">
        <h2 className="text-base font-semibold">Skill Breakdown</h2>
        <ul className="grid gap-2 sm:grid-cols-3">
          {result.skill_scores.map((s) => (
            <li key={s.skill} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div className="font-semibold">{s.skill}</div>
              <div className="text-xs text-slate-700">
                {s.score} / {s.max_score}
              </div>
            </li>
          ))}
        </ul>
      </div>

      {/* Question results */}
      <div className="space-y-2">
        <h2 className="text-base font-semibold">Question Results</h2>
        <ul className="space-y-2">
          {result.question_results.map((q) => (
            <li
              key={q.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
            >
              <span className="font-semibold">{q.id}</span>
              <span>
                {q.awarded} / {q.max} ({q.correctness})
              </span>
              <span className="text-slate-700">Code: {q.reason_code}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Feedback */}
      <div className="space-y-2">
        <h2 className="text-base font-semibold">Feedback</h2>
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-800">
          {result.feedback.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      </div>

      <footer className="flex flex-wrap items-center gap-3 pb-[env(safe-area-inset-bottom)]">
        <button
          type="button"
          onClick={onRetryAssessment}
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
        >
          Retry Assessment
        </button>
        {onBackToProfile ? (
          <button
            type="button"
            onClick={onBackToProfile}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-400 bg-white px-4 py-2.5 text-sm font-semibold text-slate-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 motion-reduce:transition-none"
          >
            View Profile
          </button>
        ) : null}
      </footer>
    </section>
  );
}
