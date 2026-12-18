import type {
  AssessmentCaseState,
  AssessmentEntry,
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
 * - Excluded from production and user-test builds via next.config.ts aliases.
 */
export const PROVISIONAL_MOCK_LABEL = 'PROVISIONAL MOCK DATA — NOT BACKEND AUTHORITATIVE';

const DUMMY_POSITION = '0'.repeat(64);
const DUMMY_UUID = '00000000-0000-4000-8000-000000000001';

export function createProvisionalMockAdapter(
  override?: Partial<InsyteApiAdapter>,
): InsyteApiAdapter {
  const defaultProgression: ProgressionSnapshot = {
    levelId: 1,
    state: 'not_started',
    completedStages: [],
    completedStagesCount: 0,
    currentStage: 1,
    totalStages: 6,
    tutorialCompleted: false,
    assessmentEligible: false,
    assessmentLockReason: 'tutorial_incomplete',
    bestScore: null,
    graduated: false,
    xpBalance: '0',
    learningObjective: '[PLACEHOLDER-COPY: level 1 objective]',
    estimatedDurationMinutes: 24,
  };

  const defaultTutorial: TutorialStageState = {
    sessionId: DUMMY_UUID,
    status: 'active',
    stageNumber: 1,
    checkpointIndex: 0,
    promptId: 'stage-1-checkpoint-0',
    explanation: '[PLACEHOLDER-COPY: stage 1 explanation]',
    prompt: '[PLACEHOLDER-COPY: stage-1-checkpoint-0]',
    answerFields: [{ name: 'answer', kind: 'text', choices: [] }],
    visibleCandles: [
      {
        index: 0,
        timestamp: '2024-01-02T09:15:00Z',
        open: '100.00',
        high: '105.00',
        low: '98.00',
        close: '103.00',
        volume: '1200',
      },
    ],
    position: DUMMY_POSITION,
    allowedActions: ['submit'],
    submitted: false,
    feedbackCode: null,
    feedbackMessage: null,
    completed: false,
    progression: defaultProgression,
  };

  const defaultEntry: AssessmentEntry = {
    ...defaultProgression,
    activeAttemptId: null,
    lastCompletedAttemptId: null,
    retryFromAttemptId: null,
    contentInstalled: true,
  };

  const defaultAssessmentCase: AssessmentCaseState = {
    attemptId: 'provisional-attempt-1',
    status: 'in_progress',
    position: DUMMY_POSITION,
    caseIndex: 0,
    totalCases: 3,
    questionId: 'assessment-case-0',
    promptId: 'assessment-case-0',
    prompt: '[PLACEHOLDER-COPY: assessment case 1 prompt]',
    answerFormat: 'categorical',
    answerOptions: ['Option A', 'Option B'],
    visibleCandles: [
      {
        index: 0,
        timestamp: '2024-02-01T09:15:00Z',
        open: '210.00',
        high: '215.00',
        low: '208.00',
        close: '214.00',
        volume: '1500',
      },
    ],
    submitted: false,
    hintsRemaining: 3,
    activeHintText: null,
    allowedActions: ['submit', 'hint'],
    rewardsPending: false,
  };

  const defaultResult: AssessmentResult = {
    attemptId: 'provisional-attempt-1',
    totalScore: '84',
    maxScore: '100',
    passed: true,
    skillBreakdown: [
      { skill: 'market_structure', marks: '28', maxMarks: '33' },
      { skill: 'price_zone_placement', marks: '28', maxMarks: '33' },
      { skill: 'position_sizing_risk', marks: '28', maxMarks: '34' },
    ],
    questionResults: null,
    criticalChecks: [
      { id: 'risk_budget_correct', label: 'Risk Budget', passed: true, explanation: null },
      { id: 'risk_per_unit_correct', label: 'Risk Per Unit', passed: true, explanation: null },
      {
        id: 'max_position_size_correct',
        label: 'Max Position Size',
        passed: true,
        explanation: null,
      },
    ],
    feedback: ['[PLACEHOLDER-COPY: provisional mock assessment feedback]'],
    rubricVersion: '1.0.0',
    xpDelta: '84',
    xpBalance: '84',
    previousBestScore: '0',
    bestScore: '84',
    graduatedThisAttempt: true,
    graduated: true,
    codexUnlockedThisAttempt: true,
    codexUnlocked: true,
    badgeUnlockedThisAttempt: true,
    badgeUnlocked: true,
    badgeName: 'Market Initiate',
    completedAt: '2024-02-01T10:00:00Z',
    retryAvailable: true,
  };

  const defaultProfile: ProfileData = {
    id: DUMMY_UUID,
    name: 'Learner (Provisional)',
    photoUrl: null,
    email: 'learner@example.com',
    xpBalance: '0',
    state: 'not_started',
    completedStages: [],
    completedStagesCount: 0,
    totalStages: 6,
    tutorialCompleted: false,
    bestAssessmentScore: null,
    graduated: false,
    badgeUnlocked: false,
    badgeName: 'Market Initiate',
  };

  const defaultCodex: CodexEntry = {
    id: 'market-foundations',
    title: 'Market Foundations',
    unlocked: false,
    unlockedAt: null,
    badgeUnlocked: false,
    badgeName: 'Market Initiate',
    unlockRequirements: {
      minimumScore: '80',
      maximumScore: '100',
      requiredCriticalChecks: [
        'risk_budget_correct',
        'risk_per_unit_correct',
        'max_position_size_correct',
      ],
    },
    contentAvailable: true,
    summary: null,
    content: null,
  };

  return {
    isProvisionalMock: true,
    getAuthMe: async () => ({ id: DUMMY_UUID }),
    getProgression: async () => defaultProgression,
    startTutorial: async () => defaultProgression,
    startOrResumeReplay: async () => defaultTutorial,
    getTutorialState: async () => defaultTutorial,
    submitReplayCheckpoint: async () => ({
      ...defaultTutorial,
      submitted: true,
      allowedActions: ['advance'],
      feedbackMessage: '[PLACEHOLDER-COPY: provisional replay feedback]',
    }),
    advanceReplay: async () => defaultTutorial,
    getAssessmentEntry: async () => defaultEntry,
    startOrResumeAssessment: async () => defaultAssessmentCase,
    getCurrentAssessment: async () => defaultAssessmentCase,
    getAssessmentAttempt: async () => defaultAssessmentCase,
    submitAssessmentQuestion: async () => ({
      ...defaultAssessmentCase,
      submitted: true,
      allowedActions: ['advance'],
    }),
    requestAssessmentHint: async () => ({
      ...defaultAssessmentCase,
      hintsRemaining: 2,
      activeHintText: '[PLACEHOLDER-COPY: provisional mock hint]',
    }),
    advanceAssessment: async () => ({
      ...defaultAssessmentCase,
      allowedActions: ['evaluate'],
    }),
    evaluateAssessment: async () => ({
      ...defaultAssessmentCase,
      status: 'completed',
      allowedActions: [],
    }),
    getAssessmentResult: async () => defaultResult,
    getProfile: async () => defaultProfile,
    getCodex: async () => defaultCodex,
    ...override,
  };
}
