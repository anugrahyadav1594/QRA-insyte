"""Trusted authored content and adapter for Sakshi's Level 1 evaluator."""

import json
from collections import Counter
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.level1.assessment import evaluate_assessment
from app.domain.level1.contracts import RUBRIC_TOTAL_MARKS, RUBRIC_WEIGHTS, EvaluationResponse, SkillDimension
from app.models import ScenarioVersion
from app.schemas.assessment import QuestionType
from app.schemas.replay import Identifier

EVALUATOR_VERSION = "level1-analytics-6f25a75"
CRITICAL = ("risk_budget", "risk_per_unit", "max_position_size")


class ContentError(ValueError):
    pass


class Authored(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Question(Authored):
    id: Identifier
    prompt: str = Field(min_length=1, max_length=4000)
    answer_format: QuestionType
    answer_options: tuple[str, ...] = Field(default=(), max_length=20)
    marks: Decimal = Field(gt=0, le=100, max_digits=18, decimal_places=12)
    skill: SkillDimension
    hint: str | None = Field(default=None, min_length=1, max_length=2000)
    reveal_through: int | None = Field(default=None, ge=0, lt=20_000)
    critical: Literal["risk_budget", "risk_per_unit", "max_position_size"] | None = None

    @model_validator(mode="after")
    def check_options(self):
        expects_options = self.answer_format in ("categorical", "rationale_checklist")
        if (bool(self.answer_options) != expects_options or len(set(self.answer_options)) != len(self.answer_options)
                or any(not item.strip() or len(item) > 128 for item in self.answer_options)):
            raise ValueError("Invalid authored answer options")
        return self


class CaseContent(Authored):
    scenario_id: UUID
    scenario_version_id: UUID
    initial_reveal_through: int = Field(ge=-1, lt=20_000)
    questions: tuple[Question, ...] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def check_reveals(self):
        boundary = self.initial_reveal_through
        for question in self.questions:
            if question.reveal_through is not None:
                if question.reveal_through <= boundary:
                    raise ValueError("Authored case reveals must increase")
                boundary = question.reveal_through
        return self


class CaseSlot(Authored):
    variants: tuple[CaseContent, ...] = Field(min_length=1, max_length=8)


class AssessmentContent(Authored):
    rubric_version: str = Field(min_length=1, max_length=128)
    evaluator_version: Literal[EVALUATOR_VERSION]
    slots: tuple[CaseSlot, ...] = Field(min_length=3, max_length=3)
    reuse_reason: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def require_review_labels(self):
        if not self.rubric_version.strip() or (self.reuse_reason is not None and not self.reuse_reason.strip()):
            raise ValueError("Missing rubric version or reuse reason")
        return self


class PinnedBlueprint(Authored):
    rubric_version: str = Field(min_length=1, max_length=128)
    evaluator_version: Literal[EVALUATOR_VERSION]
    cases: tuple[CaseContent, ...] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_weights(self):
        marks = Counter()
        seen = set()
        critical = set()
        if len({case.scenario_id for case in self.cases}) != 3:
            raise ValueError("Pinned cases must use three distinct scenario identities")
        for case in self.cases:
            for question in case.questions:
                if question.id in seen:
                    raise ValueError("Question IDs must be unique in the attempt")
                seen.add(question.id)
                marks[question.skill] += question.marks
                critical.add(question.critical)
        if marks != RUBRIC_WEIGHTS or not set(CRITICAL).issubset(critical):
            raise ValueError("Invalid blueprint skill weights or critical coverage")
        if not self.rubric_version.strip():
            raise ValueError("Missing rubric version")
        return self

    @property
    def version(self) -> str:
        data = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return sha256(("insyte-assessment-v1:" + data).encode("ascii")).hexdigest()


def evaluator_blueprint(pinned: PinnedBlueprint, scenarios: list[ScenarioVersion]) -> dict:
    cases = []
    for authored, scenario in zip(pinned.cases, scenarios, strict=True):
        config = scenario.grading_config.get("assessment_case")
        if not isinstance(config, dict):
            raise ContentError("Missing approved case configuration")
        answers = scenario.answer_key.get("assessment_questions", {})
        raw_questions = config.get("questions")
        if (not isinstance(answers, dict) or not isinstance(raw_questions, list)
                or len(raw_questions) != len(authored.questions)):
            raise ContentError("Invalid approved case configuration")
        questions = []
        for public, private in zip(authored.questions, raw_questions, strict=True):
            if not isinstance(private, dict):
                raise ContentError("Invalid approved question configuration")
            overrides = answers.get(public.id, {})
            if not isinstance(overrides, dict) or overrides.keys() & private.keys():
                raise ContentError("Conflicting approved question configuration")
            data = {**private, **overrides}
            if (data.get("question_id") != public.id or data.get("question_type") != public.answer_format
                    or data.get("skill_dimension") != public.skill.value
                    or Decimal(str(data.get("max_marks"))) != public.marks
                    or (data.get("critical_check") or data.get("metric")) != public.critical):
                raise ContentError("Question manifest disagrees with approved grading configuration")
            if public.answer_format in ("categorical", "rationale_checklist"):
                accepted = data.get("accepted_values" if public.answer_format == "categorical" else "checklist_items")
                if not isinstance(accepted, (dict, list)) or not set(accepted) <= set(public.answer_options):
                    raise ContentError("Authored options do not support the approved grading configuration")
            questions.append(data)
        if config.get("timeframe", scenario.timeframe) != scenario.timeframe:
            raise ContentError("Approved grading timeframe disagrees with the scenario")
        cases.append({**config, "scenario_version": str(scenario.id), "timeframe": scenario.timeframe,
                      "questions": questions})
    return {"cases": cases}


def evaluate_pinned(pinned: PinnedBlueprint, scenarios: list[ScenarioVersion], answers: dict) -> EvaluationResponse:
    # Match the upstream Decimal context explicitly across workers.
    with localcontext(Context(prec=28)):
        result = evaluate_assessment(blueprint=evaluator_blueprint(pinned, scenarios),
                                     submissions=answers, rubric_version=pinned.rubric_version)
        validate_result(pinned, result)
        return result


def validate_result(pinned: PinnedBlueprint, result: EvaluationResponse) -> None:
    if not isinstance(result, EvaluationResponse):
        raise ContentError("Invalid evaluator response")
    questions = {q.id: q for case in pinned.cases for q in case.questions}
    if (result.rubric_version != pinned.rubric_version
            or len(result.question_results) != len(questions)
            or set(result.skill_scores) != set(RUBRIC_WEIGHTS)
            or set(result.skill_feedback) != set(RUBRIC_WEIGHTS)):
        raise ContentError("Evaluator response does not match the pinned rubric")
    totals = dict.fromkeys(RUBRIC_WEIGHTS, Decimal(0))
    critical = {metric: [] for metric in CRITICAL}
    with localcontext(Context(prec=28)):
        for row in result.question_results:
            question = questions.pop(row.question_id, None)
            if (question is None or row.skill_dimension != question.skill or row.max_marks != question.marks
                    or not row.awarded_marks.is_finite() or not 0 <= row.awarded_marks <= row.max_marks):
                raise ContentError("Invalid evaluator question result")
            totals[question.skill] += row.awarded_marks
            if question.critical:
                critical[question.critical].append(row.is_correct)
        if (totals != result.skill_scores or sum(totals.values()) != result.score
                or not result.score.is_finite() or not 0 <= result.score <= RUBRIC_TOTAL_MARKS
                or any(getattr(result.critical_flags, metric + "_correct") is not all(values)
                       for metric, values in critical.items())):
            raise ContentError("Evaluator totals or critical flags do not reconcile")
