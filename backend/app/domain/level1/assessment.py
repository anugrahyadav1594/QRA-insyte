"""Three-case practical assessment evaluation and deterministic tolerance scoring.

Rules:
- Aggregate three cases totaling 100 marks using reviewed blueprint allocations.
- Raise ContentValidationError if case-level marks are missing or do not sum to 100.
- Price tolerance default: max(minimum_tick, 0.25 * ATR(14)) with frozen scenario ATR params.
- Return critical flags separately (risk_budget_correct, risk_per_unit_correct,
  max_position_size_correct).
- Keep awarded marks, correctness, and reason codes decoupled from explanatory feedback text.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from app.domain.level1.contracts import (
    RUBRIC_TOTAL_MARKS,
    RUBRIC_WEIGHTS,
    ContentValidationError,
    CriticalFlags,
    EvaluationResponse,
    PriceZone,
    QuestionResult,
    ReasonCode,
    RiskInputs,
    SkillDimension,
)
from app.domain.level1.risk import calculate_risk_metrics
from app.domain.level1.zones import evaluate_price_zone

_CRITICAL_METRICS = frozenset({"risk_budget", "risk_per_unit", "max_position_size"})
_REQUIRED_CASE_COUNT = 3


def compute_price_tolerance(
    minimum_tick: Decimal,
    atr_14: Decimal,
    *,
    atr_multiplier: Decimal = Decimal("0.25"),
) -> Decimal:
    """Return max(minimum_tick, 0.25 * atr_14) using Decimal-safe arithmetic."""
    if not minimum_tick.is_finite() or minimum_tick <= 0:
        raise ValueError("minimum_tick must be finite and positive")
    if not atr_14.is_finite() or atr_14 < 0:
        raise ValueError("atr_14 must be finite and non-negative")
    if not atr_multiplier.is_finite() or atr_multiplier <= 0:
        raise ValueError("atr_multiplier must be finite and positive")

    return max(minimum_tick, atr_multiplier * atr_14)


def _to_decimal(value: Any, *, allow_none: bool = False) -> Decimal | None:
    """Parse finite Decimal from int/str/Decimal without float coercion."""
    if value is None:
        return None if allow_none else Decimal("NaN")
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid Decimal value")
    if isinstance(value, float):
        raise ValueError("Float is not permitted; use Decimal or string")
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int | str):
        try:
            parsed = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    else:
        raise ValueError(f"Unsupported Decimal input type: {type(value).__name__}")

    if not parsed.is_finite():
        raise ValueError("Decimal value must be finite")
    return parsed


def _require_decimal(mapping: Mapping[str, Any], key: str, *, context: str) -> Decimal:
    """Extract a required finite Decimal field or raise ContentValidationError."""
    if key not in mapping or mapping[key] is None:
        raise ContentValidationError(f"Missing required field '{key}' in {context}")
    try:
        parsed = _to_decimal(mapping[key])
    except ValueError as exc:
        raise ContentValidationError(f"Invalid field '{key}' in {context}: {exc}") from exc
    assert parsed is not None
    return parsed


def _validate_blueprint(
    blueprint: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], set[str]]:
    """Validate 3-case blueprint structure, mark totals, rubric weights, and frozen metadata."""
    raw_cases = blueprint.get("cases")
    if not isinstance(raw_cases, list) or len(raw_cases) != _REQUIRED_CASE_COUNT:
        raise ContentValidationError(f"Blueprint must define exactly {_REQUIRED_CASE_COUNT} cases")

    case_total = Decimal("0")
    dimension_totals: dict[SkillDimension, Decimal] = dict.fromkeys(SkillDimension, Decimal("0"))
    seen_question_ids: set[str] = set()
    seen_critical_metrics: set[str] = set()
    validated_cases: list[dict[str, Any]] = []

    for idx, raw_case in enumerate(raw_cases):
        if not isinstance(raw_case, Mapping):
            raise ContentValidationError(f"Case at index {idx} must be a mapping")

        case_id = str(raw_case.get("case_id", "")).strip()
        if not case_id:
            raise ContentValidationError(f"Case at index {idx} is missing 'case_id'")

        scenario_version = raw_case.get("scenario_version")
        if scenario_version is not None and not str(scenario_version).strip():
            raise ContentValidationError(f"Case '{case_id}' has empty 'scenario_version'")

        timeframe = raw_case.get("timeframe")
        atr_timeframe = raw_case.get("atr_timeframe")
        if timeframe is not None and atr_timeframe is not None and timeframe != atr_timeframe:
            raise ContentValidationError(
                f"Case '{case_id}' ATR timeframe '{atr_timeframe}' "
                f"does not match scenario timeframe '{timeframe}'"
            )

        case_max_marks = _require_decimal(raw_case, "max_marks", context=f"case '{case_id}'")
        if case_max_marks <= 0:
            raise ContentValidationError(f"Case '{case_id}' max_marks must be positive")
        case_total += case_max_marks

        raw_questions = raw_case.get("questions")
        if not isinstance(raw_questions, list) or not raw_questions:
            raise ContentValidationError(f"Case '{case_id}' must define non-empty 'questions'")

        case_question_sum = Decimal("0")
        for q_idx, raw_q in enumerate(raw_questions):
            if not isinstance(raw_q, Mapping):
                raise ContentValidationError(
                    f"Question at index {q_idx} in case '{case_id}' must be a mapping"
                )

            q_id = str(raw_q.get("question_id", "")).strip()
            if not q_id:
                raise ContentValidationError(
                    f"Question at index {q_idx} in case '{case_id}' missing 'question_id'"
                )
            if q_id in seen_question_ids:
                raise ContentValidationError(f"Duplicate question_id '{q_id}' in blueprint")
            seen_question_ids.add(q_id)

            raw_dim = raw_q.get("skill_dimension")
            try:
                dim = SkillDimension(str(raw_dim))
            except ValueError as exc:
                raise ContentValidationError(
                    f"Question '{q_id}' has invalid skill_dimension: {raw_dim!r}"
                ) from exc

            q_max_marks = _require_decimal(raw_q, "max_marks", context=f"question '{q_id}'")
            if q_max_marks <= 0:
                raise ContentValidationError(f"Question '{q_id}' max_marks must be positive")

            case_question_sum += q_max_marks
            dimension_totals[dim] += q_max_marks

            critical_metric = raw_q.get("critical_check") or raw_q.get("metric")
            if critical_metric in _CRITICAL_METRICS:
                seen_critical_metrics.add(str(critical_metric))

        if case_question_sum != case_max_marks:
            raise ContentValidationError(
                f"Case '{case_id}' question marks ({case_question_sum}) "
                f"do not sum to case max_marks ({case_max_marks})"
            )

        validated_cases.append(dict(raw_case))

    if case_total != RUBRIC_TOTAL_MARKS:
        raise ContentValidationError(
            f"Total case marks ({case_total}) must equal {RUBRIC_TOTAL_MARKS}"
        )

    for dim, expected_weight in RUBRIC_WEIGHTS.items():
        if dimension_totals[dim] != expected_weight:
            raise ContentValidationError(
                f"Skill dimension '{dim}' marks ({dimension_totals[dim]}) "
                f"must equal {expected_weight}"
            )

    missing_critical = _CRITICAL_METRICS - seen_critical_metrics
    if missing_critical:
        raise ContentValidationError(
            f"Blueprint missing required critical check(s): {sorted(missing_critical)}"
        )

    return validated_cases, seen_critical_metrics


def _grade_categorical(
    question: Mapping[str, Any],
    submitted: Any,
    max_marks: Decimal,
) -> tuple[Decimal, bool, ReasonCode]:
    """Exact match against finite authored accepted values."""
    accepted = question.get("accepted_values")
    if not isinstance(accepted, Sequence) or isinstance(accepted, str | bytes) or not accepted:
        raise ContentValidationError(
            f"Categorical question '{question['question_id']}' missing accepted_values"
        )
    accepted_set = {str(item) for item in accepted}

    if submitted is None:
        return Decimal("0"), False, ReasonCode.INSUFFICIENT_DATA
    if not isinstance(submitted, str) or not submitted.strip():
        return Decimal("0"), False, ReasonCode.INVALID_INPUT

    if submitted in accepted_set:
        return max_marks, True, ReasonCode.EXACT_MATCH
    return Decimal("0"), False, ReasonCode.OUTSIDE_TOLERANCE


def _grade_price_level(
    question: Mapping[str, Any],
    case: Mapping[str, Any],
    submitted: Any,
    max_marks: Decimal,
) -> tuple[Decimal, bool, ReasonCode]:
    """Grade numeric price level against frozen tick/ATR(14) tolerance."""
    q_id = str(question["question_id"])
    expected_price = _require_decimal(question, "expected_price", context=f"question '{q_id}'")
    min_tick = (
        _require_decimal(question, "minimum_tick", context=f"question '{q_id}'")
        if "minimum_tick" in question
        else _require_decimal(case, "minimum_tick", context=f"case '{case['case_id']}'")
    )
    atr_14 = (
        _require_decimal(question, "atr_14", context=f"question '{q_id}'")
        if "atr_14" in question
        else _require_decimal(case, "atr_14", context=f"case '{case['case_id']}'")
    )
    atr_mult = (
        _require_decimal(question, "atr_multiplier", context=f"question '{q_id}'")
        if "atr_multiplier" in question
        else Decimal("0.25")
    )

    try:
        tolerance = compute_price_tolerance(min_tick, atr_14, atr_multiplier=atr_mult)
    except ValueError as exc:
        raise ContentValidationError(f"Invalid tolerance config in '{q_id}': {exc}") from exc

    max_deviation: Decimal | None = None
    if question.get("max_deviation") is not None:
        max_deviation = _require_decimal(question, "max_deviation", context=f"question '{q_id}'")
        if max_deviation <= tolerance:
            raise ContentValidationError(f"Question '{q_id}' max_deviation must exceed tolerance")

    if submitted is None:
        return Decimal("0"), False, ReasonCode.INSUFFICIENT_DATA
    try:
        submitted_price = _to_decimal(submitted)
    except ValueError:
        return Decimal("0"), False, ReasonCode.INVALID_INPUT
    if submitted_price is None or submitted_price <= 0:
        return Decimal("0"), False, ReasonCode.INVALID_INPUT

    deviation = abs(submitted_price - expected_price)
    if deviation == Decimal("0"):
        return max_marks, True, ReasonCode.EXACT_MATCH
    if deviation <= tolerance:
        return max_marks, True, ReasonCode.WITHIN_TOLERANCE
    if max_deviation is not None and deviation < max_deviation:
        ratio = (max_deviation - deviation) / (max_deviation - tolerance)
        return max_marks * ratio, False, ReasonCode.WITHIN_TOLERANCE
    return Decimal("0"), False, ReasonCode.OUTSIDE_TOLERANCE


def _grade_price_zone(
    question: Mapping[str, Any],
    submitted: Any,
    max_marks: Decimal,
) -> tuple[Decimal, bool, ReasonCode]:
    """Grade learner price interval via zones.evaluate_price_zone."""
    q_id = str(question["question_id"])
    raw_ref = question.get("reference_zone")
    if not isinstance(raw_ref, Mapping):
        raise ContentValidationError(f"Question '{q_id}' missing 'reference_zone'")

    ref_low = _require_decimal(raw_ref, "low", context=f"question '{q_id}' reference_zone")
    ref_high = _require_decimal(raw_ref, "high", context=f"question '{q_id}' reference_zone")
    max_width = _require_decimal(question, "max_width", context=f"question '{q_id}'")

    full_iou = (
        _require_decimal(question, "full_credit_iou", context=f"question '{q_id}'")
        if "full_credit_iou" in question
        else Decimal("0.50")
    )
    partial_iou = (
        _require_decimal(question, "partial_credit_iou", context=f"question '{q_id}'")
        if "partial_credit_iou" in question
        else Decimal("0.25")
    )
    partial_frac = (
        _require_decimal(question, "partial_credit_fraction", context=f"question '{q_id}'")
        if "partial_credit_fraction" in question
        else Decimal("0.50")
    )
    anchor = (
        _require_decimal(question, "reaction_cluster_anchor", context=f"question '{q_id}'")
        if question.get("reaction_cluster_anchor") is not None
        else None
    )
    max_dist = (
        _require_decimal(question, "max_cluster_distance", context=f"question '{q_id}'")
        if question.get("max_cluster_distance") is not None
        else None
    )

    if submitted is None:
        return Decimal("0"), False, ReasonCode.INSUFFICIENT_DATA
    if not isinstance(submitted, Mapping):
        return Decimal("0"), False, ReasonCode.INVALID_INPUT

    try:
        sub_low = _to_decimal(submitted.get("low"))
        sub_high = _to_decimal(submitted.get("high"))
    except ValueError:
        return Decimal("0"), False, ReasonCode.INVALID_INPUT
    if sub_low is None or sub_high is None:
        return Decimal("0"), False, ReasonCode.INVALID_INPUT

    try:
        zone_eval = evaluate_price_zone(
            PriceZone(low=sub_low, high=sub_high),
            PriceZone(low=ref_low, high=ref_high),
            max_width=max_width,
            full_credit_iou=full_iou,
            partial_credit_iou=partial_iou,
            partial_credit_fraction=partial_frac,
            reaction_cluster_anchor=anchor,
            max_cluster_distance=max_dist,
        )
    except ValueError as exc:
        raise ContentValidationError(f"Invalid zone config in '{q_id}': {exc}") from exc

    awarded = max_marks * zone_eval.awarded_fraction
    return awarded, zone_eval.awarded_fraction == Decimal("1"), zone_eval.reason_code


def _extract_risk_inputs(question: Mapping[str, Any], case: Mapping[str, Any]) -> RiskInputs:
    """Build explicit scenario RiskInputs without inferring missing assumptions."""
    q_id = str(question["question_id"])
    raw_risk = question.get("risk_inputs") or case.get("risk_inputs")
    if not isinstance(raw_risk, Mapping):
        raise ContentValidationError(f"Question '{q_id}' missing explicit 'risk_inputs'")

    try:
        lot_raw = raw_risk.get("lot_size")
        if lot_raw is None or isinstance(lot_raw, bool) or not isinstance(lot_raw, int):
            raise ContentValidationError(f"Question '{q_id}' risk_inputs missing integer lot_size")
        cost_raw = raw_risk.get("cost_per_unit", Decimal("0"))
        cost_dec = _to_decimal(cost_raw)
        assert cost_dec is not None
        return RiskInputs(
            account_equity=_require_decimal(
                raw_risk, "account_equity", context=f"'{q_id}' risk_inputs"
            ),
            permitted_risk_fraction=_require_decimal(
                raw_risk, "permitted_risk_fraction", context=f"'{q_id}' risk_inputs"
            ),
            entry_price=_require_decimal(raw_risk, "entry_price", context=f"'{q_id}' risk_inputs"),
            stop_price=_require_decimal(raw_risk, "stop_price", context=f"'{q_id}' risk_inputs"),
            lot_size=lot_raw,
            cost_per_unit=cost_dec,
        )
    except ValueError as exc:
        raise ContentValidationError(f"Invalid risk_inputs in '{q_id}': {exc}") from exc


def _grade_risk_question(
    question: Mapping[str, Any],
    case: Mapping[str, Any],
    submitted: Any,
    max_marks: Decimal,
) -> tuple[Decimal, bool, ReasonCode]:
    """Grade risk_budget, risk_per_unit, or integer max_position_size against risk.py."""
    q_id = str(question["question_id"])
    metric = str(question.get("metric", ""))
    if metric not in _CRITICAL_METRICS:
        raise ContentValidationError(f"Risk question '{q_id}' has invalid metric '{metric}'")

    risk_inputs = _extract_risk_inputs(question, case)
    try:
        ref_metrics = calculate_risk_metrics(risk_inputs)
    except ValueError as exc:
        raise ContentValidationError(f"Ungradable risk scenario in '{q_id}': {exc}") from exc

    if submitted is None:
        return Decimal("0"), False, ReasonCode.INSUFFICIENT_DATA

    if metric == "max_position_size":
        if isinstance(submitted, bool):
            return Decimal("0"), False, ReasonCode.INVALID_INPUT
        if isinstance(submitted, int):
            qty = submitted
        elif isinstance(submitted, str):
            try:
                dec_qty = Decimal(submitted)
            except InvalidOperation:
                return Decimal("0"), False, ReasonCode.INVALID_INPUT
            if not dec_qty.is_finite() or dec_qty != int(dec_qty):
                return Decimal("0"), False, ReasonCode.INVALID_INPUT
            qty = int(dec_qty)
        else:
            return Decimal("0"), False, ReasonCode.INVALID_INPUT

        if qty < 0:
            return Decimal("0"), False, ReasonCode.INVALID_INPUT

        allow_lower = bool(question.get("allow_lower_quantity", False))
        if qty == ref_metrics.max_position_size:
            return max_marks, True, ReasonCode.EXACT_MATCH
        if allow_lower and 0 <= qty < ref_metrics.max_position_size:
            return max_marks, True, ReasonCode.WITHIN_TOLERANCE
        return Decimal("0"), False, ReasonCode.OUTSIDE_TOLERANCE

    expected = ref_metrics.risk_budget if metric == "risk_budget" else ref_metrics.risk_per_unit
    tolerance = (
        _require_decimal(question, "tolerance", context=f"question '{q_id}'")
        if question.get("tolerance") is not None
        else Decimal("0")
    )
    if tolerance < 0:
        raise ContentValidationError(f"Question '{q_id}' tolerance must be non-negative")

    try:
        submitted_val = _to_decimal(submitted)
    except ValueError:
        return Decimal("0"), False, ReasonCode.INVALID_INPUT
    if submitted_val is None or submitted_val <= 0:
        return Decimal("0"), False, ReasonCode.INVALID_INPUT

    diff = abs(submitted_val - expected)
    if diff == Decimal("0"):
        return max_marks, True, ReasonCode.EXACT_MATCH
    if diff <= tolerance:
        return max_marks, True, ReasonCode.WITHIN_TOLERANCE
    return Decimal("0"), False, ReasonCode.OUTSIDE_TOLERANCE


def _grade_rationale_checklist(
    question: Mapping[str, Any],
    submitted: Any,
    max_marks: Decimal,
) -> tuple[Decimal, bool, ReasonCode]:
    """Grade decision rationale deterministically against finite authored checklist items."""
    q_id = str(question["question_id"])
    raw_items = question.get("checklist_items")
    if not isinstance(raw_items, Mapping) or not raw_items:
        raise ContentValidationError(f"Rationale question '{q_id}' missing 'checklist_items'")

    item_weights: dict[str, Decimal] = {}
    for item_id, raw_weight in raw_items.items():
        weight = _to_decimal(raw_weight)
        if weight is None or weight <= 0:
            raise ContentValidationError(
                f"Checklist item '{item_id}' in '{q_id}' must have positive weight"
            )
        item_weights[str(item_id)] = weight

    if sum(item_weights.values(), Decimal("0")) != max_marks:
        raise ContentValidationError(
            f"Checklist item weights in '{q_id}' must sum to max_marks ({max_marks})"
        )

    if submitted is None:
        return Decimal("0"), False, ReasonCode.INSUFFICIENT_DATA
    if not isinstance(submitted, Sequence) or isinstance(submitted, str | bytes):
        return Decimal("0"), False, ReasonCode.INVALID_INPUT

    selected = {str(item) for item in submitted}
    if not selected:
        return Decimal("0"), False, ReasonCode.INSUFFICIENT_DATA

    matched_keys = selected & item_weights.keys()
    if not matched_keys:
        return Decimal("0"), False, ReasonCode.OUTSIDE_TOLERANCE

    awarded = sum((item_weights[k] for k in matched_keys), Decimal("0"))
    if matched_keys == item_weights.keys():
        return awarded, True, ReasonCode.EXACT_MATCH
    return awarded, False, ReasonCode.WITHIN_TOLERANCE


def _grade_rationale_with_distractors(
    question: Mapping[str, Any], submitted: Any, max_marks: Decimal,
) -> tuple[Decimal, bool, ReasonCode]:
    """Grade a version-two checklist with an explicit set of allowed distractors."""
    required = question.get("checklist_items")
    distractors = question.get("checklist_distractors")
    if (not isinstance(required, Mapping) or not required or not isinstance(distractors, Mapping)
            or required.keys() & distractors.keys()
            or any(not isinstance(item, str) or not item.strip() for item in (*required, *distractors))):
        raise ContentValidationError("Invalid version-two checklist options")
    try:
        weights = {item: _to_decimal(weight) for item, weight in required.items()}
        penalties = {item: _to_decimal(penalty) if penalty is not None else max_marks / len(required)
                     for item, penalty in distractors.items()}
    except ValueError as exc:
        raise ContentValidationError("Invalid version-two checklist marks or penalties") from exc
    if (any(weight is None or weight <= 0 for weight in (*weights.values(), *penalties.values()))
            or sum(weights.values(), Decimal(0)) != max_marks):
        raise ContentValidationError("Invalid version-two checklist marks or penalties")
    if submitted is None:
        return Decimal(0), False, ReasonCode.INSUFFICIENT_DATA
    if (not isinstance(submitted, Sequence) or isinstance(submitted, str | bytes)
            or any(not isinstance(item, str) or (item not in required and item not in distractors)
                   for item in submitted)):
        return Decimal(0), False, ReasonCode.INVALID_INPUT
    selected = set(submitted)
    if not selected:
        return Decimal(0), False, ReasonCode.INSUFFICIENT_DATA
    if selected == required.keys():
        return max_marks, True, ReasonCode.EXACT_MATCH
    earned = sum((weights[item] for item in sorted(selected & required.keys())), Decimal(0))
    deducted = sum((penalties[item] for item in sorted(selected & distractors.keys())), Decimal(0))
    # An extremely small authored deduction must still keep a nonexact answer below full marks.
    awarded = max(Decimal(0), min(earned - deducted, max_marks.next_minus()))
    reason = ReasonCode.WITHIN_TOLERANCE if awarded else ReasonCode.OUTSIDE_TOLERANCE
    return awarded, False, reason


def _build_skill_feedback(
    skill_scores: Mapping[SkillDimension, Decimal],
    question_results: Sequence[QuestionResult],
) -> dict[SkillDimension, str]:
    """Generate concise deterministic feedback decoupled from grading calculations."""
    feedback: dict[SkillDimension, str] = {}
    for dim in SkillDimension:
        max_weight = RUBRIC_WEIGHTS[dim]
        score = skill_scores[dim]
        dim_reasons = {r.reason_code for r in question_results if r.skill_dimension == dim}

        if score == max_weight:
            feedback[dim] = f"{dim.value}: strong execution ({score}/{max_weight})."
        elif ReasonCode.INVALID_INPUT in dim_reasons:
            feedback[dim] = (
                f"{dim.value}: invalid input detected ({score}/{max_weight}); check values."
            )
        elif ReasonCode.INSUFFICIENT_DATA in dim_reasons:
            feedback[dim] = f"{dim.value}: incomplete response ({score}/{max_weight})."
        else:
            feedback[dim] = (
                f"{dim.value}: needs review ({score}/{max_weight}); revisit authored criteria."
            )
    return feedback


def evaluate_assessment(
    *,
    blueprint: dict[str, Any],
    submissions: dict[str, Any],
    rubric_version: str,
    checklist_deductions: bool = False,
) -> EvaluationResponse:
    """Deterministically evaluate a three-case Level 1 assessment attempt."""
    if not rubric_version.strip():
        raise ContentValidationError("rubric_version must not be empty")
    if checklist_deductions and not rubric_version.endswith("-checklist-v2"):
        raise ContentValidationError("Checklist deductions require a version-two rubric")

    cases, _ = _validate_blueprint(blueprint)

    skill_scores: dict[SkillDimension, Decimal] = dict.fromkeys(SkillDimension, Decimal("0"))
    question_results: list[QuestionResult] = []
    critical_outcomes: dict[str, list[bool]] = {metric: [] for metric in _CRITICAL_METRICS}

    for case in cases:
        for question in case["questions"]:
            q_id = str(question["question_id"])
            dim = SkillDimension(str(question["skill_dimension"]))
            max_marks = _require_decimal(question, "max_marks", context=f"question '{q_id}'")
            q_type = str(question.get("question_type", ""))
            submitted = submissions.get(q_id)

            if q_type == "categorical":
                awarded, is_correct, reason = _grade_categorical(question, submitted, max_marks)
            elif q_type == "price_level":
                awarded, is_correct, reason = _grade_price_level(
                    question, case, submitted, max_marks
                )
            elif q_type == "price_zone":
                awarded, is_correct, reason = _grade_price_zone(question, submitted, max_marks)
            elif q_type in {"risk_value", "position_size"}:
                awarded, is_correct, reason = _grade_risk_question(
                    question, case, submitted, max_marks
                )
            elif q_type == "rationale_checklist":
                grade = _grade_rationale_with_distractors if checklist_deductions else _grade_rationale_checklist
                awarded, is_correct, reason = grade(question, submitted, max_marks)
            else:
                raise ContentValidationError(
                    f"Unsupported question_type '{q_type}' on question '{q_id}'"
                )

            awarded = min(max(awarded, Decimal("0")), max_marks)
            skill_scores[dim] += awarded

            question_results.append(
                QuestionResult(
                    question_id=q_id,
                    skill_dimension=dim,
                    awarded_marks=awarded,
                    max_marks=max_marks,
                    is_correct=is_correct,
                    reason_code=reason,
                )
            )

            critical_key = question.get("critical_check") or question.get("metric")
            if critical_key in _CRITICAL_METRICS:
                critical_outcomes[str(critical_key)].append(is_correct)

    for dim in SkillDimension:
        skill_scores[dim] = min(skill_scores[dim], RUBRIC_WEIGHTS[dim])

    total_score = min(sum(skill_scores.values(), Decimal("0")), RUBRIC_TOTAL_MARKS)

    critical_flags = CriticalFlags(
        risk_budget_correct=all(critical_outcomes["risk_budget"]),
        risk_per_unit_correct=all(critical_outcomes["risk_per_unit"]),
        max_position_size_correct=all(critical_outcomes["max_position_size"]),
    )

    return EvaluationResponse(
        score=total_score,
        skill_scores=skill_scores,
        question_results=question_results,
        critical_flags=critical_flags,
        skill_feedback=_build_skill_feedback(skill_scores, question_results),
        rubric_version=rubric_version,
    )
