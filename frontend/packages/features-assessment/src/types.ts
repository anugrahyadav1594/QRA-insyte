export interface AssessmentEntryViewModel {
  readonly unlocked: boolean;
  readonly statusMessage?: string | null;
}

export interface AssessmentCaseViewModel {
  readonly attemptId: string;
  readonly caseNumber: number;
  readonly totalCases: number;
  readonly questionPrompt: string;
  readonly hintsRemaining: number;
  readonly activeHintText: string | null;
  readonly pending: boolean;
  readonly validationError?: string | null;
}

/** Raw evaluator output shape (thin adapter boundary). */
export interface EvaluatorQuestionResult {
  readonly id: string;
  readonly awarded: number;
  readonly max: number;
  readonly correctness: string;
  readonly reason_code: string;
}

export interface EvaluatorSkillScore {
  readonly skill: string;
  readonly score: number;
  readonly max_score: number;
}

export interface EvaluatorCriticalFlags {
  readonly risk_budget_correct: boolean;
  readonly risk_per_unit_correct: boolean;
  readonly max_position_size_correct: boolean;
  readonly explanations?: {
    readonly risk_budget?: string;
    readonly risk_per_unit?: string;
    readonly max_position_size?: string;
  };
}

export interface EvaluatorOutput {
  readonly attempt_id: string;
  readonly attempt_complete: boolean;
  readonly score: number;
  readonly graduated: boolean;
  readonly rubric_version: string;
  readonly skill_scores: readonly EvaluatorSkillScore[];
  readonly question_results: readonly EvaluatorQuestionResult[];
  readonly critical_flags: EvaluatorCriticalFlags;
  readonly feedback: readonly string[];
  readonly xp_delta: number;
  readonly xp_balance: number;
  readonly best_score: number;
}

export type AssessmentResultViewModel = EvaluatorOutput;

/**
 * Thin adapter so the real OpenAPI contract can replace EvaluatorOutput cleanly.
 * Performs ZERO arithmetic or derived calculations.
 */
export function adaptEvaluatorResult(raw: EvaluatorOutput): AssessmentResultViewModel {
  return raw;
}
