"""Unit, tolerance, aggregation, critical-flag, and fixture tests for Level 1 assessment."""

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.domain.level1.assessment import compute_price_tolerance, evaluate_assessment
from app.domain.level1.breakouts import classify_breakout
from app.domain.level1.contracts import (
    RUBRIC_TOTAL_MARKS,
    RUBRIC_WEIGHTS,
    ContentValidationError,
    OHLCBar,
    PriceZone,
    ReasonCode,
    SkillDimension,
)
from app.domain.level1.market_structure import classify_market_structure

_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "packages"
    / "scenario-fixtures"
    / "level1"
    / "three_case_reference_fixture.json"
)


def _load_fixture() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
    return data


def test_compute_price_tolerance_atr_and_tick_floor() -> None:
    """Price tolerance returns max(minimum_tick, 0.25 * atr_14) and validates inputs."""
    assert compute_price_tolerance(Decimal("0.05"), Decimal("4.00")) == Decimal("1.00")
    assert compute_price_tolerance(Decimal("0.50"), Decimal("1.00")) == Decimal("0.50")
    assert compute_price_tolerance(Decimal("0.10"), Decimal("0")) == Decimal("0.10")

    with pytest.raises(ValueError, match="minimum_tick"):
        compute_price_tolerance(Decimal("0"), Decimal("4.00"))
    with pytest.raises(ValueError, match="atr_14"):
        compute_price_tolerance(Decimal("0.05"), Decimal("-1.00"))
    with pytest.raises(ValueError, match="minimum_tick"):
        compute_price_tolerance(Decimal("NaN"), Decimal("4.00"))


def test_price_level_tolerance_boundary_inside_outside_and_linear_partial() -> None:
    """Verify exact boundary, just-inside, just-outside, tick floor, and linear partial marks."""
    fixture = _load_fixture()
    blueprint = copy.deepcopy(fixture["blueprint"])
    subs = copy.deepcopy(fixture["perfect_submissions"])

    # Case 2 c2_stop: expected 201.00, min_tick=0.05, atr_14=2.00 -> tolerance = 0.50
    for boundary_price in ("201.50", "200.50", "201.49"):
        subs["c2_stop"] = boundary_price
        result = evaluate_assessment(
            blueprint=blueprint,
            submissions=subs,
            rubric_version=fixture["rubric_version"],
        )
        c2_stop = next(r for r in result.question_results if r.question_id == "c2_stop")
        assert c2_stop.awarded_marks == Decimal("5")
        assert c2_stop.is_correct is True
        assert c2_stop.reason_code == ReasonCode.WITHIN_TOLERANCE

    # Just outside tolerance -> 0 marks
    subs["c2_stop"] = "201.51"
    outside = evaluate_assessment(
        blueprint=blueprint,
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )
    c2_stop_out = next(r for r in outside.question_results if r.question_id == "c2_stop")
    assert c2_stop_out.awarded_marks == Decimal("0")
    assert c2_stop_out.is_correct is False
    assert c2_stop_out.reason_code == ReasonCode.OUTSIDE_TOLERANCE

    # Linear partial scaling when max_deviation is configured (tol=0.50, max_dev=1.50, dev=1.00)
    blueprint["cases"][1]["questions"][2]["max_deviation"] = "1.50"
    subs["c2_stop"] = "202.00"
    partial = evaluate_assessment(
        blueprint=blueprint,
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )
    c2_stop_partial = next(r for r in partial.question_results if r.question_id == "c2_stop")
    assert c2_stop_partial.awarded_marks == Decimal("2.5")
    assert c2_stop_partial.is_correct is False
    assert c2_stop_partial.reason_code == ReasonCode.WITHIN_TOLERANCE


