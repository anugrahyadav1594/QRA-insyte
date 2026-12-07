'use client';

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
  LoadingState,
  UnavailableState,
} from '@insyte/ui';

const STATE_LABELS: Record<ProgressionState, string> = {
  not_started: 'Not Started',
  tutorial_in_progress: 'Tutorial In Progress',
  tutorial_completed: 'Tutorial Completed',
  assessment_available: 'Assessment Available',
  assessment_in_progress: 'Assessment In Progress',
  graduated: 'Graduated',
};

export function ProgressionGate({ adapter }: { adapter: InsyteApiAdapter }) {
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: QUERY_KEYS.progression,
    queryFn: () => adapter.getProgression(),
  });

  if (isLoading) {
    return <LoadingState label="Loading progression state…" />;
  }

  if (isError) {
    return (
      <ErrorState
        message={error instanceof Error ? error.message : 'Failed to load progression state.'}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }

  if (!data) {
    return <EmptyState title="No progression data" description="Server returned an empty state." />;
  }

  const parsed = parseProgressionState(data.state);
  if (parsed.status === 'unknown') {
    return (
      <UnavailableState
        message={`Unrecognized progression state "${String(parsed.raw)}". Access remains locked.`}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }

  const assessmentUnlocked = canEnterAssessment(data);

  return (
    <section
      aria-label="Level 1 Progression Foundation"
      className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 text-slate-900 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-semibold">Insyte — Level 1 Foundation</h1>
        <span className="inline-flex items-center rounded border border-slate-300 bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
          State: {STATE_LABELS[parsed.state]}
        </span>
      </div>

      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-slate-700">Tutorial Progress</dt>
          <dd className="font-medium">
            {data.completedStagesCount} / {data.totalStages} stages
          </dd>
        </div>
        <div>
          <dt className="text-slate-700">XP Balance</dt>
          <dd className="font-medium">{data.xpBalance}</dd>
        </div>
        <div>
          <dt className="text-slate-700">Best Score</dt>
          <dd className="font-medium">{data.bestScore ?? '—'}</dd>
        </div>
        <div>
          <dt className="text-slate-700">Assessment Gate</dt>
          <dd className="inline-flex items-center gap-1 font-medium">
            <span aria-hidden="true">{assessmentUnlocked ? '✓' : '🔒'}</span>
            <span>{assessmentUnlocked ? 'Unlocked (Eligible)' : 'Locked (Not eligible)'}</span>
          </dd>
        </div>
      </dl>
    </section>
  );
}
