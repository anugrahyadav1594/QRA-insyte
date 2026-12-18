import { describe, expect, it, vi } from 'vitest';
import {
  AUTHORITATIVE_QUERY_OPTIONS,
  canEnterAssessment,
  createInsyteQueryClient,
  findForbiddenLeakageKeys,
  isUnavailableProgression,
  parseProgressionState,
  PROGRESSION_STATES,
  QUERY_KEYS,
  refetchAfterAssessmentCompletion,
  type ProgressionSnapshot,
} from '../index';
import { createProvisionalMockAdapter } from '../../../mocks/src/index';

describe('Progression state & gate', () => {
  it('recognizes all six valid progression states', () => {
    expect(PROGRESSION_STATES).toHaveLength(6);
    for (const state of PROGRESSION_STATES) {
      expect(parseProgressionState(state)).toEqual({ status: 'known', state });
    }
  });

  it('marks unknown backend states as unavailable and never unlocked', () => {
    const unknownSnapshot: ProgressionSnapshot = {
      state: 'unexpected_future_state',
      assessmentEligible: true,
      currentStage: null,
      completedStagesCount: 6,
      totalStages: 6,
      xpBalance: '0',
      bestScore: null,
      graduated: false,
    };

    expect(parseProgressionState(unknownSnapshot.state).status).toBe('unknown');
    expect(isUnavailableProgression(unknownSnapshot)).toBe(true);
    expect(canEnterAssessment(unknownSnapshot)).toBe(false);
  });

  it('gates assessment entry on the single backend field', () => {
    const locked: ProgressionSnapshot = {
      state: 'tutorial_completed',
      assessmentEligible: false,
      currentStage: 6,
      completedStagesCount: 6,
      totalStages: 6,
      xpBalance: '0',
      bestScore: null,
      graduated: false,
    };
    const unlocked: ProgressionSnapshot = {
      ...locked,
      state: 'assessment_available',
      assessmentEligible: true,
    };

    expect(canEnterAssessment(locked)).toBe(false);
    expect(canEnterAssessment(unlocked)).toBe(true);
  });
});

describe('TanStack Query authoritative constraints', () => {
  it('enforces staleTime 0 and focus/reconnect refetches without persistence', () => {
    expect(AUTHORITATIVE_QUERY_OPTIONS.staleTime).toBe(0);
    expect(AUTHORITATIVE_QUERY_OPTIONS.refetchOnWindowFocus).toBe(true);
    expect(AUTHORITATIVE_QUERY_OPTIONS.refetchOnReconnect).toBe(true);

    const client = createInsyteQueryClient();
    const defaults = client.getDefaultOptions();
    expect(defaults.queries?.staleTime).toBe(0);
    expect(defaults.queries?.refetchOnWindowFocus).toBe(true);
    expect(defaults.queries?.refetchOnReconnect).toBe(true);
  });

  it('invalidates progression, profile, and codex after assessment completion', async () => {
    const client = createInsyteQueryClient();
    const spy = vi.spyOn(client, 'invalidateQueries');

    await refetchAfterAssessmentCompletion(client);

    expect(spy).toHaveBeenCalledWith({ queryKey: QUERY_KEYS.progression });
    expect(spy).toHaveBeenCalledWith({ queryKey: QUERY_KEYS.profile });
    expect(spy).toHaveBeenCalledWith({ queryKey: QUERY_KEYS.codex });
  });
});

describe('Leakage guard', () => {
  it('flags forbidden future candle and answer key fields', () => {
    const leaky = { visibleCandles: [], futureCandles: [{ open: 1 }], nested: { answerKey: 'x' } };
    expect(findForbiddenLeakageKeys(leaky)).toEqual(['futureCandles', 'nested.answerKey']);
  });

  it('returns zero forbidden fields from provisional mock adapter responses', async () => {
    const mock = createProvisionalMockAdapter();
    const payloads = await Promise.all([
      mock.getProgression(),
      mock.getTutorialState(),
      mock.startOrResumeAssessment(),
      mock.requestAssessmentHint('attempt-1', {
        position: '0'.repeat(64),
        questionId: 'q-1',
        idempotencyKey: '00000000-0000-4000-8000-000000000002',
      }),
      mock.submitAssessmentQuestion('attempt-1', {
        position: '0'.repeat(64),
        questionId: 'q-1',
        idempotencyKey: '00000000-0000-4000-8000-000000000003',
        answer: 'Option A',
      }),
      mock.getAssessmentResult('attempt-1'),
      mock.getProfile(),
      mock.getCodex(),
    ]);

    for (const payload of payloads) {
      expect(findForbiddenLeakageKeys(payload)).toEqual([]);
    }
  });
});