def test_atr_timeframe_and_version_consistency_enforced() -> None:
    """Mismatched ATR/scenario timeframes or missing versions raise ContentValidationError."""
    fixture = _load_fixture()
    bad_timeframe_bp = copy.deepcopy(fixture["blueprint"])
    bad_timeframe_bp["cases"][0]["atr_timeframe"] = "1h"

    with pytest.raises(ContentValidationError, match="ATR timeframe"):
        evaluate_assessment(
            blueprint=bad_timeframe_bp,
            submissions=fixture["perfect_submissions"],
            rubric_version=fixture["rubric_version"],
        )

    bad_version_bp = copy.deepcopy(fixture["blueprint"])
    bad_version_bp["cases"][0]["scenario_version"] = "   "
    with pytest.raises(ContentValidationError, match="scenario_version"):
        evaluate_assessment(
            blueprint=bad_version_bp,
            submissions=fixture["perfect_submissions"],
            rubric_version=fixture["rubric_version"],
        )

    with pytest.raises(ContentValidationError, match="rubric_version"):
        evaluate_assessment(
            blueprint=fixture["blueprint"],
            submissions=fixture["perfect_submissions"],
            rubric_version="",
        )


def test_aggregation_requires_valid_100_mark_blueprint_and_prevents_double_count() -> None:
    """Missing case marks, wrong sums, wrong skill totals, or duplicate IDs fail validation."""
    fixture = _load_fixture()

    missing_case_marks = copy.deepcopy(fixture["blueprint"])
    del missing_case_marks["cases"][0]["max_marks"]
    with pytest.raises(ContentValidationError, match="max_marks"):
        evaluate_assessment(
            blueprint=missing_case_marks,
            submissions=fixture["perfect_submissions"],
            rubric_version=fixture["rubric_version"],
        )

    wrong_case_total = copy.deepcopy(fixture["blueprint"])
    wrong_case_total["cases"][2]["max_marks"] = "35"
    wrong_case_total["cases"][2]["questions"][1]["max_marks"] = "10"
    with pytest.raises(ContentValidationError, match="Total case marks"):
        evaluate_assessment(
            blueprint=wrong_case_total,
            submissions=fixture["perfect_submissions"],
            rubric_version=fixture["rubric_version"],
        )

    wrong_skill_sum = copy.deepcopy(fixture["blueprint"])
    wrong_skill_sum["cases"][0]["questions"][0]["skill_dimension"] = "setup_classification"
    with pytest.raises(ContentValidationError, match="Skill dimension"):
        evaluate_assessment(
            blueprint=wrong_skill_sum,
            submissions=fixture["perfect_submissions"],
            rubric_version=fixture["rubric_version"],
        )

    duplicate_qid = copy.deepcopy(fixture["blueprint"])
    duplicate_qid["cases"][1]["questions"][0]["question_id"] = "c1_structure"
    with pytest.raises(ContentValidationError, match="Duplicate question_id"):
        evaluate_assessment(
            blueprint=duplicate_qid,
            submissions=fixture["perfect_submissions"],
            rubric_version=fixture["rubric_version"],
        )


def test_rationale_checklist_prevents_unknown_items_and_scores_partially() -> None:
    """Only authored checklist items earn marks; unknown items are ignored."""
    fixture = _load_fixture()
    subs = copy.deepcopy(fixture["perfect_submissions"])
    subs["c3_rationale"] = ["structure_confirmed", "invented_item", "structure_confirmed"]

    result = evaluate_assessment(
        blueprint=fixture["blueprint"],
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )
    rat = next(r for r in result.question_results if r.question_id == "c3_rationale")
    assert rat.awarded_marks == Decimal("2")
    assert rat.is_correct is False
    assert rat.reason_code == ReasonCode.WITHIN_TOLERANCE
    assert result.score == Decimal("97")


@pytest.mark.parametrize(
    ("failed_qid", "bad_value", "expected_flags", "expected_score"),
    [
        (
            "c1_risk_budget",
            "999.00",
            (False, True, True),
            Decimal("95"),
        ),
        (
            "c2_risk_per_unit",
            "6.00",
            (True, False, True),
            Decimal("95"),
        ),
        (
            "c3_pos_size",
            101,
            (True, True, False),
            Decimal("90"),
        ),
    ],
)
def test_critical_flags_are_independent_and_score_above_80_still_flags_failure(
    failed_qid: str,
    bad_value: Any,
    expected_flags: tuple[bool, bool, bool],
    expected_score: Decimal,
) -> None:
    """Each critical flag is independent; score >= 80 with one failure still marks flag False."""
    fixture = _load_fixture()
    subs = copy.deepcopy(fixture["perfect_submissions"])
    subs[failed_qid] = bad_value

    result = evaluate_assessment(
        blueprint=fixture["blueprint"],
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )

    assert result.score == expected_score
    assert result.score >= Decimal("80")
    assert (
        result.critical_flags.risk_budget_correct,
        result.critical_flags.risk_per_unit_correct,
        result.critical_flags.max_position_size_correct,
    ) == expected_flags


