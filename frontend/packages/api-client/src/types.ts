/**
 * Authoritative progression states driven by the backend.
 * Unknown values from the backend must render "unavailable", never unlocked.
 */
export const PROGRESSION_STATES = [
  'not_started',
  'tutorial_in_progress',
  'tutorial_completed',
  'assessment_available',
  'assessment_in_progress',
  'graduated',
] as const;

export type ProgressionState = (typeof PROGRESSION_STATES)[number];

/** Backend VisibleCandle (decimal strings for OHLCV). */
export interface Candle {
  readonly index?: number;
  readonly timestamp: string;
  readonly open: string;
  readonly high: string;
  readonly low: string;
  readonly close: string;
  readonly volume: string;
}

export interface StageSummary {
  readonly number: number;
  readonly title: string;
  readonly objective: string;
  readonly status: 'locked' | 'current' | 'completed';
}

export interface ProgressionSnapshot {
  readonly levelId?: 1;
  readonly state: string;
  readonly stages?: readonly StageSummary[];
  readonly completedStages?: readonly number[];
  readonly completedStagesCount: number;
  readonly currentStage: number | null;
  readonly totalStages: number;
  readonly tutorialCompleted?: boolean;
  /** Single backend-provided gate field for Assessment entry (isolated in canEnterAssessment). */
  readonly assessmentEligible: boolean;
  readonly assessmentLockReason?:
    | 'tutorial_incomplete'
    | 'assessment_in_progress'
    | 'assessment_not_available'
    | null;
  readonly bestScore: string | null;
  readonly graduated: boolean;
  readonly xpBalance: string;
  readonly learningObjective?: string;
  readonly estimatedDurationMinutes?: number;
}

export interface AnswerField {
  readonly name: string;
  readonly kind: 'text' | 'number' | 'boolean' | 'choice';
  readonly choices: readonly string[];
}

export interface TutorialStageState {
  readonly sessionId: string;
  readonly status: 'active' | 'completed';
  readonly stageNumber: number;
  readonly checkpointIndex: number;
  readonly promptId: string;
  readonly explanation: string | null;
  readonly prompt: string | null;
  readonly answerFields: readonly AnswerField[];
  readonly visibleCandles: readonly Candle[];
  readonly position: string;
  readonly allowedActions: readonly ('submit' | 'advance')[];
  readonly submitted: boolean;
  readonly feedbackCode: string | null;
  readonly feedbackMessage: string | null;
  readonly completed: boolean;
  readonly progression?: ProgressionSnapshot;
}

export interface AssessmentEntry extends ProgressionSnapshot {
  readonly activeAttemptId: string | null;
  readonly lastCompletedAttemptId: string | null;
  readonly retryFromAttemptId: string | null;
  readonly contentInstalled: boolean;
}

export type AssessmentQuestionFormat =
  | 'categorical'
  | 'price_level'
  | 'price_zone'
  | 'risk_value'
  | 'position_size'
  | 'rationale_checklist';

export interface AssessmentCaseState {
  readonly attemptId: string;
  readonly status: 'in_progress' | 'submitted' | 'evaluated' | 'completed' | 'invalidated';
  readonly position: string;
  readonly caseIndex: number | null;
  readonly totalCases: number;
  readonly questionId: string | null;
  readonly promptId: string | null;
  readonly prompt: string | null;
  readonly answerFormat: AssessmentQuestionFormat | null;
  readonly answerOptions: readonly string[];
  readonly visibleCandles: readonly Candle[];
  readonly submitted: boolean;
  readonly hintsRemaining: number;
  readonly activeHintText: string | null;
  readonly allowedActions: readonly ('submit' | 'hint' | 'advance' | 'evaluate')[];
  readonly rewardsPending: boolean;
  readonly invalidationReason?: 'invalid_assessment_content' | null;
  readonly invalidatedAt?: string | null;
}

export interface CriticalCheckOutcome {
  readonly id: 'risk_budget_correct' | 'risk_per_unit_correct' | 'max_position_size_correct';
  readonly label: string;
  readonly passed: boolean;
  readonly explanation: string | null;
}

export interface SkillScoreView {
  readonly skill: string;
  readonly marks: string;
  readonly maxMarks: string;
}

export interface QuestionResultView extends SkillScoreView {
  readonly questionId: string;
  readonly correct: boolean;
  readonly reasonCode: string;
}

export interface AssessmentResult {
  readonly attemptId: string;
  readonly totalScore: string;
  readonly maxScore: '100';
  readonly passed: boolean;
  readonly skillBreakdown: readonly SkillScoreView[];
  readonly questionResults: readonly QuestionResultView[] | null;
  readonly criticalChecks: readonly CriticalCheckOutcome[];
  readonly feedback: readonly string[];
  readonly rubricVersion: string;
  readonly xpDelta: string;
  readonly xpBalance: string;
  readonly previousBestScore: string;
  readonly bestScore: string;
  readonly graduatedThisAttempt: boolean;
  readonly graduated: boolean;
  readonly codexUnlockedThisAttempt: boolean;
  readonly codexUnlocked: boolean;
  readonly badgeUnlockedThisAttempt: boolean;
  readonly badgeUnlocked: boolean;
  readonly badgeName: string;
  readonly completedAt: string;
  readonly retryAvailable: boolean;
}

