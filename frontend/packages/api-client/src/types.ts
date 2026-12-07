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

export interface Candle {
  readonly index: number;
  readonly timestamp: string;
  readonly open: number;
  readonly high: number;
  readonly low: number;
  readonly close: number;
}

export interface ProgressionSnapshot {
  readonly state: string;
  /** Single backend-provided gate field for Assessment entry (isolated in canEnterAssessment). */
  readonly assessmentEligible: boolean;
  readonly currentStage: number | null;
  readonly completedStagesCount: number;
  readonly totalStages: number;
  readonly xpBalance: number;
  readonly bestScore: number | null;
  readonly graduated: boolean;
}

export interface TutorialStageState {
  readonly stageNumber: number;
  readonly checkpointIndex: number;
  readonly visibleCandles: readonly Candle[];
  readonly promptId: string;
  readonly submitted: boolean;
  readonly feedbackCode: string | null;
  readonly feedbackMessage: string | null;
  readonly completed: boolean;
}

export interface AssessmentCaseState {
  readonly attemptId: string;
  readonly caseIndex: number;
  readonly totalCases: number;
  readonly visibleCandles: readonly Candle[];
  readonly promptId: string;
  readonly hintsRemaining: number;
  readonly activeHintText: string | null;
}

export interface CriticalCheckOutcome {
  readonly id: string;
  readonly label: string;
  readonly passed: boolean;
  readonly explanation: string | null;
}

export interface AssessmentResult {
  readonly attemptId: string;
  readonly totalScore: number;
  readonly passed: boolean;
  readonly graduated: boolean;
  readonly xpDelta: number;
  readonly xpBalance: number;
  readonly bestScore: number;
  readonly criticalChecks: readonly CriticalCheckOutcome[];
  readonly skillBreakdown: readonly {
    readonly skill: string;
    readonly marks: number;
    readonly maxMarks: number;
  }[];
  readonly feedback: readonly string[];
}

export interface ProfileData {
  readonly name: string;
  readonly photoUrl: string | null;
  readonly email: string;
  readonly xpBalance: number;
  readonly completedStagesCount: number;
  readonly totalStages: number;
  readonly bestAssessmentScore: number | null;
  readonly graduated: boolean;
  readonly badgeUnlocked: boolean;
  readonly badgeName: string;
}

export interface CodexEntry {
  readonly id: 'market-foundations';
  readonly title: string;
  readonly unlocked: boolean;
  readonly badgeName: string;
  readonly summary: string | null;
}

export type ApiErrorKind =
  | 'network'
  | 'validation'
  | 'rate_limit'
  | 'unauthorized'
  | 'server'
  | 'unavailable';

export class InsyteApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | undefined;
  readonly retryable: boolean;

  constructor(
    message: string,
    options: { kind: ApiErrorKind; status?: number; retryable?: boolean },
  ) {
    super(message);
    this.name = 'InsyteApiError';
    this.kind = options.kind;
    this.status = options.status;
    this.retryable = options.retryable ?? (options.kind === 'network' || options.kind === 'server');
  }
}

/**
 * Single adapter interface between backend API/mocks and frontend packages.
 */
export interface InsyteApiAdapter {
  readonly isProvisionalMock: boolean;
  getProgression(): Promise<ProgressionSnapshot>;
  getTutorialState(): Promise<TutorialStageState>;
  getAssessmentEntry(): Promise<ProgressionSnapshot>;
  startOrResumeAssessment(): Promise<AssessmentCaseState>;
  requestAssessmentHint(attemptId: string): Promise<AssessmentCaseState>;
  submitAssessmentCase(
    attemptId: string,
    caseIndex: number,
    payload: Record<string, unknown>,
  ): Promise<AssessmentCaseState | AssessmentResult>;
  getProfile(): Promise<ProfileData>;
  getCodex(): Promise<CodexEntry>;
}
