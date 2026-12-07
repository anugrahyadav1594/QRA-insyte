import type {
  AssessmentCaseState,
  AssessmentResult,
  CodexEntry,
  InsyteApiAdapter,
  ProfileData,
  ProgressionSnapshot,
  TutorialStageState,
} from '@insyte/api-client';

/**
 * PROVISIONAL MOCK ADAPTER
 * - Implements InsyteApiAdapter behind the single adapter boundary.
 * - Contains NO answer keys, NO grading logic, and NO future candles.
 * - Excluded from production and user-test builds via next.config.ts webpack alias/IgnorePlugin.
 */
export const PROVISIONAL_MOCK_LABEL = 'PROVISIONAL MOCK DATA — NOT BACKEND AUTHORITATIVE';

export function createProvisionalMockAdapter(
  override?: Partial<InsyteApiAdapter>,
): InsyteApiAdapter {
  const defaultProgression: ProgressionSnapshot = {
    state: 'not_started',
    assessmentEligible: false,
    currentStage: 1,
    completedStagesCount: 0,
    totalStages: 6,
    xpBalance: 0,
    bestScore: null,
    graduated: false,
  };

  const defaultTutorial: TutorialStageState = {
    stageNumber: 1,
    checkpointIndex: 0,
    visibleCandles: [
      {
        index: 0,
        timestamp: '2024-01-02T09:15:00Z',
        open: 100,
        high: 105,
        low: 98,
        close: 103,
      },
    ],
    promptId: 'stage-1-checkpoint-0',
    submitted: false,
    feedbackCode: null,
    feedbackMessage: null,
    completed: false,
  };

  const defaultAssessmentCase: AssessmentCaseState = {
    attemptId: 'provisional-attempt-1',
    caseIndex: 0,
    totalCases: 3,
    visibleCandles: [
      {
        index: 0,
        timestamp: '2024-02-01T09:15:00Z',
        open: 210,
        high: 215,
        low: 208,
        close: 214,
      },
    ],
    promptId: 'assessment-case-0',
    hintsRemaining: 3,
    activeHintText: null,
  };

  const defaultResult: AssessmentResult = {
    attemptId: 'provisional-attempt-1',
    totalScore: 84,
    passed: true,
    graduated: true,
    xpDelta: 100,
    xpBalance: 100,
    bestScore: 84,
    criticalChecks: [
      { id: 'cc-1', label: 'Critical Check 1', passed: true, explanation: null },
      { id: 'cc-2', label: 'Critical Check 2', passed: true, explanation: null },
      { id: 'cc-3', label: 'Critical Check 3', passed: true, explanation: null },
    ],
    skillBreakdown: [
      { skill: 'Structure', marks: 28, maxMarks: 33 },
      { skill: 'Levels', marks: 28, maxMarks: 33 },
      { skill: 'Risk', marks: 28, maxMarks: 34 },
    ],
    feedback: ['[PLACEHOLDER-COPY: provisional mock assessment feedback]'],
  };

  const defaultProfile: ProfileData = {
    name: 'Learner (Provisional)',
    photoUrl: null,
    email: 'learner@example.com',
    xpBalance: 0,
    completedStagesCount: 0,
    totalStages: 6,
    bestAssessmentScore: null,
    graduated: false,
    badgeUnlocked: false,
    badgeName: 'Market Initiate',
  };

  const defaultCodex: CodexEntry = {
    id: 'market-foundations',
    title: 'Market Foundations',
    unlocked: false,
    badgeName: 'Market Initiate',
    summary: null,
  };

  return {
    isProvisionalMock: true,
    getProgression: async () => defaultProgression,
    getTutorialState: async () => defaultTutorial,
    getAssessmentEntry: async () => defaultProgression,
    startOrResumeAssessment: async () => defaultAssessmentCase,
    requestAssessmentHint: async () => ({
      ...defaultAssessmentCase,
      hintsRemaining: 2,
      activeHintText: '[PLACEHOLDER-COPY: provisional mock hint]',
    }),
    submitAssessmentCase: async () => defaultResult,
    getProfile: async () => defaultProfile,
    getCodex: async () => defaultCodex,
    ...override,
  };
}
