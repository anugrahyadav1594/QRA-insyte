import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  canEnterAssessment,
  parseProgressionState,
  QUERY_KEYS,
  type InsyteApiAdapter,
} from '@insyte/api-client';
import { EmptyState, ErrorState, LoadingState, UnavailableState } from '@insyte/ui';
import {
  LEVEL_1_ESTIMATE,
  LEVEL_1_OBJECTIVE_COPY,
  LEVEL_1_STAGES,
  PROGRESSION_STATE_META,
} from './constants';

export interface Level1EntryScreenProps {
  adapter: InsyteApiAdapter;
  onStartOrResumeTutorial: () => void;
  onOpenTutorialComplete: () => void;
  onOpenAssessment?: () => void;
}

export function Level1EntryScreen({
  adapter,
  onStartOrResumeTutorial,
  onOpenTutorialComplete,
  onOpenAssessment,
}: Level1EntryScreenProps) {
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: QUERY_KEYS.progression,
    queryFn: () => adapter.getProgression(),
  });

  if (isLoading) {
    return <LoadingState label="Loading Level 1 entry state…" />;
  }

  if (isError) {
    return (
      <ErrorState
        message={error instanceof Error ? error.message : 'Unable to load Level 1 state.'}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }

  if (!data) {
    return (
      <EmptyState
        title="No Level 1 data"
        description="The server returned an empty progression response."
      />
    );
  }

  const parsed = parseProgressionState(data.state);
  if (parsed.status === 'unknown') {
    return (
      <UnavailableState
        message={`Unrecognized progression state "${String(parsed.raw)}". Level 1 actions remain locked.`}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }

  const meta = PROGRESSION_STATE_META[parsed.state];
  const assessmentUnlocked = canEnterAssessment(data);
  const primaryLabel =
    parsed.state === 'not_started'
      ? 'Start Tutorial'
      : parsed.state === 'tutorial_in_progress'
        ? 'Resume Tutorial'
        : 'Review Tutorial';

  return (
    <section
      aria-label="Level 1 — Chart Foundations Entry"
      className="space-y-6 rounded-xl border border-slate-200 bg-white p-5 text-slate-900 shadow-sm sm:p-6"
    >
      <header className="flex flex-col gap-3 border-b border-slate-200 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Educational Simulation • Level 1
          </p>
          <h1 className="text-2xl font-bold tracking-tight">Level 1 — Chart Foundations</h1>
          <p className="text-sm text-slate-700">{LEVEL_1_OBJECTIVE_COPY}</p>
        </div>

        <div className="flex flex-col items-start gap-2 sm:items-end">
          <span
            role="status"
            aria-label={`Current progression state: ${meta.label}`}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-400 bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-900"
          >
            <span aria-hidden="true">{meta.icon}</span>
            <span>{meta.label}</span>
          </span>
          <p className="text-xs font-medium text-slate-700">
            Estimated time: {LEVEL_1_ESTIMATE} (no timer)
          </p>
        </div>
      </header>

      <div className="space-y-3">
        <h2 className="text-base font-semibold">Six-Stage Outline</h2>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {LEVEL_1_STAGES.map((stage) => (
            <li
              key={stage.number}
              className="rounded-lg border border-slate-200 bg-slate-50 p-3.5"
            >
              <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                <span>Stage {stage.number}</span>
              </div>
              <h3 className="mt-1 text-sm font-semibold text-slate-900">{stage.title}</h3>
              <p className="mt-1 text-xs text-slate-700">{stage.placeholderSummary}</p>
            </li>
          ))}
        </ol>
      </div>

      <dl className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-slate-700">Tutorial Progress</dt>
          <dd className="font-semibold">
            {data.completedStagesCount} / {data.totalStages} stages
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">XP Balance</dt>
          <dd className="font-semibold">{data.xpBalance}</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Best Score</dt>
          <dd className="font-semibold">{data.bestScore ?? '—'}</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-700">Assessment</dt>
          <dd className="inline-flex items-center gap-1 font-semibold">
            <span aria-hidden="true">{assessmentUnlocked ? '✓' : '🔒'}</span>
            <span>{assessmentUnlocked ? 'Unlocked (Eligible)' : 'Locked'}</span>
          </dd>
        </div>
      </dl>

      <footer className="flex flex-wrap items-center gap-3 pb-[env(safe-area-inset-bottom)]">
        <button
          type="button"
          onClick={onStartOrResumeTutorial}
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:ring-offset-2 motion-reduce:transition-none"
        >
          {primaryLabel}
        </button>

        {parsed.state === 'tutorial_completed' ||
        parsed.state === 'assessment_available' ||
        parsed.state === 'assessment_in_progress' ||
        parsed.state === 'graduated' ? (
          <button
            type="button"
            onClick={onOpenTutorialComplete}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            Tutorial Complete Summary
          </button>
        ) : null}

        {assessmentUnlocked && onOpenAssessment ? (
          <button
            type="button"
            onClick={onOpenAssessment}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center gap-1.5 rounded-md border border-emerald-800 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-950 transition-colors hover:bg-emerald-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            <span aria-hidden="true">✓</span>
            <span>Enter Assessment</span>
          </button>
        ) : null}
      </footer>
    </section>
  );
}
