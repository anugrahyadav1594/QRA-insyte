import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  parseProgressionState,
  QUERY_KEYS,
  type InsyteApiAdapter,
} from '@insyte/api-client';
import { EmptyState, ErrorState, LoadingState, UnavailableState } from '@insyte/ui';
import { LEVEL_1_STAGES } from './constants';

export interface TutorialShellProps {
  adapter: InsyteApiAdapter;
  reconnectRevision?: number;
  onDraftReplaced?: () => void;
  onBackToEntry: () => void;
  onOpenComplete: () => void;
}

export function TutorialShell({
  adapter,
  reconnectRevision = 0,
  onDraftReplaced,
  onBackToEntry,
  onOpenComplete,
}: TutorialShellProps) {
  const progressionQuery = useQuery({
    queryKey: QUERY_KEYS.progression,
    queryFn: () => adapter.getProgression(),
  });

  const tutorialQuery = useQuery({
    queryKey: QUERY_KEYS.tutorial,
    queryFn: () => adapter.getTutorialState(),
  });

  const [instructorOpen, setInstructorOpen] = useState(true);
  const [answerSheetOpen, setAnswerSheetOpen] = useState(true);
  // In-memory unsubmitted draft state; preserved across orientation changes.
  // Discarded on reconnect ONLY when refetched server state differs from the state the draft started against.
  const [draftNote, setDraftNote] = useState('');
  const draftBaselineRef = useRef<string | null>(null);
  const lastHandledReconnectRef = useRef<number>(reconnectRevision);

  const serverSignature = useMemo(() => {
    if (!progressionQuery.data || !tutorialQuery.data) return null;
    return JSON.stringify({
      progression: progressionQuery.data,
      tutorial: tutorialQuery.data,
    });
  }, [progressionQuery.data, tutorialQuery.data]);

  const handleDraftChange = (nextValue: string) => {
    if (nextValue.length > 0 && draftBaselineRef.current === null) {
      draftBaselineRef.current = serverSignature;
    } else if (nextValue.length === 0) {
      draftBaselineRef.current = null;
    }
    setDraftNote(nextValue);
  };

  useEffect(() => {
    if (reconnectRevision === lastHandledReconnectRef.current) return;
    lastHandledReconnectRef.current = reconnectRevision;

    if (
      draftNote.length > 0 &&
      draftBaselineRef.current !== null &&
      serverSignature !== null &&
      serverSignature !== draftBaselineRef.current
    ) {
      setDraftNote('');
      draftBaselineRef.current = null;
      onDraftReplaced?.();
    }
  }, [reconnectRevision, serverSignature, draftNote, onDraftReplaced]);

  if (progressionQuery.isLoading || tutorialQuery.isLoading) {
    return <LoadingState label="Loading tutorial workspace…" />;
  }

  if (progressionQuery.isError) {
    return (
      <ErrorState
        message={
          progressionQuery.error instanceof Error
            ? progressionQuery.error.message
            : 'Unable to load progression.'
        }
        onRetry={() => void progressionQuery.refetch()}
        retryDisabled={progressionQuery.isFetching}
      />
    );
  }

  if (tutorialQuery.isError) {
    return (
      <ErrorState
        message={
          tutorialQuery.error instanceof Error
            ? tutorialQuery.error.message
            : 'Unable to load tutorial state.'
        }
        onRetry={() => void tutorialQuery.refetch()}
        retryDisabled={tutorialQuery.isFetching}
      />
    );
  }

  if (!progressionQuery.data || !tutorialQuery.data) {
    return (
      <EmptyState
        title="No tutorial state"
        description="The server returned an empty tutorial response."
      />
    );
  }

  const parsed = parseProgressionState(progressionQuery.data.state);
  if (parsed.status === 'unknown') {
    return (
      <UnavailableState
        message={`Unrecognized progression state "${String(parsed.raw)}". Tutorial workspace is unavailable.`}
        onRetry={() => void progressionQuery.refetch()}
        retryDisabled={progressionQuery.isFetching}
      />
    );
  }

  const tutorial = tutorialQuery.data;
  const stageMeta = LEVEL_1_STAGES.find((s) => s.number === tutorial.stageNumber);

  return (
    <section
      aria-label="Tutorial Shell"
      className="flex min-h-[calc(100dvh-5rem)] flex-col gap-4 pb-28 lg:pb-6"
    >
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-slate-900">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Stage {tutorial.stageNumber} of {progressionQuery.data.totalStages}
          </p>
          <h1 className="text-lg font-bold">
            {stageMeta ? stageMeta.title : `Stage ${tutorial.stageNumber}`}
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onBackToEntry}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 motion-reduce:transition-none"
          >
            Level 1 Overview
          </button>
          {tutorial.completed ? (
            <button
              type="button"
              onClick={onOpenComplete}
              className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md bg-slate-900 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 motion-reduce:transition-none"
            >
              Completion Summary
            </button>
          ) : null}
        </div>
      </header>

      {/* Single responsive layout tree: chart slot and draft state never unmount across orientation changes */}
      <div className="flex flex-1 flex-col gap-4 lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
        {/* Chart Region (empty labelled slot in Step 3; no chart library or market data) */}
        <div
          data-testid="chart-slot"
          role="region"
          aria-label="Chart region placeholder"
          className="order-1 flex min-h-[260px] w-full flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-white p-6 text-center text-slate-700 landscape:max-lg:min-h-[140px] landscape:max-lg:p-3 lg:min-h-[480px]"
        >
          <p className="text-sm font-semibold text-slate-900">Chart Region (Placeholder Slot)</p>
          <p className="mt-1 text-xs text-slate-700">
            Interactive chart will mount here in Step 4.
          </p>
        </div>

        {/* Side / Bottom Panels */}
        <div className="order-2 flex flex-col gap-4 lg:col-start-2">
          {/* Collapsible Instructor Panel */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 text-slate-900">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Instructor Panel</h2>
              <button
                type="button"
                aria-expanded={instructorOpen}
                onClick={() => setInstructorOpen((prev) => !prev)}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-slate-50 px-3 text-xs font-semibold text-slate-800 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 lg:hidden"
              >
                {instructorOpen ? 'Hide Instructions' : 'Show Instructions'}
              </button>
            </div>
            <div className={instructorOpen ? 'mt-3 block text-sm text-slate-700' : 'hidden lg:mt-3 lg:block lg:text-sm lg:text-slate-700'}>
              <p>[PLACEHOLDER-COPY: stage {tutorial.stageNumber} instructor guidance]</p>
            </div>
          </div>

          {/* Checkpoint Question, Draft Input, Controls, and Feedback (expandable sheet on mobile) */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 text-slate-900">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Checkpoint &amp; Controls</h2>
              <button
                type="button"
                aria-expanded={answerSheetOpen}
                onClick={() => setAnswerSheetOpen((prev) => !prev)}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-slate-50 px-3 text-xs font-semibold text-slate-800 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 lg:hidden"
              >
                {answerSheetOpen ? 'Collapse Controls' : 'Expand Controls'}
              </button>
            </div>

            <div className={answerSheetOpen ? 'mt-3 space-y-4' : 'hidden lg:mt-3 lg:block lg:space-y-4'}>
              <div className="rounded-md bg-slate-50 p-3 text-sm text-slate-900">
                <p className="text-xs font-semibold uppercase text-slate-700">
                  Checkpoint Question
                </p>
                <p className="mt-1">[PLACEHOLDER-COPY: {tutorial.promptId}]</p>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="tutorial-draft-note" className="block text-xs font-semibold text-slate-800">
                  Unsubmitted Draft Scratchpad (in-memory)
                </label>
                <input
                  id="tutorial-draft-note"
                  type="text"
                  aria-describedby="tutorial-draft-hint"
                  value={draftNote}
                  onChange={(e) => handleDraftChange(e.target.value)}
                  placeholder="Draft notes (cleared on conflicting server state)"
                  className="min-h-[44px] w-full rounded-md border border-slate-400 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
                />
                <p id="tutorial-draft-hint" className="text-xs text-slate-700">
                  Draft is kept in memory across orientation changes and cleared only if server state changes on reconnect.
                </p>
              </div>

              <div
                role="status"
                aria-live="polite"
                aria-label="Feedback area"
                className="rounded-md border border-slate-300 bg-slate-50 p-3 text-xs text-slate-800"
              >
                <span className="font-semibold">Feedback: </span>
                {tutorial.feedbackMessage ?? '[PLACEHOLDER-COPY: awaiting checkpoint submission]'}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Sticky primary action bar with safe-area padding; scroll container reserves pb-28 so nothing is hidden */}
      <div
        data-testid="tutorial-sticky-action-bar"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-300 bg-white/95 px-4 py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] backdrop-blur-sm lg:static lg:border-t-0 lg:bg-transparent lg:p-0"
      >
        <div className="mx-auto max-w-6xl">
          <button
            type="button"
            disabled
            aria-disabled="true"
            className="inline-flex min-h-[44px] min-w-[44px] w-full items-center justify-center rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white opacity-75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 lg:w-auto"
          >
            Submit Checkpoint (Enabled in Step 4)
          </button>
        </div>
      </div>
    </section>
  );
}
