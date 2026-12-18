import React from 'react';
import type { AssessmentCaseViewModel } from './types';

export interface AssessmentCaseScreenProps {
  readonly model: AssessmentCaseViewModel;
  readonly chartSlot: React.ReactNode;
  readonly answerSlot?: React.ReactNode;
  readonly onRequestHint: () => void;
  readonly onSubmitCase: () => void;
}

export function AssessmentCaseScreen({
  model,
  chartSlot,
  answerSlot,
  onRequestHint,
  onSubmitCase,
}: AssessmentCaseScreenProps) {
  return (
    <section
      aria-label={`Assessment Case ${model.caseNumber} of ${model.totalCases}`}
      className="space-y-4 pb-24 lg:pb-6"
    >
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-b-4 border-slate-200 bg-white px-4 py-3 text-slate-900">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-wide text-slate-700">
            Attempt {model.attemptId}
          </p>
          <h1 className="text-lg font-extrabold">
            Case {model.caseNumber} of {model.totalCases}
          </h1>
        </div>
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border-2 border-amber-400 bg-amber-50 px-3.5 py-1.5 text-xs font-extrabold text-amber-950"
        >
          Hints remaining: {model.hintsRemaining}
        </div>
      </header>

      <div className="flex flex-col gap-4 lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
        <div
          data-testid="assessment-chart-slot"
          role="region"
          aria-label="Permitted candles chart region"
          className="rounded-2xl border-2 border-b-4 border-slate-200 bg-white p-4"
        >
          {chartSlot}
        </div>

        <div className="space-y-4 rounded-2xl border-2 border-b-4 border-slate-200 bg-white p-4 text-slate-900">
          <div className="space-y-1">
            <h2 className="text-sm font-bold uppercase text-slate-700">Active Question</h2>
            <p className="text-sm text-slate-900">{model.questionPrompt}</p>
          </div>

          {answerSlot ? <div className="space-y-2">{answerSlot}</div> : null}

          <div className="space-y-2">
            <button
              type="button"
              disabled={model.pending}
              aria-busy={model.pending}
              onClick={onRequestHint}
              className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-400 bg-white px-4 py-2 text-sm font-semibold text-slate-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none"
            >
              {model.pending ? 'Requesting Hint…' : `Use Hint (${model.hintsRemaining} remaining)`}
            </button>

            {model.activeHintText ? (
              <div
                role="status"
                aria-live="polite"
                className="rounded-md border border-sky-400 bg-sky-50 p-3 text-xs text-sky-950"
              >
                <span className="font-semibold">Hint: </span>
                {model.activeHintText}
              </div>
            ) : null}
          </div>

          {model.validationError ? (
            <p role="alert" className="text-xs font-semibold text-red-900">
              {model.validationError}
            </p>
          ) : null}
        </div>
      </div>

      <div
        data-testid="assessment-sticky-action-bar"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-300 bg-white/95 px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur-sm lg:static lg:border-t-0 lg:bg-transparent lg:p-0"
      >
        <div className="mx-auto max-w-6xl">
          <button
            type="button"
            disabled={model.pending}
            aria-busy={model.pending}
            onClick={onSubmitCase}
            className="inline-flex min-h-[48px] min-w-[44px] w-full items-center justify-center rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-6 py-3 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#166534] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none lg:w-auto"
          >
            {model.pending ? 'Submitting…' : 'Submit Case Answer'}
          </button>
        </div>
      </div>
    </section>
  );
}
