import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  canEnterAssessment,
  parseProgressionState,
  QUERY_KEYS,
  type InsyteApiAdapter,
} from '@insyte/api-client';
import { EmptyState, ErrorState, LoadingState, UnavailableState } from '@insyte/ui';

export interface TutorialCompleteScreenProps {
  adapter: InsyteApiAdapter;
  onBackToEntry: () => void;
  onEnterAssessment?: () => void;
}

export function TutorialCompleteScreen({
  adapter,
  onBackToEntry,
  onEnterAssessment,
}: TutorialCompleteScreenProps) {
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: QUERY_KEYS.progression,
    queryFn: () => adapter.getProgression(),
  });

  if (isLoading) {
    return <LoadingState label="Verifying tutorial completion…" />;
  }

  if (isError) {
    return (
      <ErrorState
        message={error instanceof Error ? error.message : 'Unable to verify completion.'}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }

  if (!data) {
    return (
      <EmptyState
        title="No completion data"
        description="The server returned an empty progression response."
      />
    );
  }

  const parsed = parseProgressionState(data.state);
  if (parsed.status === 'unknown') {
    return (
      <UnavailableState
        message={`Unrecognized progression state "${String(parsed.raw)}". Assessment remains locked.`}
        onRetry={() => void refetch()}
        retryDisabled={isFetching}
      />
    );
  }

  const assessmentUnlocked = canEnterAssessment(data);

  return (
    <section
      aria-label="Tutorial Complete"
      className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 text-slate-900 shadow-sm"
    >
      <header className="space-y-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
          Level 1 Tutorial
        </p>
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          {assessmentUnlocked ? (
            <>
              <span aria-hidden="true">✓</span>
              <span>Tutorial Complete</span>
            </>
          ) : (
            <span>Tutorial Status</span>
          )}
        </h1>
        <p className="text-sm text-slate-700">
          [PLACEHOLDER-COPY: tutorial completion summary]
        </p>
      </header>

      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-2 rounded-lg border border-slate-300 bg-slate-50 p-4 text-sm font-medium text-slate-900"
      >
        <span aria-hidden="true">{assessmentUnlocked ? '✓' : '🔒'}</span>
        <span>
          {assessmentUnlocked
            ? 'Assessment is unlocked by the server.'
            : 'Assessment remains locked until the server confirms eligibility.'}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-3 pb-[env(safe-area-inset-bottom)]">
        <button
          type="button"
          onClick={onBackToEntry}
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:ring-offset-2 motion-reduce:transition-none"
        >
          Back to Level 1 Entry
        </button>

        {assessmentUnlocked && onEnterAssessment ? (
          <button
            type="button"
            onClick={onEnterAssessment}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            Proceed to Assessment
          </button>
        ) : null}
      </div>
    </section>
  );
}
