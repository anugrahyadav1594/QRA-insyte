"""Trusted authored content and adapter for Sakshi's Level 1 evaluator."""

import json
from collections import Counter
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.level1.assessment import evaluate_assessment
from app.domain.level1.contracts import (
    RUBRIC_TOTAL_MARKS, RUBRIC_WEIGHTS, ContentValidationError, CriticalFlags, EvaluationResponse, RiskInputs, SkillDimension,
)
from app.domain.level1.risk import calculate_risk_metrics
from app.models import ScenarioVersion
from app.schemas.assessment import QuestionType, ZoneAnswer
from app.schemas.replay import Identifier
from app.services.assessment_precision import (
    ContentError, NumericInputError, Precision, authored_amount, grading_decimal, lot_size, nearest_grid_value,
    normalize_percentage, precision_for, risk_inputs, validate_numeric_answer,
)

EVALUATOR_VERSION = "level1-analytics-6f25a75"
CHECKLIST_EVALUATOR_VERSION = "level1-analytics-6f25a75-checklist-v2"
RUBRIC_V2_SUFFIX = "-checklist-v2"
CRITICAL = ("risk_budget", "risk_per_unit", "max_position_size")


class EvaluationError(ValueError):
    """An evaluator response failed its contract."""


def assessment_passed(score: Decimal, flags: CriticalFlags) -> bool:
    return score >= Decimal("80") and all(flags.model_dump().values())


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
    evaluator_version: Literal[EVALUATOR_VERSION, CHECKLIST_EVALUATOR_VERSION]
    slots: tuple[CaseSlot, ...] = Field(min_length=3, max_length=3)
    reuse_reason: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def require_review_labels(self):
        if not self.rubric_version.strip() or (self.reuse_reason is not None and not self.reuse_reason.strip()):
            raise ValueError("Missing rubric version or reuse reason")
        _check_versions(self.rubric_version, self.evaluator_version)
        return self


class PinnedBlueprint(Authored):
    rubric_version: str = Field(min_length=1, max_length=128)
    evaluator_version: Literal[EVALUATOR_VERSION, CHECKLIST_EVALUATOR_VERSION]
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
        _check_versions(self.rubric_version, self.evaluator_version)
        return self

    @property
    def version(self) -> str:
        data = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return sha256(("insyte-assessment-v1:" + data).encode("ascii")).hexdigest()


def _check_versions(rubric: str, evaluator: str) -> None:
    if rubric.endswith(RUBRIC_V2_SUFFIX) != (evaluator == CHECKLIST_EVALUATOR_VERSION):
        raise ContentError("Checklist rubric and evaluator versions do not match")


def _question_with_key(private: dict, key: dict, question_id: str) -> dict:
    if not isinstance(private, dict):
        raise ContentError("Invalid approved question configuration")
    overrides = key.get(question_id, {})
    if not isinstance(overrides, dict) or overrides.keys() & private.keys():
        raise ContentError("Conflicting approved question configuration")
    return {**private, **overrides}


def validate_learner_numeric(question: Question, scenario: ScenarioVersion, index: int, answer) -> None:
    units = precision_for(scenario.grading_config)
    lot = 1
    if question.answer_format == "position_size":
        try:
            config = scenario.grading_config["assessment_case"]
            keys = scenario.answer_key.get("assessment_questions", {})
            private = _question_with_key(config["questions"][index], keys, question.id)
            if private["question_id"] != question.id:
                raise ContentError("Pinned question does not match its configured lot size")
            lot = lot_size(private, config)
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ContentError("Missing approved position sizing configuration") from None
    validate_numeric_answer(question.answer_format, question.critical, answer, units, lot)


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
            data = _question_with_key(private, answers, public.id)
            if (data.get("question_id") != public.id or data.get("question_type") != public.answer_format
                    or data.get("skill_dimension") != public.skill.value
                    or grading_decimal(data.get("max_marks")) != public.marks
                    or (data.get("critical_check") or data.get("metric")) != public.critical):
                raise ContentError("Question manifest disagrees with approved grading configuration")
            if public.answer_format in ("categorical", "rationale_checklist"):
                accepted = data.get("accepted_values" if public.answer_format == "categorical" else "checklist_items")
                container = list if public.answer_format == "categorical" else dict
                if (not isinstance(accepted, container) or not accepted
                        or any(not isinstance(item, str) or item not in public.answer_options for item in accepted)):
                    raise ContentError("Authored options do not support the approved grading configuration")
                if public.answer_format == "rationale_checklist":
                    for weight in accepted.values():
                        grading_decimal(weight)
            if public.answer_format == "rationale_checklist" and pinned.evaluator_version == CHECKLIST_EVALUATOR_VERSION:
                distractors = data.get("checklist_distractors")
                if not isinstance(distractors, dict) or set(distractors) != set(public.answer_options) - set(accepted):
                    raise ContentError("Checklist distractors do not match the authored options")
            if public.answer_format in ("risk_value", "position_size"):
                data["risk_inputs"] = normalize_percentage(risk_inputs(data, config))
            questions.append(data)
        if config.get("timeframe", scenario.timeframe) != scenario.timeframe:
            raise ContentError("Approved grading timeframe disagrees with the scenario")
        cases.append({**config, "scenario_version": str(scenario.id), "timeframe": scenario.timeframe,
                      "questions": questions})
    return {"cases": cases}


