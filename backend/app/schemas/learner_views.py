"""Public projections of learner data. Scores and XP are decimal strings."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, PlainSerializer

from app.domain.level1.contracts import ReasonCode, SkillDimension
from app.schemas.progression import ProgressionState

ExactDecimal = Annotated[Decimal, Field(ge=0), PlainSerializer(lambda value: format(value, "f"), return_type=str,
                                                              when_used="json")]


class ProfileView(BaseModel):
    id: UUID
    xpBalance: ExactDecimal
    state: ProgressionState
    completedStages: list[int]
    completedStagesCount: int
    totalStages: Literal[6] = 6
    tutorialCompleted: bool
    bestAssessmentScore: ExactDecimal | None
    graduated: bool
    badgeUnlocked: bool
    badgeName: Literal["Market Initiate"] = "Market Initiate"


class CodexRequirements(BaseModel):
    minimumScore: Literal["80"] = "80"
    maximumScore: Literal["100"] = "100"
    requiredCriticalChecks: tuple[
        Literal["risk_budget_correct"], Literal["risk_per_unit_correct"], Literal["max_position_size_correct"]
    ] = ("risk_budget_correct", "risk_per_unit_correct", "max_position_size_correct")


class CodexView(BaseModel):
    id: Literal["market-foundations"] = "market-foundations"
    title: Literal["Market Foundations"] = "Market Foundations"
    unlocked: bool
    unlockedAt: datetime | None
    badgeUnlocked: bool
    badgeName: Literal["Market Initiate"] = "Market Initiate"
    unlockRequirements: CodexRequirements = Field(default_factory=CodexRequirements)
    contentAvailable: bool
    summary: str | None
    content: str | None


class SkillScoreView(BaseModel):
    skill: SkillDimension
    marks: ExactDecimal
    maxMarks: ExactDecimal


class QuestionResultView(SkillScoreView):
    questionId: str
    correct: bool
    reasonCode: ReasonCode


class CriticalCheckView(BaseModel):
    id: Literal["risk_budget_correct", "risk_per_unit_correct", "max_position_size_correct"]
    label: str
    passed: bool
    explanation: None = None


class AssessmentResultView(BaseModel):
    attemptId: UUID
    totalScore: ExactDecimal
    maxScore: Literal["100"] = "100"
    passed: bool
    skillBreakdown: list[SkillScoreView]
    questionResults: list[QuestionResultView] | None
    criticalChecks: list[CriticalCheckView]
    feedback: list[str]
    rubricVersion: str
    xpDelta: ExactDecimal
    xpBalance: ExactDecimal
    previousBestScore: ExactDecimal
    bestScore: ExactDecimal
    graduatedThisAttempt: bool
    graduated: bool
    codexUnlockedThisAttempt: bool
    codexUnlocked: bool
    badgeUnlockedThisAttempt: bool
    badgeUnlocked: bool
    badgeName: Literal["Market Initiate"] = "Market Initiate"
    completedAt: datetime
    retryAvailable: Literal[True] = True
