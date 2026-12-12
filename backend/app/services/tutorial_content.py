"""Immutable, server-installed tutorial manifests and evaluator contracts."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.replay import AnswerField, AnswerValue, Identifier
from app.schemas.scenarios import VisibleCandle


class Checkpoint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: Identifier
    prompt: str = Field(min_length=1, max_length=4000)
    answer_fields: tuple[AnswerField, ...] = Field(default=(), max_length=12)
    completion: Literal["acknowledge", "correct", "eligible"]
    reveal_through: int | None = Field(default=None, ge=0, lt=20_000)

    @model_validator(mode="after")
    def check_answer_contract(self):
        names = {field.name for field in self.answer_fields}
        if (self.completion == "acknowledge") != (not self.answer_fields) or len(names) != len(self.answer_fields):
            raise ValueError("Invalid checkpoint answer contract")
        if any((field.kind == "choice") != bool(field.choices) for field in self.answer_fields):
            raise ValueError("Choice fields require explicit choices")
        return self


class TutorialStage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    number: int = Field(ge=1, le=6)
    scenario_version_id: UUID
    explanation: str = Field(min_length=1, max_length=8000)
    initial_reveal_through: int = Field(ge=-1, lt=20_000)
    checkpoints: tuple[Checkpoint, ...] = Field(min_length=1, max_length=32)


class TutorialContent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stages: tuple[TutorialStage, ...] = Field(min_length=6, max_length=6)

    @model_validator(mode="after")
    def check_sequence(self):
        if tuple(stage.number for stage in self.stages) != (1, 2, 3, 4, 5, 6):
            raise ValueError("Expected the six sequential tutorial stages")
        seen = set()
        last_reveal = {}
        for stage in self.stages:
            end = stage.initial_reveal_through
            if end < last_reveal.get(stage.scenario_version_id, -1):
                raise ValueError("A stage cannot hide previously revealed candles of the same version")
            for checkpoint in stage.checkpoints:
                if checkpoint.id in seen:
                    raise ValueError("Checkpoint identifiers must be unique")
                seen.add(checkpoint.id)
                if checkpoint.reveal_through is not None:
                    if checkpoint.reveal_through <= end:
                        raise ValueError("Checkpoint reveal targets must strictly increase")
                    end = checkpoint.reveal_through
            last_reveal[stage.scenario_version_id] = end
        return self

    @property
    def version(self) -> str:
        return sha256(b"insyte-level1-replay-v1\0" + self.model_dump_json().encode()).hexdigest()


@dataclass(frozen=True)
class TutorialLibrary:
    current: TutorialContent | None = None
    archived: tuple[TutorialContent, ...] = ()

    def get(self, version: str) -> TutorialContent | None:
        return next((content for content in (self.current, *self.archived)
                     if content is not None and content.version == version), None)


@dataclass(frozen=True, repr=False)
class CheckpointContext:
    checkpoint: Checkpoint
    stage: int
    content_version: str
    scenario_version_id: UUID
    instrument: str
    timeframe: str
    visible_candles: tuple[VisibleCandle, ...]
    answer_key: dict
    grading_config: dict


class Evaluation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    correct: bool
    can_complete: bool
    feedback_code: Identifier | None = None
    public_feedback: str | None = Field(default=None, max_length=2000, pattern=r"^[^\x00]*$")
    validation_codes: tuple[Identifier, ...] = Field(default=(), max_length=16)


class CheckpointEvaluator(Protocol):
    def evaluate(self, context: CheckpointContext, answer: dict[str, AnswerValue]) -> Evaluation: ...
