from typing import Literal
from enum import StrEnum
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

class ProgressionState(StrEnum):
    NOT_STARTED = "not_started"
    TUTORIAL_IN_PROGRESS = "tutorial_in_progress"
    TUTORIAL_COMPLETED = "tutorial_completed"
    ASSESSMENT_AVAILABLE = "assessment_available"
    ASSESSMENT_IN_PROGRESS = "assessment_in_progress"
    GRADUATED = "graduated"


class StartTutorialRequest(BaseModel):
    """This action accepts an empty object; all progression values are server-owned."""

    model_config = ConfigDict(extra="forbid")


class StageSummary(BaseModel):
    number: int = Field(ge=1, le=6)
    title: str
    objective: str
    status: Literal["locked", "current", "completed"]


class ProgressionResponse(BaseModel):
    # Monetary and score values serialize as decimal strings.
    levelId: Literal[1] = 1
    state: ProgressionState
    stages: list[StageSummary] = Field(min_length=6, max_length=6)
    completedStages: list[int]
    completedStagesCount: int = Field(ge=0, le=6)
    currentStage: int | None = Field(ge=1, le=6)
    totalStages: Literal[6] = 6
    tutorialCompleted: bool
    assessmentEligible: bool
    assessmentLockReason: Literal["tutorial_incomplete", "assessment_in_progress", "assessment_not_available"] | None
    bestScore: Decimal | None = Field(ge=0, le=100)
    graduated: bool
    xpBalance: Decimal = Field(ge=0)
    learningObjective: str = "Understand charts, market structure, price levels, breakouts and risk management."
    estimatedDurationMinutes: Literal[24] = 24
