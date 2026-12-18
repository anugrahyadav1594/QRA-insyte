import type { AssessmentResult } from '@insyte/api-client';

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

export function adaptApiAssessmentResult(res: AssessmentResult): AssessmentResultViewModel {
  const byId = new Map(res.criticalChecks.map((c) => [c.id, c]));
  const rbExp = byId.get('risk_budget_correct')?.explanation;
  const rpuExp = byId.get('risk_per_unit_correct')?.explanation;
  const mpsExp = byId.get('max_position_size_correct')?.explanation;
  return {
    attempt_id: res.attemptId,
    attempt_complete: true,
    score: Number(res.totalScore),
    graduated: res.graduated,
    rubric_version: res.rubricVersion,
    skill_scores: res.skillBreakdown.map((s) => ({
      skill: s.skill,
      score: Number(s.marks),
      max_score: Number(s.maxMarks),
    })),
    question_results: (res.questionResults ?? []).map((q) => ({
      id: q.questionId,
      awarded: Number(q.marks),
      max: Number(q.maxMarks),
      correctness: q.correct ? 'correct' : 'incorrect',
      reason_code: q.reasonCode,
    })),
    critical_flags: {
      risk_budget_correct: byId.get('risk_budget_correct')?.passed ?? false,
      risk_per_unit_correct: byId.get('risk_per_unit_correct')?.passed ?? false,
      max_position_size_correct: byId.get('max_position_size_correct')?.passed ?? false,
      explanations: {
        ...(typeof rbExp === 'string' ? { risk_budget: rbExp } : {}),
        ...(typeof rpuExp === 'string' ? { risk_per_unit: rpuExp } : {}),
        ...(typeof mpsExp === 'string' ? { max_position_size: mpsExp } : {}),
      },
    },
    feedback: res.feedback,
    xp_delta: Number(res.xpDelta),
    xp_balance: Number(res.xpBalance),
    best_score: Number(res.bestScore),
  };
}
