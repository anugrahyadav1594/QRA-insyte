import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  InsyteApiError,
  parseProgressionState,
  QUERY_KEYS,
  type InsyteApiAdapter,
  type TutorialStageState,
} from '@insyte/api-client';
import {
  EmptyState,
  ErrorState,
  IconGraduationCap,
  LoadingState,
  UnavailableState,
} from '@insyte/ui';
import { LEVEL_1_STAGES } from './constants';
import { Stage5RiskForm, type Stage5RiskFormSubmission } from './Stage5RiskForm';

export interface TutorialChartContext {
  readonly tutorial: TutorialStageState;
  readonly selectedCandleIndex: number | null;
  readonly onSelectCandle: (index: number | null) => void;
  readonly zone: { readonly low: number; readonly high: number } | null;
  readonly onZoneChange: (zone: { readonly low: number; readonly high: number } | null) => void;
  readonly swingMarkers: readonly number[];
  readonly onSwingMarkersChange: (indices: readonly number[]) => void;
}

export interface TutorialShellProps {
  adapter: InsyteApiAdapter;
  reconnectRevision?: number;
  onDraftReplaced?: () => void;
  onBackToEntry: () => void;
  onOpenComplete: () => void;
  renderChart?: (ctx: TutorialChartContext) => React.ReactNode;
}

