import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  canEnterAssessment,
  parseProgressionState,
  QUERY_KEYS,
  type InsyteApiAdapter,
} from '@insyte/api-client';
import {
  EmptyState,
  ErrorState,
  IconCheck,
  IconLock,
  IconTrophy,
  LoadingState,
  UnavailableState,
} from '@insyte/ui';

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
      className="space-y-6 break-words rounded-3xl border-2 border-b-4 border-slate-200 bg-white p-6 text-slate-900 sm:p-8"
    >
      <header className="flex flex-col items-start gap-3">
        <div
          aria-hidden="true"
          className={`flex h-14 w-14 items-center justify-center rounded-2xl border-2 border-b-4 text-2xl font-black ${
            assessmentUnlocked
              ? 'border-[#14532d] bg-[#15803d] text-white'
              : 'border-slate-300 bg-slate-100 text-slate-700'
          }`}
        >
          {assessmentUnlocked ? (
            <IconTrophy className="h-7 w-7" />
          ) : (
            <IconLock className="h-7 w-7" />
          )}
        </div>
        <p className="text-xs font-extrabold uppercase tracking-wider text-slate-700">
          Level 1 Tutorial
        </p>
        <h1 className="flex items-center gap-2 text-2xl font-extrabold sm:text-3xl">
          {assessmentUnlocked ? (
            <>
              <IconCheck className="h-6 w-6 text-emerald-700" />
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
        className={`flex items-center gap-2.5 rounded-2xl border-2 border-b-4 p-4 text-sm font-bold ${
          assessmentUnlocked
            ? 'border-emerald-400 bg-emerald-50 text-emerald-950'
            : 'border-slate-300 bg-slate-50 text-slate-900'
        }`}
      >
        {assessmentUnlocked ? (
          <IconCheck className="h-4 w-4 shrink-0 text-emerald-700" />
        ) : (
          <IconLock className="h-4 w-4 shrink-0 text-slate-700" />
        )}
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
          className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-slate-300 bg-white px-5 py-3 text-sm font-extrabold text-slate-900 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
        >
          Back to Level 1 Entry
        </button>

        {assessmentUnlocked && onEnterAssessment ? (
          <button
            type="button"
            onClick={onEnterAssessment}
            className="inline-flex min-h-[48px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-6 py-3 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#166534] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none"
          >
            Proceed to Assessment
          </button>
        ) : null}
      </div>
    </section>
  );
}
