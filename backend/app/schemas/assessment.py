"""Client-safe assessment contracts."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from app.schemas.progression import ProgressionResponse
from app.schemas.replay import Identifier, Position
from app.schemas.scenarios import VisibleCandle

QuestionType = Literal["categorical", "price_level", "price_zone", "risk_value", "position_size", "rationale_checklist"]
DecimalString = Annotated[StrictStr, Field(max_length=64, pattern=r"^-?[0-9]+(?:\.[0-9]+)?$")]
Integer = Annotated[StrictInt, Field(ge=0, le=10**18)]
TextAnswer = Annotated[StrictStr, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")]


class ZoneAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    low: DecimalString
    high: DecimalString


Answer = TextAnswer | Integer | ZoneAnswer | Annotated[list[TextAnswer], Field(min_length=1, max_length=20)]


class StartAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    retryFromAttemptId: UUID | None = None


class AssessmentPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: Position


class QuestionCommand(AssessmentPosition):
    questionId: Identifier


class SubmitQuestion(QuestionCommand):
    idempotencyKey: UUID
    answer: Answer


class AssessmentHint(QuestionCommand):
    idempotencyKey: UUID


class AssessmentEntry(ProgressionResponse):
    activeAttemptId: UUID | None
    lastCompletedAttemptId: UUID | None
    retryFromAttemptId: UUID | None
    contentInstalled: bool


class AssessmentState(BaseModel):
    attemptId: UUID
    status: Literal["in_progress", "submitted", "evaluated", "completed", "invalidated"]
    position: Position
    caseIndex: int | None
    totalCases: Literal[3] = 3
    questionId: Identifier | None
    promptId: Identifier | None
    prompt: str | None
    answerFormat: QuestionType | None
    answerOptions: tuple[str, ...] = ()
    visibleCandles: list[VisibleCandle]
    submitted: bool
    hintsRemaining: int
    activeHintText: str | None
    allowedActions: list[Literal["submit", "hint", "advance", "evaluate"]]
    rewardsPending: bool
    invalidationReason: Literal["invalid_assessment_content"] | None = None
    invalidatedAt: datetime | None = None