export interface ProfileData {
  readonly id: string;
  readonly name?: string;
  readonly photoUrl?: string | null;
  readonly email?: string;
  readonly xpBalance: string;
  readonly state: string;
  readonly completedStages: readonly number[];
  readonly completedStagesCount: number;
  readonly totalStages: number;
  readonly tutorialCompleted: boolean;
  readonly bestAssessmentScore: string | null;
  readonly graduated: boolean;
  readonly badgeUnlocked: boolean;
  readonly badgeName: string;
}

export interface CodexEntry {
  readonly id: 'market-foundations';
  readonly title: 'Market Foundations';
  readonly unlocked: boolean;
  readonly unlockedAt: string | null;
  readonly badgeUnlocked: boolean;
  readonly badgeName: string;
  readonly unlockRequirements: {
    readonly minimumScore: string;
    readonly maximumScore: string;
    readonly requiredCriticalChecks: readonly string[];
  };
  readonly contentAvailable: boolean;
  readonly summary: string | null;
  readonly content: string | null;
}

export type ZoneAnswerPayload = { readonly low: string; readonly high: string };
export type AssessmentAnswerPayload = string | number | ZoneAnswerPayload | readonly string[];

export interface ReplaySubmitRequest {
  readonly position: string;
  readonly checkpointId: string;
  readonly idempotencyKey: string;
  readonly answer: Record<string, string | number | boolean>;
}

export interface ReplayAdvanceRequest {
  readonly position: string;
  readonly checkpointId: string;
}

export interface AssessmentSubmitRequest {
  readonly position: string;
  readonly questionId: string;
  readonly idempotencyKey: string;
  readonly answer: AssessmentAnswerPayload;
}

export interface AssessmentHintRequest {
  readonly position: string;
  readonly questionId: string;
  readonly idempotencyKey: string;
}

export interface AssessmentAdvanceRequest {
  readonly position: string;
  readonly questionId: string;
}

export type ApiErrorKind =
  | 'network'
  | 'validation'
  | 'rate_limit'
  | 'unauthorized'
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'payload_too_large'
  | 'server'
  | 'unavailable';

export class InsyteApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | undefined;
  readonly retryable: boolean;
  readonly retryAfterSeconds: number | undefined;

  constructor(
    message: string,
    options: {
      kind: ApiErrorKind;
      status?: number;
      retryable?: boolean;
      retryAfterSeconds?: number;
    },
  ) {
    super(message);
    this.name = 'InsyteApiError';
    this.kind = options.kind;
    this.status = options.status;
    this.retryAfterSeconds = options.retryAfterSeconds;
    this.retryable =
      options.retryable ??
      (options.kind === 'network' ||
        options.kind === 'server' ||
        options.kind === 'rate_limit' ||
        options.kind === 'unavailable');
  }
}

/**
 * Single adapter interface between backend API/mocks and frontend packages.
 */
export interface InsyteApiAdapter {
  readonly isProvisionalMock: boolean;
  getAuthMe(): Promise<{ readonly id: string }>;
  getProgression(): Promise<ProgressionSnapshot>;
  startTutorial(): Promise<ProgressionSnapshot>;
  startOrResumeReplay(): Promise<TutorialStageState>;
  getTutorialState(): Promise<TutorialStageState>;
  submitReplayCheckpoint(replayId: string, body: ReplaySubmitRequest): Promise<TutorialStageState>;
  advanceReplay(replayId: string, body: ReplayAdvanceRequest): Promise<TutorialStageState>;
  getAssessmentEntry(): Promise<AssessmentEntry>;
  startOrResumeAssessment(retryFromAttemptId?: string | null): Promise<AssessmentCaseState>;
  getCurrentAssessment(): Promise<AssessmentCaseState>;
  getAssessmentAttempt(attemptId: string): Promise<AssessmentCaseState>;
  submitAssessmentQuestion(
    attemptId: string,
    body: AssessmentSubmitRequest,
  ): Promise<AssessmentCaseState>;
  requestAssessmentHint(
    attemptId: string,
    body: AssessmentHintRequest,
  ): Promise<AssessmentCaseState>;
  advanceAssessment(
    attemptId: string,
    body: AssessmentAdvanceRequest,
  ): Promise<AssessmentCaseState>;
  evaluateAssessment(attemptId: string, position: string): Promise<AssessmentCaseState>;
  getAssessmentResult(attemptId: string): Promise<AssessmentResult>;
  getProfile(): Promise<ProfileData>;
  getCodex(): Promise<CodexEntry>;
}
