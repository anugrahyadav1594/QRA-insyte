import React from 'react';
import { IconCheck, IconLock } from '@insyte/ui';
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
      className="space-y-6 rounded-3xl border-2 border-b-4 border-slate-200 bg-white p-5 text-slate-900 sm:p-7"
    >
      <header className="space-y-1.5 rounded-2xl border-2 border-b-4 border-[#075985] bg-[#0369a1] p-5 text-white">
        <p className="text-xs font-extrabold uppercase tracking-wider text-white">
          Level 1 Practical Assessment
        </p>
        <h1 className="text-2xl font-extrabold sm:text-3xl">Chart Foundations Assessment</h1>
        <p className="text-sm text-white">
          [PLACEHOLDER-COPY: assessment entry introduction]
        </p>
      </header>

      <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-slate-700">Format</dt>
          <dd className="mt-1 text-base font-extrabold">3 Cases</dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-slate-700">Total Marks</dt>
          <dd className="mt-1 text-base font-extrabold">100 marks</dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-emerald-300 bg-emerald-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-emerald-950">Pass Mark</dt>
          <dd className="mt-1 text-base font-extrabold text-emerald-950">80 marks</dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-amber-300 bg-amber-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-amber-950">Hints Allowed</dt>
          <dd className="mt-1 text-base font-extrabold text-amber-950">3 hints per attempt</dd>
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
        {model.unlocked ? (
          <IconCheck className="h-4 w-4 shrink-0 text-emerald-700" />
        ) : (
          <IconLock className="h-4 w-4 shrink-0 text-slate-700" />
        )}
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
          className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-slate-300 bg-white px-5 py-3 text-sm font-extrabold text-slate-900 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 motion-reduce:transition-none"
        >
          Back to Tutorial
        </button>

        <button
          type="button"
          disabled={!model.unlocked || pending}
          aria-busy={pending}
          onClick={onStartAssessment}
          className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-6 py-3 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#166534] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none"
        >
          {pending ? 'Starting…' : 'Start Assessment'}
        </button>
      </footer>
    </section>
  );
}