def _evaluate(pinned: PinnedBlueprint, blueprint: dict, answers: dict) -> EvaluationResponse:
    try:
        result = evaluate_assessment(blueprint=blueprint, submissions=answers, rubric_version=pinned.rubric_version,
                                     checklist_deductions=pinned.evaluator_version == CHECKLIST_EVALUATOR_VERSION)
    except ContentValidationError:
        raise ContentError("Pinned grading configuration cannot be evaluated") from None
    validate_result(pinned, result)
    return result


def evaluate_pinned(pinned: PinnedBlueprint, scenarios: list[ScenarioVersion], answers: dict) -> EvaluationResponse:
    # Match the upstream Decimal context explicitly across workers.
    with localcontext(Context(prec=28)):
        try:
            blueprint = evaluator_blueprint(pinned, scenarios)
        except (ContentError, NumericInputError):
            raise ContentError("Pinned grading configuration is invalid") from None
        return _evaluate(pinned, blueprint, answers)


def _optional_parameters(data: dict, fields: tuple[str, ...]) -> None:
    for field in fields:
        if data.get(field) is not None:
            grading_decimal(data[field])


def _probe(question: Question, private: dict, case: dict, units: Precision):
    format_ = question.answer_format
    metric = private.get("metric")
    lot = 1
    if format_ not in ("risk_value", "position_size") and (metric is not None or question.critical is not None):
        raise ContentError("Critical calculations must be mapped to a corresponding risk question")
    if format_ == "categorical":
        accepted = private["accepted_values"]
        if len(set(accepted)) != len(accepted):
            raise ContentError("Duplicate authored accepted choices")
        return accepted[0]
    if format_ == "rationale_checklist":
        for weight in private["checklist_items"].values():
            grading_decimal(weight)
        for penalty in private.get("checklist_distractors", {}).values():
            if penalty is not None:
                grading_decimal(penalty)
        return list(private["checklist_items"])
    if format_ == "price_level":
        grid = units.increment("price")
        tick = grading_decimal(private.get("minimum_tick", case.get("minimum_tick")))
        if tick != grid:
            raise ContentError("Authored tolerance tick disagrees with the instrument")
        grading_decimal(private.get("atr_14", case.get("atr_14")))
        _optional_parameters(private, ("atr_multiplier", "max_deviation"))
        answer = format(authored_amount(private["expected_price"], grid), "f")
    elif format_ == "price_zone":
        grid = units.increment("price")
        ref = private["reference_zone"]
        answer = {"low": format(authored_amount(ref["low"], grid), "f"),
                  "high": format(authored_amount(ref["high"], grid), "f")}
        grading_decimal(private["max_width"])
        _optional_parameters(private, ("full_credit_iou", "partial_credit_iou", "partial_credit_fraction",
                                       "reaction_cluster_anchor", "max_cluster_distance"))
    else:
        allowed = {"max_position_size"} if format_ == "position_size" else {"risk_budget", "risk_per_unit"}
        if (metric not in allowed or question.critical != metric or question.skill != SkillDimension.POSITION_SIZING_RISK
                or ("allow_lower_quantity" in private and type(private["allow_lower_quantity"]) is not bool)):
            raise ContentError("Invalid authored risk question mapping")
        raw = risk_inputs(private, case)
        lot = lot_size(private, case)
        grid = units.increment("price")
        currency = units.increment("currency")
        fraction = authored_amount(raw["permitted_risk_fraction"], Decimal("0.000001"))
        cost = grading_decimal(raw.get("cost_per_unit", 0))
        if cost:
            authored_amount(cost, units.increment("risk_per_unit"))
        risk = calculate_risk_metrics(RiskInputs(
            account_equity=authored_amount(raw["account_equity"], currency),
            permitted_risk_fraction=fraction,
            entry_price=authored_amount(raw["entry_price"], grid),
            stop_price=authored_amount(raw["stop_price"], grid),
            lot_size=lot, cost_per_unit=cost,
        ))
        _optional_parameters(private, ("tolerance",))
        if metric == "max_position_size":
            answer = risk.max_position_size
        else:
            increment = currency if metric == "risk_budget" else units.increment("risk_per_unit")
            target = risk.risk_budget if metric == "risk_budget" else risk.risk_per_unit
            answer = format(nearest_grid_value(target, increment), "f")
    value = ZoneAnswer.model_validate(answer) if format_ == "price_zone" else answer
    validate_numeric_answer(format_, metric, value, units, lot)
    return answer


