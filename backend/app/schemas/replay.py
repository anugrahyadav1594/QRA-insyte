from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr

from app.schemas.progression import ProgressionResponse
from app.schemas.scenarios import VisibleCandle

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Position = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
AnswerValue = StrictBool | Annotated[StrictInt, Field(ge=-(10**18), le=10**18)] | Annotated[
    StrictFloat, Field(allow_inf_nan=False, ge=-(10**18), le=10**18)
] | Annotated[StrictStr, Field(min_length=1, max_length=512, pattern=r"^[^\x00]+$")]


class ReplayAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: Position
    checkpointId: Identifier


class CheckpointAnswer(ReplayAction):
    idempotencyKey: UUID
    answer: Annotated[dict[Identifier, AnswerValue], Field(min_length=1, max_length=12)]


class AnswerField(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: Identifier
    kind: Literal["text", "number", "boolean", "choice"]
    choices: tuple[Annotated[str, Field(min_length=1, max_length=128)], ...] = Field(default=(), max_length=20)


class ReplayState(BaseModel):
    sessionId: UUID
    status: Literal["active", "completed"]
    stageNumber: int
    checkpointIndex: int
    promptId: Identifier
    explanation: str | None
    prompt: str | None
    answerFields: tuple[AnswerField, ...]
    visibleCandles: list[VisibleCandle]
    position: Position
    allowedActions: list[Literal["submit", "advance"]]
    submitted: bool
    feedbackCode: str | None
    feedbackMessage: str | None
    completed: bool
    progression: ProgressionResponse
