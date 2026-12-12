"""Intentional checklist rubric difference. The upstream fixture stays unchanged."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.domain.level1.assessment import evaluate_assessment
from app.domain.level1.contracts import ContentValidationError

REQUIRED = ["structure_confirmed", "zone_aligned", "risk_bounded"]


def grade(selected, *, updated=True, distractors=None, rubric=None):
    fixture = json.loads((Path(__file__).parent / "fixtures/three_case_reference_fixture.json").read_text())
    question = fixture["blueprint"]["cases"][2]["questions"][3]
    question["checklist_distractors"] = {"default-decoy": None, "explicit-decoy": "1.25", "floor-decoy": "99"} if distractors is None else distractors
    answers = {**fixture["perfect_submissions"], "c3_rationale": selected}
    result = evaluate_assessment(blueprint=fixture["blueprint"], submissions=answers,
                                 rubric_version=rubric or ("test-checklist-v2" if updated else "test"),
                                 checklist_deductions=updated)
    return next(row for row in result.question_results if row.question_id == "c3_rationale")


@pytest.mark.parametrize("selected,marks,correct,reason", [
    (REQUIRED, "5", True, "EXACT_MATCH"),
    (["structure_confirmed", "zone_aligned"], "3", False, "WITHIN_TOLERANCE"),
    ([*REQUIRED, "explicit-decoy"], "3.75", False, "WITHIN_TOLERANCE"),
    ([*REQUIRED, "default-decoy"], "3.333333333333333333333333333", False, "WITHIN_TOLERANCE"),
    ([*REQUIRED, "default-decoy", "explicit-decoy", "floor-decoy"], "0", False, "OUTSIDE_TOLERANCE"),
    (["explicit-decoy"], "0", False, "OUTSIDE_TOLERANCE"),
    ([], "0", False, "INSUFFICIENT_DATA"),
    (None, "0", False, "INSUFFICIENT_DATA"),
    (["structure_confirmed", "structure_confirmed"], "2", False, "WITHIN_TOLERANCE"),
    ([*REQUIRED, "explicit-decoy", "explicit-decoy"], "3.75", False, "WITHIN_TOLERANCE"),
    ([*REQUIRED, "unknown"], "0", False, "INVALID_INPUT"),
    ([*REQUIRED, 42], "0", False, "INVALID_INPUT"),
    ("structure_confirmed", "0", False, "INVALID_INPUT"),
])
def test_deduction_scoring(selected, marks, correct, reason):
    first = grade(selected)
    assert first == grade(selected)
    assert first.awarded_marks == Decimal(marks)
    assert first.max_marks == Decimal("5")
    assert first.is_correct is correct
    assert first.reason_code.value == reason


def test_legacy_rubric_retains_original_exact_match():
    submitted = [*REQUIRED, "explicit-decoy"]
    legacy, corrected = grade(submitted, updated=False), grade(submitted)
    assert (legacy.awarded_marks, legacy.reason_code.value) == (5, "EXACT_MATCH")
    assert (corrected.awarded_marks, corrected.reason_code.value) == (Decimal("3.75"), "WITHIN_TOLERANCE")
    with pytest.raises(ContentValidationError, match="version-two rubric"):
        grade(submitted, rubric="test-v1")


@pytest.mark.parametrize("distractors", [
    {"default-decoy": "0"}, {"default-decoy": "-1"}, {"default-decoy": "NaN"},
    {"structure_confirmed": "1"}, {"": "1"}, ["default-decoy"],
])
def test_invalid_distractor_config(distractors):
    with pytest.raises(ContentValidationError):
        grade(REQUIRED, distractors=distractors)