def preflight(pinned: PinnedBlueprint, scenarios: list[ScenarioVersion]) -> None:
    """Exercise every actual grading branch with private, policy-valid reference probes."""
    with localcontext(Context(prec=28)):
        try:
            blueprint = evaluator_blueprint(pinned, scenarios)
            probes = {}
            for authored, scenario, case in zip(pinned.cases, scenarios, blueprint["cases"], strict=True):
                units = precision_for(scenario.grading_config)
                grading_decimal(case["max_marks"])
                for question, private in zip(authored.questions, case["questions"], strict=True):
                    if (pinned.evaluator_version == EVALUATOR_VERSION
                            and question.answer_format == "rationale_checklist"
                            and ("checklist_distractors" in private
                                 or set(question.answer_options) != set(private["checklist_items"]))):
                        raise ContentError("New checklist assignments with distractors require version two")
                    probes[question.id] = _probe(question, private, case, units)
        except (ValueError, ArithmeticError, TypeError, KeyError):
            raise ContentError("Invalid authored assessment configuration or units") from None
        result = _evaluate(pinned, blueprint, probes)
        if not all(row.is_correct for row in result.question_results):
            raise ContentError("Approved grading references cannot be answered on the configured input grid")


def validate_result(pinned: PinnedBlueprint, result: EvaluationResponse) -> None:
    if not isinstance(result, EvaluationResponse):
        raise EvaluationError("Invalid evaluator response")
    questions = {q.id: q for case in pinned.cases for q in case.questions}
    if (result.rubric_version != pinned.rubric_version
            or len(result.question_results) != len(questions)
            or set(result.skill_scores) != set(RUBRIC_WEIGHTS)
            or set(result.skill_feedback) != set(RUBRIC_WEIGHTS)):
        raise EvaluationError("Evaluator response does not match the pinned rubric")
    totals = dict.fromkeys(RUBRIC_WEIGHTS, Decimal(0))
    critical = {metric: [] for metric in CRITICAL}
    with localcontext(Context(prec=28)):
        for row in result.question_results:
            question = questions.pop(row.question_id, None)
            if (question is None or row.skill_dimension != question.skill or row.max_marks != question.marks
                    or not row.awarded_marks.is_finite() or not 0 <= row.awarded_marks <= row.max_marks):
                raise EvaluationError("Invalid evaluator question result")
            totals[question.skill] += row.awarded_marks
            if question.critical:
                critical[question.critical].append(row.is_correct)
        if (totals != result.skill_scores or sum(totals.values()) != result.score
                or not result.score.is_finite() or not 0 <= result.score <= RUBRIC_TOTAL_MARKS
                or any(getattr(result.critical_flags, metric + "_correct") is not all(values)
                       for metric, values in critical.items())):
            raise EvaluationError("Evaluator totals or critical flags do not reconcile")
