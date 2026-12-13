"""Read-only projections of persisted progression, unlocks, and assessment receipts."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app import repositories as repo
from app.domain.level1.contracts import RUBRIC_WEIGHTS, EvaluationResponse
from app.schemas.learner_views import (
    AssessmentResultView, CodexView, CriticalCheckView, ProfileView, QuestionResultView, SkillScoreView,
)
from app.schemas.progression import ProgressionState
from app.schemas.replay import Identifier
from app.services.rewards import RewardOutcome


class ApprovedCodexContent(BaseModel):
    """Content installed by trusted startup code after editorial approval."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)
    summary: str = Field(min_length=1, max_length=4000)
    body: str = Field(min_length=1, max_length=64_000)


class QuestionResultRelease(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    blueprint_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    question_ids: frozenset[Identifier]


class LearnerPublication(BaseModel):
    """Trusted deployment approvals. The default publishes no optional content."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    market_foundations: ApprovedCodexContent | None = None
    question_results: tuple[QuestionResultRelease, ...] = ()

    def released_questions(self, digest: str) -> frozenset[str]:
        return frozenset(question for release in self.question_results if release.blueprint_digest == digest
                         for question in release.question_ids)


class ViewUnavailable(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        super().__init__(detail)


def profile_view(session: Session, user_id: UUID) -> ProfileView:
    progress, balance = repo.get_profile_view_state(session, user_id)
    stages = sorted(progress.completed_stages) if progress is not None else []
    graduated = progress.graduated if progress is not None else False
    return ProfileView(
        id=user_id, xpBalance=balance, state=progress.state if progress is not None else ProgressionState.NOT_STARTED,
        completedStages=stages, completedStagesCount=len(stages),
        tutorialCompleted=progress.tutorial_completed if progress is not None else False,
        bestAssessmentScore=progress.best_score if progress is not None else None,
        graduated=graduated, badgeUnlocked=graduated,
    )


def codex_view(session: Session, user_id: UUID, publication: LearnerPublication) -> CodexView:
    graduation, unlocked_at = repo.get_market_foundations_view_state(session, user_id)
    graduated = graduation is True
    unlocked = graduated and unlocked_at is not None
    content = publication.market_foundations if unlocked else None
    return CodexView(unlocked=unlocked, unlockedAt=unlocked_at if unlocked else None, badgeUnlocked=graduated,
                     contentAvailable=content is not None, summary=content.summary if content else None,
                     content=content.body if content else None)


def assessment_result_view(
    session: Session, user_id: UUID, attempt_id: UUID, publication: LearnerPublication,
) -> AssessmentResultView:
    attempt = repo.get_attempt(session, user_id, attempt_id)
    if attempt is None:
        raise ViewUnavailable(404, "Assessment attempt not found")
    if attempt.status != "completed" or attempt.result is None or attempt.reward_outcome is None:
        raise ViewUnavailable(409, "Final assessment result is unavailable")

    evaluation = EvaluationResponse.model_validate(attempt.result)
    outcome = RewardOutcome.model_validate(attempt.reward_outcome)
    # Fail closed on corrupt historical data without invoking grading or rewards.
    if (outcome.attempt_id != attempt.id or outcome.completed_at != attempt.completed_at
            or outcome.score != attempt.total_score or outcome.score != evaluation.score
            or outcome.passed is not attempt.passed or outcome.critical_flags != evaluation.critical_flags
            or set(evaluation.skill_scores) != set(RUBRIC_WEIGHTS)
            or set(evaluation.skill_feedback) != set(RUBRIC_WEIGHTS)):
        raise ViewUnavailable(503, "Assessment result storage unavailable")

    allowed_questions = publication.released_questions(attempt.scenario_set_version)
    questions = [
        QuestionResultView(questionId=row.question_id, skill=row.skill_dimension, marks=row.awarded_marks,
                           maxMarks=row.max_marks, correct=row.is_correct, reasonCode=row.reason_code)
        for row in evaluation.question_results if row.question_id in allowed_questions
    ]
    flags = outcome.critical_flags
    return AssessmentResultView(
        attemptId=attempt.id, totalScore=outcome.score, passed=outcome.passed,
        skillBreakdown=[SkillScoreView(skill=skill, marks=evaluation.skill_scores[skill], maxMarks=maximum)
                        for skill, maximum in RUBRIC_WEIGHTS.items()],
        questionResults=questions or None,
        criticalChecks=[
            CriticalCheckView(id="risk_budget_correct", label="Risk budget", passed=flags.risk_budget_correct),
            CriticalCheckView(id="risk_per_unit_correct", label="Risk per unit", passed=flags.risk_per_unit_correct),
            CriticalCheckView(id="max_position_size_correct", label="Maximum position size", passed=flags.max_position_size_correct),
        ],
        feedback=[evaluation.skill_feedback[skill] for skill in RUBRIC_WEIGHTS], rubricVersion=evaluation.rubric_version,
        xpDelta=outcome.xp_earned, xpBalance=outcome.xp_balance,
        previousBestScore=outcome.previous_best, bestScore=outcome.best_score,
        graduatedThisAttempt=outcome.graduated_this_attempt, graduated=outcome.graduated,
        codexUnlockedThisAttempt=outcome.market_foundations_unlocked_this_attempt,
        codexUnlocked=outcome.market_foundations_unlocked,
        badgeUnlockedThisAttempt=outcome.market_initiate_awarded_this_attempt,
        badgeUnlocked=outcome.market_initiate_entitled, completedAt=outcome.completed_at,
    )
