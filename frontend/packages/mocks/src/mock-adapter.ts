import type {
  AnswerField,
  AssessmentCaseState,
  AssessmentResult,
  Candle,
  CodexEntry,
  InsyteApiAdapter,
  ProfileData,
  ProgressionSnapshot,
  TutorialStageState,
} from '@insyte/api-client';
import { generateSyntheticDevCandles } from './synthetic-candles';

/**
 * PROVISIONAL MOCK ADAPTER
 * - Implements InsyteApiAdapter behind the single adapter boundary.
 * - Contains NO answer keys, NO grading logic, and NO future candles.
 * - Excluded from production and user-test builds via next.config.ts aliases.
 */
export const PROVISIONAL_MOCK_LABEL = 'PROVISIONAL MOCK DATA — NOT BACKEND AUTHORITATIVE';

const DUMMY_POSITION = '0'.repeat(64);
const DUMMY_UUID = '00000000-0000-4000-8000-000000000001';

const STAGE_ANSWER_FIELDS: Record<number, readonly AnswerField[]> = {
  1: [{ name: 'candle_direction', kind: 'choice', choices: ['Bullish', 'Bearish'] }],
  2: [
    { name: 'swing_indices', kind: 'text', choices: [] },
    {
      name: 'structure',
      kind: 'choice',
      choices: ['Uptrend (HH/HL)', 'Downtrend (LH/LL)', 'Sideways'],
    },
  ],
  3: [
    { name: 'zone_low', kind: 'text', choices: [] },
    { name: 'zone_high', kind: 'text', choices: [] },
  ],
  4: [
    {
      name: 'breakout_outcome',
      kind: 'choice',
      choices: ['Attempt', 'Close Beyond Zone', 'Acceptance', 'Retest', 'Failed Breakout'],
    },
  ],
  5: [],
  6: [{ name: 'decision', kind: 'choice', choices: ['Long', 'Short', 'No-Trade'] }],
};

export function createProvisionalMockAdapter(
  override?: Partial<InsyteApiAdapter>,
): InsyteApiAdapter {
  const sampleCandles: readonly Candle[] = generateSyntheticDevCandles(18, 42);
  let currentStage = 1;
  let completedStagesCount = 0;
  let progressionState = 'not_started';
  let assessmentEligible = false;
  let submittedCurrent = false;
  let tutorialCompleted = false;

  const buildProgression = (): ProgressionSnapshot => ({
    levelId: 1,
    state: progressionState,
    completedStages: Array.from({ length: completedStagesCount }, (_, i) => i + 1),
    completedStagesCount,
    currentStage: tutorialCompleted ? null : currentStage,
    totalStages: 6,
    tutorialCompleted,
    assessmentEligible,
    assessmentLockReason: assessmentEligible ? null : 'tutorial_incomplete',
    bestScore: null,
    graduated: false,
    xpBalance: '0',
    learningObjective: '[PLACEHOLDER-COPY: level 1 objective]',
    estimatedDurationMinutes: 24,
  });

  const buildTutorialState = (): TutorialStageState => {
    const visibleCount = Math.min(sampleCandles.length, 6 + currentStage * 2);
    return {
      sessionId: DUMMY_UUID,
      status: tutorialCompleted ? 'completed' : 'active',
      stageNumber: currentStage,
      checkpointIndex: 0,
      promptId: `stage-${currentStage}-checkpoint-0`,
      explanation: `[PLACEHOLDER-COPY: stage ${currentStage} explanation]`,
      prompt: `[PLACEHOLDER-COPY: stage-${currentStage}-checkpoint-0]`,
      answerFields: STAGE_ANSWER_FIELDS[currentStage] ?? [],
      visibleCandles: sampleCandles.slice(0, visibleCount),
      position: String(currentStage).repeat(64).slice(0, 64),
      allowedActions: tutorialCompleted
        ? []
        : submittedCurrent
          ? ['advance']
          : ['submit'],
      submitted: submittedCurrent,
      feedbackCode: submittedCurrent ? 'PROVISIONAL_OK' : null,
      feedbackMessage: submittedCurrent
        ? `[PLACEHOLDER-COPY: stage ${currentStage} provisional feedback]`
        : null,
      completed: tutorialCompleted,
      progression: buildProgression(),
    };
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
    visibleCandles: sampleCandles.slice(0, 10),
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
    getProgression: async () => buildProgression(),
    startTutorial: async () => {
      if (progressionState === 'not_started') {
        progressionState = 'tutorial_in_progress';
      }
      return buildProgression();
    },
    startOrResumeReplay: async () => {
      if (progressionState === 'not_started') {
        progressionState = 'tutorial_in_progress';
      }
      return buildTutorialState();
    },
    getTutorialState: async () => buildTutorialState(),
    submitReplayCheckpoint: async () => {
      if (progressionState === 'not_started') {
        progressionState = 'tutorial_in_progress';
      }
      submittedCurrent = true;
      return buildTutorialState();
    },
    advanceReplay: async () => {
      submittedCurrent = false;
      if (currentStage < 6) {
        completedStagesCount = Math.max(completedStagesCount, currentStage);
        currentStage += 1;
      } else {
        completedStagesCount = 6;
        tutorialCompleted = true;
        progressionState = 'assessment_available';
        assessmentEligible = true;
      }
      return buildTutorialState();
    },
    getAssessmentEntry: async () => ({
      ...buildProgression(),
      activeAttemptId: null,
      lastCompletedAttemptId: null,
      retryFromAttemptId: null,
      contentInstalled: true,
    }),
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
    getProfile: async () => ({
      ...defaultProfile,
      state: progressionState,
      completedStagesCount,
      tutorialCompleted,
    }),
    getCodex: async () => defaultCodex,
    ...override,
  };
}