export function TutorialShell({
  adapter,
  reconnectRevision = 0,
  onDraftReplaced,
  onBackToEntry,
  onOpenComplete,
  renderChart,
}: TutorialShellProps) {
  const queryClient = useQueryClient();

  const progressionQuery = useQuery({
    queryKey: QUERY_KEYS.progression,
    queryFn: () => adapter.getProgression(),
  });

  const tutorialQuery = useQuery({
    queryKey: QUERY_KEYS.tutorial,
    queryFn: async () => {
      try {
        return await adapter.getTutorialState();
      } catch (err) {
        if (err instanceof InsyteApiError && err.kind === 'not_found') {
          return adapter.startOrResumeReplay();
        }
        throw err;
      }
    },
  });

  const [instructorOpen, setInstructorOpen] = useState(true);
  const [answerSheetOpen, setAnswerSheetOpen] = useState(true);
  const [draftNote, setDraftNote] = useState('');
  const [fieldAnswers, setFieldAnswers] = useState<Record<string, string | boolean>>({});
  const [selectedCandleIndex, setSelectedCandleIndex] = useState<number | null>(null);
  const [zone, setZone] = useState<{ readonly low: number; readonly high: number } | null>(null);
  const [swingMarkers, setSwingMarkers] = useState<readonly number[]>([]);
  const [actionError, setActionError] = useState<string | null>(null);
  const idempotencyKeyRef = useRef<string | null>(null);

  const draftBaselineRef = useRef<string | null>(null);
  const lastHandledReconnectRef = useRef<number>(reconnectRevision);

  const serverSignature = useMemo(() => {
    if (!progressionQuery.data || !tutorialQuery.data) return null;
    return JSON.stringify({
      progression: progressionQuery.data,
      position: tutorialQuery.data.position,
      promptId: tutorialQuery.data.promptId,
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
      (draftNote.length > 0 ||
        Object.keys(fieldAnswers).length > 0 ||
        zone !== null ||
        swingMarkers.length > 0) &&
      draftBaselineRef.current !== null &&
      serverSignature !== null &&
      serverSignature !== draftBaselineRef.current
    ) {
      setDraftNote('');
      setFieldAnswers({});
      setZone(null);
      setSwingMarkers([]);
      setSelectedCandleIndex(null);
      idempotencyKeyRef.current = null;
      draftBaselineRef.current = null;
      onDraftReplaced?.();
    }
  }, [reconnectRevision, serverSignature, draftNote, fieldAnswers, zone, swingMarkers, onDraftReplaced]);

  const submitMutation = useMutation({
    mutationFn: async ({
      tutorial,
      explicitAnswer,
    }: {
      tutorial: TutorialStageState;
      explicitAnswer?: Record<string, string | number | boolean>;
    }) => {
      setActionError(null);
      if (!idempotencyKeyRef.current) {
        idempotencyKeyRef.current = crypto.randomUUID();
      }
      const answerPayload: Record<string, string | number | boolean> = explicitAnswer
        ? { ...explicitAnswer }
        : {};
      if (!explicitAnswer) {
        for (const field of tutorial.answerFields) {
          const raw = fieldAnswers[field.name];
          if (field.name === 'zone_low' && zone) {
            answerPayload[field.name] = String(zone.low);
          } else if (field.name === 'zone_high' && zone) {
            answerPayload[field.name] = String(zone.high);
          } else if (field.name === 'swing_indices' && swingMarkers.length > 0) {
            answerPayload[field.name] = swingMarkers.join(',');
          } else if (field.kind === 'boolean') {
            answerPayload[field.name] = Boolean(raw);
          } else if (field.kind === 'number') {
            answerPayload[field.name] = Number(raw ?? 0);
          } else {
            answerPayload[field.name] = String(raw ?? draftNote);
          }
        }
        if (Object.keys(answerPayload).length === 0 && draftNote.trim()) {
          answerPayload.answer = draftNote.trim();
        }
      }
      return adapter.submitReplayCheckpoint(tutorial.sessionId, {
        position: tutorial.position,
        checkpointId: tutorial.promptId,
        idempotencyKey: idempotencyKeyRef.current,
        answer: answerPayload,
      });
    },
    onSuccess: (nextState) => {
      idempotencyKeyRef.current = null;
      queryClient.setQueryData(QUERY_KEYS.tutorial, nextState);
      void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.progression });
    },
    onError: (err) => {
      if (err instanceof InsyteApiError && err.kind === 'conflict') {
        idempotencyKeyRef.current = null;
        void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.tutorial });
      }
      setActionError(err instanceof Error ? err.message : 'Unable to submit checkpoint.');
    },
  });

  const advanceMutation = useMutation({
    mutationFn: async (tutorial: TutorialStageState) => {
      setActionError(null);
      return adapter.advanceReplay(tutorial.sessionId, {
        position: tutorial.position,
        checkpointId: tutorial.promptId,
      });
    },
    onSuccess: (nextState) => {
      idempotencyKeyRef.current = null;
      setFieldAnswers({});
      setDraftNote('');
      draftBaselineRef.current = null;
      queryClient.setQueryData(QUERY_KEYS.tutorial, nextState);
      void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.progression });
    },
    onError: (err) => {
      if (err instanceof InsyteApiError && err.kind === 'conflict') {
        void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.tutorial });
      }
      setActionError(err instanceof Error ? err.message : 'Unable to advance replay.');
    },
  });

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
  const isBusy = submitMutation.isPending || advanceMutation.isPending;
  const canSubmit = tutorial.allowedActions.includes('submit');
  const canAdvance = tutorial.allowedActions.includes('advance');

  const handleStage5Submit = (tutorial: TutorialStageState, payload: Stage5RiskFormSubmission) => {
    const mapped: Record<string, string | number | boolean> = {
      noTrade: payload.noTrade,
    };
    if (!payload.noTrade) {
      if (payload.riskBudget !== null) mapped.riskBudget = payload.riskBudget;
      if (payload.riskPerUnit !== null) mapped.riskPerUnit = payload.riskPerUnit;
      if (payload.maxPositionQuantity !== null) {
        mapped.maxPositionQuantity = payload.maxPositionQuantity;
      }
      if (payload.equity !== null) mapped.equity = payload.equity;
      if (payload.riskPercent !== null) mapped.riskPercent = payload.riskPercent;
      if (payload.entryPrice !== null) mapped.entryPrice = payload.entryPrice;
      if (payload.stopPrice !== null) mapped.stopPrice = payload.stopPrice;
      if (payload.quantity !== null) mapped.quantity = payload.quantity;
    }
    submitMutation.mutate({ tutorial, explicitAnswer: mapped });
  };

  const getFieldDisplayValue = (fieldName: string): string => {
    if (fieldName === 'zone_low' && zone) return String(zone.low);
    if (fieldName === 'zone_high' && zone) return String(zone.high);
    if (fieldName === 'swing_indices' && swingMarkers.length > 0) {
      return swingMarkers.join(',');
    }
    return String(fieldAnswers[fieldName] ?? '');
  };

  return (
    <section
      aria-label="Tutorial Shell"
      className="flex min-h-[calc(100dvh-5rem)] flex-col gap-4 break-words pb-28 landscape:max-lg:gap-2 lg:pb-6"
    >
      {/* Duolingo-style Top Progress Bar + Stage Header */}
      <header className="space-y-2 rounded-2xl border-2 border-b-4 border-slate-200 bg-white px-4 py-2 text-slate-900 landscape:max-lg:space-y-0 landscape:max-lg:py-1.5">
        <div
          aria-hidden="true"
          className="grid grid-cols-6 gap-1.5 landscape:max-lg:hidden"
        >
          {Array.from({ length: progressionQuery.data.totalStages }, (_, i) => {
            const stageIdx = i + 1;
            const filled = stageIdx <= tutorial.stageNumber;
            return (
              <div
                key={stageIdx}
                className={`h-2.5 rounded-full ${
                  filled ? 'bg-[#15803d]' : 'bg-slate-200'
                }`}
              />
            );
          })}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-xs font-extrabold uppercase tracking-wide text-slate-700">
              Stage {tutorial.stageNumber} of {progressionQuery.data.totalStages}
            </p>
            <h1 className="text-lg font-extrabold">
              {stageMeta ? stageMeta.title : `Stage ${tutorial.stageNumber}`}
            </h1>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onBackToEntry}
              className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-slate-300 bg-white px-3.5 py-2 text-xs font-extrabold text-slate-900 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 motion-reduce:transition-none"
            >
              Level 1 Overview
            </button>
            {tutorial.completed ? (
              <button
                type="button"
                onClick={onOpenComplete}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-3.5 py-2 text-xs font-extrabold text-white transition-colors hover:bg-[#166534] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 motion-reduce:transition-none"
              >
                Completion Summary
              </button>
            ) : null}
          </div>
        </div>
      </header>

      {/* Single responsive layout tree: chart slot and draft state never unmount across orientation changes */}
      <div className="flex flex-1 flex-col gap-4 lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
        <div
          data-testid="chart-slot"
          role="region"
          aria-label="Chart region"
          className="order-1 flex min-h-[240px] w-full flex-col justify-center rounded-2xl border-2 border-b-4 border-slate-200 bg-white p-2 text-slate-700 sm:p-4 landscape:max-lg:min-h-[72px] landscape:max-lg:p-1 lg:min-h-[480px]"
        >
          {renderChart ? (
            renderChart({
              tutorial,
              selectedCandleIndex,
              onSelectCandle: setSelectedCandleIndex,
              zone,
              onZoneChange: (next) => {
                if (draftBaselineRef.current === null) {
                  draftBaselineRef.current = serverSignature;
                }
                setZone(next);
              },
              swingMarkers,
              onSwingMarkersChange: (next) => {
                if (draftBaselineRef.current === null) {
                  draftBaselineRef.current = serverSignature;
                }
                setSwingMarkers(next);
              },
            })
          ) : (
            <div className="text-center">
              <p className="text-sm font-semibold text-slate-900">Chart Region (Placeholder Slot)</p>
              <p className="mt-1 text-xs text-slate-700">
                Visible candles: {tutorial.visibleCandles.length}
              </p>
            </div>
          )}
        </div>

        {/* Side / Bottom Panels */}
        <div className="order-2 flex flex-col gap-4 lg:col-start-2">
          <div className="rounded-2xl border-2 border-b-4 border-sky-300 bg-sky-50/60 p-4 text-slate-900">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <span
                  aria-hidden="true"
                  className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border-2 border-[#075985] bg-[#0369a1] text-xs font-black text-white"
                >
                  <IconGraduationCap className="h-4 w-4" />
                </span>
                <h2 className="text-sm font-extrabold">Instructor Panel</h2>
              </div>
              <button
                type="button"
                aria-expanded={instructorOpen}
                onClick={() => setInstructorOpen((prev) => !prev)}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-slate-50 px-3 text-xs font-semibold text-slate-800 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 lg:hidden"
              >
                {instructorOpen ? 'Hide Instructions' : 'Show Instructions'}
              </button>
            </div>
            <div
              className={
                instructorOpen
                  ? 'mt-3 block text-sm text-slate-700'
                  : 'hidden lg:mt-3 lg:block lg:text-sm lg:text-slate-700'
              }
            >
              <p>
                {tutorial.explanation ??
                  `[PLACEHOLDER-COPY: stage ${tutorial.stageNumber} instructor guidance]`}
              </p>
            </div>
          </div>

          <div className="rounded-2xl border-2 border-b-4 border-slate-200 bg-white p-4 text-slate-900">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-extrabold">Checkpoint &amp; Controls</h2>
              <button
                type="button"
                aria-expanded={answerSheetOpen}
                onClick={() => setAnswerSheetOpen((prev) => !prev)}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-slate-50 px-3 text-xs font-semibold text-slate-800 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 lg:hidden"
              >
                {answerSheetOpen ? 'Collapse Controls' : 'Expand Controls'}
              </button>
            </div>

            <div
              className={
                answerSheetOpen ? 'mt-3 space-y-4' : 'hidden lg:mt-3 lg:block lg:space-y-4'
              }
            >
              <div className="rounded-md bg-slate-50 p-3 text-sm text-slate-900">
                <p className="text-xs font-semibold uppercase text-slate-700">
                  Checkpoint Question
                </p>
                <p className="mt-1">{tutorial.prompt ?? `[PLACEHOLDER-COPY: ${tutorial.promptId}]`}</p>
              </div>

              {tutorial.stageNumber === 5 ? (
                <Stage5RiskForm
                  pending={isBusy || !canSubmit}
                  serverFeedback={tutorial.feedbackMessage}
                  onSubmit={(payload) => handleStage5Submit(tutorial, payload)}
                />
              ) : null}

              {tutorial.answerFields.map((field) => (
                <div key={field.name} className="space-y-1.5">
                  <label
                    htmlFor={`field-${field.name}`}
                    className="block text-xs font-semibold text-slate-800"
                  >
                    {field.name}
                  </label>
                  {field.kind === 'choice' && field.choices.length > 0 ? (
                    <select
                      id={`field-${field.name}`}
                      disabled={isBusy || !canSubmit}
                      value={String(fieldAnswers[field.name] ?? '')}
                      onChange={(e) => {
                        if (draftBaselineRef.current === null) {
                          draftBaselineRef.current = serverSignature;
                        }
                        setFieldAnswers((prev) => ({ ...prev, [field.name]: e.target.value }));
                      }}
                      className="min-h-[44px] w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
                    >
                      <option value="">Select an option…</option>
                      {field.choices.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  ) : field.kind === 'boolean' ? (
                    <input
                      id={`field-${field.name}`}
                      type="checkbox"
                      disabled={isBusy || !canSubmit}
                      checked={Boolean(fieldAnswers[field.name])}
                      onChange={(e) => {
                        if (draftBaselineRef.current === null) {
                          draftBaselineRef.current = serverSignature;
                        }
                        setFieldAnswers((prev) => ({ ...prev, [field.name]: e.target.checked }));
                      }}
                      className="h-6 w-6 min-h-[44px] min-w-[44px] rounded border-slate-400 accent-slate-900"
                    />
                  ) : (
                    <input
                      id={`field-${field.name}`}
                      type={field.kind === 'number' ? 'number' : 'text'}
                      disabled={isBusy || !canSubmit}
                      value={getFieldDisplayValue(field.name)}
                      onChange={(e) => {
                        if (draftBaselineRef.current === null) {
                          draftBaselineRef.current = serverSignature;
                        }
                        setFieldAnswers((prev) => ({ ...prev, [field.name]: e.target.value }));
                      }}
                      className="min-h-[44px] w-full rounded-md border border-slate-400 px-3 py-2 text-sm text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
                    />
                  )}
                </div>
              ))}

              <div className="space-y-1.5">
                <label
                  htmlFor="tutorial-draft-note"
                  className="block text-xs font-semibold text-slate-800"
                >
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
                  Draft is kept in memory across orientation changes and cleared only if server
                  state changes on reconnect.
                </p>
              </div>

              {actionError ? (
                <p role="alert" className="text-xs font-semibold text-red-900">
                  {actionError}
                </p>
              ) : null}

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
        className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-300 bg-white/95 px-4 py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] backdrop-blur-sm landscape:max-lg:py-1 lg:static lg:border-t-0 lg:bg-transparent lg:p-0"
      >
        <div className="mx-auto flex max-w-6xl flex-wrap gap-2">
          {tutorial.stageNumber !== 5 ? (
            <button
              type="button"
              disabled={!canSubmit || isBusy}
              aria-busy={submitMutation.isPending}
              onClick={() => submitMutation.mutate({ tutorial })}
              className="inline-flex min-h-[44px] min-w-[44px] flex-1 items-center justify-center rounded-2xl border-2 border-b-4 border-[#14532d] bg-[#15803d] px-5 py-2.5 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#166534] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 disabled:cursor-not-allowed disabled:opacity-60 lg:flex-none"
            >
              {submitMutation.isPending ? 'Submitting…' : 'Submit Checkpoint'}
            </button>
          ) : null}

          {canAdvance ? (
            <button
              type="button"
              disabled={isBusy}
              aria-busy={advanceMutation.isPending}
              onClick={() => advanceMutation.mutate(tutorial)}
              className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-2xl border-2 border-b-4 border-[#075985] bg-[#0369a1] px-5 py-2.5 text-sm font-extrabold uppercase tracking-wide text-white transition-colors hover:bg-[#075985] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {advanceMutation.isPending ? 'Advancing…' : 'Continue Replay'}
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}
