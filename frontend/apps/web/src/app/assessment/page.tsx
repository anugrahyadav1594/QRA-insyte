'use client';

import React, { useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  canEnterAssessment,
  InsyteApiError,
  parseProgressionState,
  QUERY_KEYS,
  refetchAfterAssessmentCompletion,
  type AssessmentAnswerPayload,
  type AssessmentCaseState,
  type AssessmentResult,
} from '@insyte/api-client';
import { InsyteChart, type ChartToolMode, type DrawSubMode, type PriceZoneDraft } from '@insyte/chart';
import {
  adaptApiAssessmentResult,
  AssessmentCaseScreen,
  AssessmentEntryScreen,
  AssessmentResultScreen,
} from '@insyte/features-assessment';
import { EmptyState, ErrorState, LoadingState, UnavailableState } from '@insyte/ui';
import { Providers } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

function AssessmentPageContent() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const queryClient = useQueryClient();
  const router = useRouter();

  const [activeCase, setActiveCase] = useState<AssessmentCaseState | null>(null);
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [toolMode, setToolMode] = useState<ChartToolMode>('pan');
  const [drawSubMode, setDrawSubMode] = useState<DrawSubMode>('zone');
  const [zone, setZone] = useState<PriceZoneDraft | null>({ low: 100, high: 105 });
  const [swingMarkers, setSwingMarkers] = useState<readonly number[]>([]);
  const [selectedCandleIndex, setSelectedCandleIndex] = useState<number | null>(null);
  const [textAnswer, setTextAnswer] = useState('');
  const [checklistAnswer, setChecklistAnswer] = useState<string[]>([]);

  const submitIdempotencyRef = useRef<string | null>(null);
  const hintIdempotencyRef = useRef<string | null>(null);

  const entryQuery = useQuery({
    queryKey: QUERY_KEYS.assessment,
    queryFn: () => adapter.getAssessmentEntry(),
  });

  const startMutation = useMutation({
    mutationFn: (retryFromAttemptId?: string | null) =>
      adapter.startOrResumeAssessment(retryFromAttemptId),
    onSuccess: (caseState) => {
      setResult(null);
      setActiveCase(caseState);
      setActionError(null);
      submitIdempotencyRef.current = null;
      hintIdempotencyRef.current = null;
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : 'Unable to start assessment.');
    },
  });

  const hintMutation = useMutation({
    mutationFn: (c: AssessmentCaseState) => {
      if (!c.questionId) throw new Error('No active question.');
      if (!hintIdempotencyRef.current) {
        hintIdempotencyRef.current = crypto.randomUUID();
      }
      return adapter.requestAssessmentHint(c.attemptId, {
        position: c.position,
        questionId: c.questionId,
        idempotencyKey: hintIdempotencyRef.current,
      });
    },
    onSuccess: (next) => {
      hintIdempotencyRef.current = null;
      setActiveCase(next);
      setActionError(null);
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : 'Unable to request hint.');
    },
  });

  const submitMutation = useMutation({
    mutationFn: async (c: AssessmentCaseState) => {
      if (!c.questionId) throw new Error('No active question.');
      if (!submitIdempotencyRef.current) {
        submitIdempotencyRef.current = crypto.randomUUID();
      }
      let answer: AssessmentAnswerPayload = textAnswer.trim();
      if (c.answerFormat === 'price_zone' && zone) {
        answer = { low: String(zone.low), high: String(zone.high) };
      } else if (c.answerFormat === 'position_size') {
        answer = Number.parseInt(textAnswer.trim(), 10);
      } else if (c.answerFormat === 'rationale_checklist') {
        answer = checklistAnswer;
      }

      const afterSubmit = await adapter.submitAssessmentQuestion(c.attemptId, {
        position: c.position,
        questionId: c.questionId,
        idempotencyKey: submitIdempotencyRef.current,
        answer,
      });
      submitIdempotencyRef.current = null;

      if (afterSubmit.allowedActions.includes('advance') && afterSubmit.questionId) {
        return adapter.advanceAssessment(afterSubmit.attemptId, {
          position: afterSubmit.position,
          questionId: afterSubmit.questionId,
        });
      }
      return afterSubmit;
    },
    onSuccess: async (next) => {
      setTextAnswer('');
      setChecklistAnswer([]);
      setActionError(null);
      if (next.allowedActions.includes('evaluate')) {
        await adapter.evaluateAssessment(next.attemptId, next.position);
        const finalResult = await adapter.getAssessmentResult(next.attemptId);
        setResult(finalResult);
        setActiveCase(null);
        await refetchAfterAssessmentCompletion(queryClient);
        return;
      }
      if (next.status === 'completed' || next.status === 'evaluated') {
        const finalResult = await adapter.getAssessmentResult(next.attemptId);
        setResult(finalResult);
        setActiveCase(null);
        await refetchAfterAssessmentCompletion(queryClient);
        return;
      }
      setActiveCase(next);
    },
    onError: (err) => {
      if (err instanceof InsyteApiError && err.kind === 'conflict' && activeCase) {
        submitIdempotencyRef.current = null;
        void adapter.getAssessmentAttempt(activeCase.attemptId).then(setActiveCase);
      }
      setActionError(err instanceof Error ? err.message : 'Unable to submit answer.');
    },
  });

  if (entryQuery.isLoading) {
    return <LoadingState label="Loading assessment status…" />;
  }

  if (entryQuery.isError) {
    return (
      <ErrorState
        message={
          entryQuery.error instanceof Error
            ? entryQuery.error.message
            : 'Unable to load assessment entry.'
        }
        onRetry={() => void entryQuery.refetch()}
        retryDisabled={entryQuery.isFetching}
      />
    );
  }

  if (!entryQuery.data) {
    return <EmptyState title="No assessment data" description="Server returned an empty entry." />;
  }

  const parsed = parseProgressionState(entryQuery.data.state);
  if (parsed.status === 'unknown' || !entryQuery.data.contentInstalled) {
    return (
      <UnavailableState
        message="Assessment is currently unavailable."
        onRetry={() => void entryQuery.refetch()}
        retryDisabled={entryQuery.isFetching}
      />
    );
  }

  if (result) {
    return (
      <AssessmentResultScreen
        result={adaptApiAssessmentResult(result)}
        onRetryAssessment={() => startMutation.mutate(result.attemptId)}
        onBackToProfile={() => router.push('/profile')}
      />
    );
  }

  if (activeCase) {
    const isPending = hintMutation.isPending || submitMutation.isPending;
    return (
      <AssessmentCaseScreen
        model={{
          attemptId: activeCase.attemptId,
          caseNumber: (activeCase.caseIndex ?? 0) + 1,
          totalCases: activeCase.totalCases,
          questionPrompt: activeCase.prompt ?? `[PLACEHOLDER-COPY: ${activeCase.promptId ?? 'case'}]`,
          hintsRemaining: activeCase.hintsRemaining,
          activeHintText: activeCase.activeHintText,
          pending: isPending,
          validationError: actionError,
        }}
        chartSlot={
          <InsyteChart
            candles={activeCase.visibleCandles}
            toolMode={toolMode}
            onToolModeChange={setToolMode}
            drawSubMode={drawSubMode}
            onDrawSubModeChange={setDrawSubMode}
            zone={zone}
            maxZoneWidth={25}
            onZoneChange={setZone}
            swingMarkers={swingMarkers}
            onSwingMarkersChange={setSwingMarkers}
            selectedCandleIndex={selectedCandleIndex}
            onSelectCandle={setSelectedCandleIndex}
          />
        }
        answerSlot={
          activeCase.answerFormat === 'categorical' && activeCase.answerOptions.length > 0 ? (
            <div className="space-y-1">
              <label htmlFor="assessment-categorical" className="block text-xs font-semibold">
                Select Answer
              </label>
              <select
                id="assessment-categorical"
                value={textAnswer}
                disabled={isPending}
                onChange={(e) => setTextAnswer(e.target.value)}
                className="min-h-[44px] w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="">Choose an option…</option>
                {activeCase.answerOptions.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>
          ) : activeCase.answerFormat === 'rationale_checklist' ? (
            <fieldset className="space-y-2">
              <legend className="text-xs font-semibold">Select Rationale Options</legend>
              {activeCase.answerOptions.map((opt) => {
                const checked = checklistAnswer.includes(opt);
                return (
                  <label key={opt} className="flex min-h-[44px] items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={isPending}
                      onChange={(e) => {
                        setChecklistAnswer((prev) =>
                          e.target.checked ? [...prev, opt] : prev.filter((x) => x !== opt),
                        );
                      }}
                      className="h-5 w-5"
                    />
                    <span>{opt}</span>
                  </label>
                );
              })}
            </fieldset>
          ) : activeCase.answerFormat === 'price_zone' ? (
            <p className="text-xs text-slate-700">
              Use the chart Draw → Zone handles to set low/high ({zone?.low ?? '—'} –{' '}
              {zone?.high ?? '—'}).
            </p>
          ) : (
            <div className="space-y-1">
              <label htmlFor="assessment-numeric" className="block text-xs font-semibold">
                Answer Value
              </label>
              <input
                id="assessment-numeric"
                type="text"
                value={textAnswer}
                disabled={isPending}
                onChange={(e) => setTextAnswer(e.target.value)}
                className="min-h-[44px] w-full rounded-md border border-slate-400 px-3 py-2 text-sm text-slate-900"
              />
            </div>
          )
        }
        onRequestHint={() => hintMutation.mutate(activeCase)}
        onSubmitCase={() => submitMutation.mutate(activeCase)}
      />
    );
  }

  return (
    <AssessmentEntryScreen
      model={{ unlocked: canEnterAssessment(entryQuery.data) }}
      pending={startMutation.isPending}
      onStartAssessment={() => startMutation.mutate(entryQuery.data.retryFromAttemptId)}
      onBackToTutorial={() => router.push('/tutorial')}
    />
  );
}

export default function AssessmentPage() {
  const adapter = useMemo(() => getApiAdapter(), []);

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-6xl p-4">
        <AssessmentPageContent />
      </main>
    </Providers>
  );
}