def test_position_size_rejects_non_integer_and_lower_unless_permitted() -> None:
    """Position size enforces integer equality unless allow_lower_quantity is explicitly true."""
    fixture = _load_fixture()
    subs = copy.deepcopy(fixture["perfect_submissions"])

    # Non-integer submission -> INVALID_INPUT
    subs["c3_pos_size"] = "99.5"
    non_int = evaluate_assessment(
        blueprint=fixture["blueprint"],
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )
    pos_res = next(r for r in non_int.question_results if r.question_id == "c3_pos_size")
    assert pos_res.reason_code == ReasonCode.INVALID_INPUT
    assert non_int.critical_flags.max_position_size_correct is False

    # Lower quantity rejected by default
    subs["c3_pos_size"] = 90
    lower_default = evaluate_assessment(
        blueprint=fixture["blueprint"],
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )
    assert lower_default.critical_flags.max_position_size_correct is False

    # Lower quantity accepted when explicitly enabled in blueprint
    bp_allow_lower = copy.deepcopy(fixture["blueprint"])
    bp_allow_lower["cases"][2]["questions"][2]["allow_lower_quantity"] = True
    lower_allowed = evaluate_assessment(
        blueprint=bp_allow_lower,
        submissions=subs,
        rubric_version=fixture["rubric_version"],
    )
    pos_allowed = next(r for r in lower_allowed.question_results if r.question_id == "c3_pos_size")
    assert pos_allowed.reason_code == ReasonCode.WITHIN_TOLERANCE
    assert lower_allowed.critical_flags.max_position_size_correct is True


def test_reference_fixture_end_to_end_and_deterministic_reproducibility() -> None:
    """Reference 3-case fixture aligns with domain modules and is strictly deterministic."""
    fixture = _load_fixture()
    assert fixture["provenance"]["source_type"] == "synthetic_deterministic_reference"

    # Verify fixture OHLC sequences match authored structure & breakout answers
    case1 = fixture["blueprint"]["cases"][0]
    case1_bars = [OHLCBar.model_validate(b) for b in case1["candles"]]
    assert classify_market_structure(case1_bars).value == "uptrend"

    breakout_bars = [OHLCBar.model_validate(b) for b in case1["breakout_bars"]]
    breakout_zone = PriceZone(
        low=Decimal(case1["breakout_zone"]["low"]),
        high=Decimal(case1["breakout_zone"]["high"]),
    )
    breakout_res = classify_breakout(breakout_bars, breakout_zone)
    assert breakout_res is not None
    assert breakout_res.value == "retest"

    case2_bars = [OHLCBar.model_validate(b) for b in fixture["blueprint"]["cases"][1]["candles"]]
    assert classify_market_structure(case2_bars).value == "downtrend"

    first = evaluate_assessment(
        blueprint=fixture["blueprint"],
        submissions=fixture["perfect_submissions"],
        rubric_version=fixture["rubric_version"],
    )
    second = evaluate_assessment(
        blueprint=fixture["blueprint"],
        submissions=fixture["perfect_submissions"],
        rubric_version=fixture["rubric_version"],
    )

    assert first == second
    assert first.score == RUBRIC_TOTAL_MARKS
    assert first.skill_scores == RUBRIC_WEIGHTS
    assert first.critical_flags.risk_budget_correct is True
    assert first.critical_flags.risk_per_unit_correct is True
    assert first.critical_flags.max_position_size_correct is True
    assert first.rubric_version == fixture["rubric_version"]
    assert set(first.skill_feedback.keys()) == set(SkillDimension)
