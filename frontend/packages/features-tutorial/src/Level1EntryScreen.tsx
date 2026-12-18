import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  canEnterAssessment,
  parseProgressionState,
  QUERY_KEYS,
  type InsyteApiAdapter,
  type ProgressionState,
} from '@insyte/api-client';
import {
  EmptyState,
  ErrorState,
  IconBolt,
  IconCheck,
  IconCircle,
  IconLock,
  IconPlay,
  IconStar,
  IconTarget,
  LoadingState,
  UnavailableState,
} from '@insyte/ui';
import {
  LEVEL_1_ESTIMATE,
  LEVEL_1_OBJECTIVE_COPY,
  LEVEL_1_STAGES,
  PROGRESSION_STATE_META,
} from './constants';

const PROGRESSION_STATE_ICONS: Record<
  ProgressionState,
  React.ComponentType<{ className?: string }>
> = {
  not_started: IconCircle,
  tutorial_in_progress: IconPlay,
  tutorial_completed: IconCheck,
  assessment_available: IconTarget,
  assessment_in_progress: IconPlay,
  graduated: IconStar,
};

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

  const completedSet = new Set(data.completedStages ?? []);

  return (
    <section
      aria-label="Level 1 — Chart Foundations Entry"
      className="space-y-6 break-words [overflow-wrap:anywhere] rounded-3xl border-2 border-b-4 border-slate-200 bg-white p-5 text-slate-900 sm:p-7"
    >
      {/* Duolingo-style Unit Banner */}
      <header className="flex flex-col gap-4 rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] p-5 text-white sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0 space-y-1.5">
          <p className="text-xs font-extrabold uppercase tracking-wider text-white">
            Educational Simulation • Level 1
          </p>
          <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
            Level 1 — Chart Foundations
          </h1>
          <p className="text-sm text-white">
            {data.learningObjective ?? LEVEL_1_OBJECTIVE_COPY}
          </p>
        </div>

        <div className="flex flex-col items-start gap-2 sm:items-end">
          <span
            role="status"
            aria-label={`Current progression state: ${meta.label}`}
            className="inline-flex items-center gap-1.5 rounded-xl border-2 border-emerald-200 bg-white px-3.5 py-1.5 text-xs font-extrabold text-slate-900"
          >
            {React.createElement(PROGRESSION_STATE_ICONS[parsed.state], {
              className: 'h-3.5 w-3.5 shrink-0',
            })}
            <span>{meta.label}</span>
          </span>
          <p className="text-xs font-bold text-white">
            Estimated time: {LEVEL_1_ESTIMATE} (no timer)
          </p>
        </div>
      </header>

      {/* Stat Pills */}
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-slate-700">Tutorial Progress</dt>
          <dd className="mt-1 text-base font-extrabold text-slate-900">
            {data.completedStagesCount} / {data.totalStages} stages
          </dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-amber-300 bg-amber-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-amber-950">XP Balance</dt>
          <dd className="mt-1 inline-flex items-center gap-1 text-base font-extrabold text-amber-950">
            <IconBolt className="h-4 w-4 shrink-0" />
            <span>{data.xpBalance}</span>
          </dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-sky-300 bg-sky-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-sky-950">Best Score</dt>
          <dd className="mt-1 text-base font-extrabold text-sky-950">
            {data.bestScore ?? '—'}
          </dd>
        </div>
        <div className="rounded-2xl border-2 border-b-4 border-slate-200 bg-slate-50 p-3.5">
          <dt className="text-xs font-bold uppercase text-slate-700">Assessment</dt>
          <dd className="mt-1 inline-flex items-center gap-1.5 text-base font-extrabold text-slate-900">
            {assessmentUnlocked ? (
              <IconCheck className="h-4 w-4 shrink-0 text-emerald-700" />
            ) : (
              <IconLock className="h-4 w-4 shrink-0 text-slate-700" />
            )}
            <span>{assessmentUnlocked ? 'Unlocked (Eligible)' : 'Locked'}</span>
          </dd>
        </div>
      </dl>

      {/* Duolingo-style Learning Path */}
      <div className="space-y-3">
        <h2 className="text-base font-extrabold tracking-tight text-slate-900">
          Six-Stage Learning Path
        </h2>
        <ol className="relative space-y-3">
          {LEVEL_1_STAGES.map((stage, idx) => {
            const backendStage = data.stages?.find((s) => s.number === stage.number);
            const isCompleted =
              backendStage?.status === 'completed' ||
              completedSet.has(stage.number) ||
              stage.number <= data.completedStagesCount;
            const isCurrent =
              backendStage?.status === 'current' ||
              (!isCompleted && data.currentStage === stage.number);

            return (
              <li
                key={stage.number}
                className={`flex items-start gap-3.5 rounded-2xl border-2 border-b-4 p-4 transition-colors ${
                  isCompleted
                    ? 'border-emerald-300 bg-emerald-50/70'
                    : isCurrent
                      ? 'border-sky-400 bg-sky-50/70'
                      : 'border-slate-200 bg-slate-50'
                }`}
              >
                <div
                  aria-hidden="true"
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-2 border-b-4 text-sm font-black ${
                    isCompleted
                      ? 'border-[#14532d] bg-[#15803d] text-white'
                      : isCurrent
                        ? 'border-[#075985] bg-[#0369a1] text-white'
                        : 'border-slate-300 bg-white text-slate-700'
                  }`}
                >
                  {isCompleted ? <IconCheck className="h-5 w-5" /> : idx + 1}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-extrabold uppercase tracking-wide text-slate-700">
                      Stage {stage.number}
                    </span>
                    <span className="text-xs font-bold text-slate-700">
                      {isCompleted ? 'Completed' : isCurrent ? 'Up Next' : 'Upcoming'}
                    </span>
                  </div>
                  <h3 className="mt-0.5 text-sm font-extrabold text-slate-900">{stage.title}</h3>
                  <p className="mt-0.5 text-xs text-slate-700">
                    {backendStage?.objective ?? stage.placeholderSummary}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      </div>

      {/* Primary Tactile Actions */}
      <footer className="flex flex-wrap items-center gap-3 pb-[env(safe-area-inset-bottom)]">
        <button
          type="button"
          onClick={onStartOrResumeTutorial}
          className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-6 py-3 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#166534] active:translate-y-[1px] active:border-b-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none motion-reduce:active:translate-y-0"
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
            className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-slate-300 bg-white px-5 py-3 text-sm font-extrabold text-slate-900 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            Tutorial Complete Summary
          </button>
        ) : null}

        {assessmentUnlocked && onOpenAssessment ? (
          <button
            type="button"
            onClick={onOpenAssessment}
            className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center gap-1.5 rounded-2xl border-2 border-b-4 border-[#075985] bg-[#0369a1] px-5 py-3 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#075985] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            <IconCheck className="h-4 w-4 shrink-0" />
            <span>Enter Assessment</span>
          </button>
        ) : null}
      </footer>
    </section>
  );
}
