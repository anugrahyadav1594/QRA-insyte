import React from 'react';
import type { AssessmentEntryViewModel } from './types';

export interface AssessmentEntryScreenProps {
  readonly model: AssessmentEntryViewModel;
  readonly pending?: boolean;
  readonly onStartAssessment: () => void;
  readonly onBackToTutorial: () => void;
}

export function AssessmentEntryScreen({
  model,
  pending = false,
  onStartAssessment,
  onBackToTutorial,
}: AssessmentEntryScreenProps) {
  return (
    <section
      aria-label="Level 1 Assessment Entry"
      className="space-y-5 rounded-xl border border-slate-300 bg-white p-5 text-slate-900 shadow-sm sm:p-6"
    >
      <header className="space-y-1 border-b border-slate-200 pb-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
          Level 1 Practical Assessment
        </p>
        <h1 className="text-2xl font-bold">Chart Foundations Assessment</h1>
        <p className="text-sm text-slate-700">
          [PLACEHOLDER-COPY: assessment entry introduction]
        </p>
      </header>

      <dl className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="text-xs text-slate-700">Format</dt>
          <dd className="font-semibold">3 Cases</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Total Marks</dt>
          <dd className="font-semibold">100 marks</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Pass Mark</dt>
          <dd className="font-semibold">80 marks</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Hints Allowed</dt>
          <dd className="font-semibold">3 hints per attempt</dd>
        </div>
      </dl>

      <p className="text-sm text-slate-800">
        Retrying an assessment starts a new attempt and restarts all three cases.
      </p>

      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-2 rounded-lg border border-slate-300 bg-slate-50 p-4 text-sm font-semibold text-slate-900"
      >
        <span aria-hidden="true">{model.unlocked ? '✓' : '🔒'}</span>
        <span>
          {model.statusMessage ??
            (model.unlocked
              ? 'Unlocked: You are eligible to start an assessment attempt.'
              : 'Locked: Complete all six tutorial stages to unlock the assessment.')}
        </span>
      </div>

      <footer className="flex flex-wrap items-center gap-3 pb-[env(safe-area-inset-bottom)]">
        <button
          type="button"
          onClick={onBackToTutorial}
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-400 bg-white px-4 py-2.5 text-sm font-semibold text-slate-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 motion-reduce:transition-none"
        >
          Back to Tutorial
        </button>

        <button
          type="button"
          disabled={!model.unlocked || pending}
          aria-busy={pending}
          onClick={onStartAssessment}
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none"
        >
          {pending ? 'Starting…' : 'Start Assessment'}
        </button>
      </footer>
    </section>
  );
}
