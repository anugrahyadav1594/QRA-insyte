"""Compare the assessor API and persisted records against the reference evaluator."""

import json
import os
import subprocess
import sys
from copy import deepcopy
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.level1.assessment import evaluate_assessment
from app.domain.level1.contracts import ContentValidationError
from app.main import create_app
from app.models import AssessmentAttempt, LevelProgress, Submission
from app.services import assessment as orchestration
from app.services.assessment import AssessmentError, AssessmentService
from app.services.assessment_content import (
    CHECKLIST_EVALUATOR_VERSION, EVALUATOR_VERSION, RUBRIC_V2_SUFFIX, AssessmentContent, CaseContent, CaseSlot, Question,
)
from app.services.assessment_precision import NumericInputError, percentage_to_fraction, quantity
from app.services.scenarios import ScenarioCatalog, ScenarioUse
from test_assessment_flow import (
    BASE, assessment_storage, auth, command, finish, move, reference, send, start, unlock,
)
from test_auth import auth_setup
from test_scenario_catalog import candle, import_draft, payload, publish

DECOY = "synthetic-audit-alternative"
TWO_WRONG = {"c1_setup": DECOY, "c2_structure": DECOY}
INCORRECT = {
    "c1_structure": DECOY, "c1_zone": {"low": "1", "high": "2"}, "c1_setup": DECOY,
    "c1_risk_budget": "1", "c2_structure": DECOY, "c2_zone": {"low": "1", "high": "2"},
    "c2_stop": "1", "c2_risk_per_unit": "1", "c3_setup": DECOY, "c3_stop": "1",
    "c3_pos_size": 0, "c3_rationale": [DECOY],
}


def direct(data, answers):
    """Default to the verified vendored source. Audit runs can use an exact Git extraction."""
    inputs = dict(blueprint=data["blueprint"], submissions=answers, rubric_version=data["rubric_version"])
    upstream = os.environ.get("INSYTE_UPSTREAM_AUDIT_APP")
    if upstream is None:
        try:
            return {"result": evaluate_assessment(**inputs).model_dump(mode="json")}
        except ContentValidationError:
            return {"error": "ContentValidationError"}
    script = """
import json, sys
from app.domain.level1.assessment import evaluate_assessment
from app.domain.level1.contracts import ContentValidationError
try:
    response = {"result": evaluate_assessment(**json.load(sys.stdin)).model_dump(mode="json")}
except ContentValidationError:
    response = {"error": "ContentValidationError"}
print(json.dumps(response))
"""
    run = subprocess.run([sys.executable, "-B", "-c", script], cwd=upstream, input=json.dumps(inputs),
                         env={**os.environ, "PYTHONPATH": ""}, capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


def approved_fixture(session, data, precision_overrides=None, *, legacy_distractors=False):
    """Keep the original evaluator timeframe and private config, using synthetic catalog candles."""
    catalog = ScenarioCatalog(session)
    slots = []
    deductions = data["rubric_version"].endswith(RUBRIC_V2_SUFFIX)
    for index_case, case in enumerate(data["blueprint"]["cases"]):
        timeframe = case["timeframe"]
        following = {"15m": "2020-01-03T09:15:00Z", "1h": "2020-01-03T10:00:00Z",
                     "1d": "2020-01-04T09:00:00Z"}[timeframe]
        private = deepcopy(case)
        key = {}
        questions = []
        for index, question in enumerate(private["questions"]):
            qid = question["question_id"]
            options = tuple(question.get("accepted_values") or question.get("checklist_items", {}))
            if question["question_type"] == "categorical" or (
                question["question_type"] == "rationale_checklist" and (deductions or legacy_distractors)
            ):
                options = (*options, DECOY)
            if question["question_type"] == "rationale_checklist" and deductions:
                question.setdefault("checklist_distractors", {DECOY: None})
            questions.append(Question(
                id=qid, prompt="Synthetic audit prompt", answer_format=question["question_type"],
                answer_options=options,
                marks=question["max_marks"],
                skill=question["skill_dimension"], hint="Synthetic audit hint", reveal_through=1 if index == 0 else None,
                critical=question.get("critical_check") or question.get("metric"),
            ))
            # Exercise lossless merging from both immutable scenario objects.
            if "expected_price" in question:
                key[qid] = {"expected_price": question.pop("expected_price")}
        units = {"tick_size": case["minimum_tick"], "currency": "USD", "currency_decimals": 2,
                 "risk_per_unit_increment": "0.01"}
        units.update((precision_overrides or {}).get(index_case, {}))
        draft = publish(catalog, import_draft(
            catalog, timeframe=timeframe, payload=payload(candle(), candle(following)),
            answer_key={"assessment_questions": key}, grading_config={
                "assessment_case": private,
                "assessment_precision": units,
            },
        ), ScenarioUse.ASSESSMENT)
        slots.append(CaseSlot(variants=(CaseContent(
            scenario_id=draft.scenario_id, scenario_version_id=draft.version_id, initial_reveal_through=0,
            questions=tuple(questions),
        ),)))
    version = CHECKLIST_EVALUATOR_VERSION if deductions else EVALUATOR_VERSION
    return AssessmentContent(evaluator_version=version, rubric_version=data["rubric_version"], slots=tuple(slots))


@pytest.fixture(scope="module")
def audit_content(assessment_storage):
    data = reference()
    partial = deepcopy(data)
    partial["blueprint"]["cases"][1]["questions"][2]["max_deviation"] = "1.70"
    threshold = deepcopy(partial)
    threshold["blueprint"]["cases"][1]["atr_14"] = "1.999999999996"
    with_distractors = deepcopy(data)
    with_distractors["rubric_version"] += RUBRIC_V2_SUFFIX
    with Session(assessment_storage) as session, session.begin():
        return [(item, approved_fixture(session, item)) for item in (data, partial, threshold, with_distractors)]


@pytest.fixture
def audit_api(assessment_storage, auth_setup, audit_content):
    db = assessment_storage
    settings, verifier, token, *_ = auth_setup
    app = create_app(settings, assessment_content=audit_content[0][1])
    app.state.token_verifier = verifier
    headers = auth(token, sub=str(uuid4()))
    with TestClient(app) as client:
        app.state.session_factory = sessionmaker(db)
        yield client, app, headers, db


@pytest.mark.parametrize("label,changes,partial,expected", [
    ("all correct", {}, False, "100"),
    ("all incorrect", INCORRECT, 3, "0"),
    ("below 80", {**TWO_WRONG, "c2_stop": "205"}, False, "75"),
    ("exactly 80", TWO_WRONG, False, "80"),
    ("above 80", {"c1_setup": DECOY, "c2_stop": "205"}, False, "85"),
    ("at boundary", {"c2_stop": "201.50"}, False, "100"),
    ("one tick inside", {"c2_stop": "201.45"}, False, "100"),
    ("one tick outside", {"c2_stop": "201.55"}, False, "95"),
    ("fractional credit", {"c2_stop": "201.90"}, True, "98.33333333333333333333333333"),
    ("rounds to 80 but fails", {**TWO_WRONG, "c2_stop": "201.50"}, 2, "79.99999999999583333333333681"),
    ("risk budget fails", {"c1_risk_budget": "999.99"}, False, "95"),
    ("risk per unit fails", {"c2_risk_per_unit": "4.99"}, False, "95"),
    ("position size fails", {"c3_pos_size": "99"}, False, "90"),
    ("hint and reconnect", {}, False, "100"),
], ids=lambda value: value if isinstance(value, str) else None)
def test_reference_parity(audit_api, audit_content, label, changes, partial, expected):
    client, app, headers, db = audit_api
    data, app.state.assessment_content = audit_content[int(partial)]
    answers = {**data["perfect_submissions"], **changes}
    direct_result = direct(data, answers)["result"]
    assert Decimal(direct_result["score"]) == Decimal(expected)
    unlock(client, headers, db)
    state = start(client, headers)
    if label == "hint and reconnect":
        hint = command(state, idempotencyKey=str(uuid4()))
        state = move(client, headers, state, "hint", hint)
        assert state["hintsRemaining"] == 2
        assert state == move(client, headers, state, "hint", hint)
    submitted = finish(client, headers, state, answers)
    assert client.get(f"{BASE}/attempts/current", headers=headers).json() == submitted
    assert start(client, headers) == submitted
    evaluation = {"position": submitted["position"]}
    pending = move(client, headers, submitted, "evaluate", evaluation)
    assert move(client, headers, submitted, "evaluate", evaluation) == pending
    assert pending["status"] == "completed" and not pending["rewardsPending"]
    assert not any(k in pending for k in ("score", "passed", "result", "reward_outcome"))
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, UUID(state["attemptId"]))
        assert attempt.result == direct_result
        assert attempt.total_score.as_tuple() == Decimal(direct_result["score"]).as_tuple()
        assert all(getattr(attempt, flag) is value for flag, value in direct_result["critical_flags"].items())
        assert attempt.passed is (Decimal(expected) >= 80 and all(direct_result["critical_flags"].values()))
        assert attempt.progress.best_score == Decimal(expected)
        assert attempt.progress.graduated is attempt.passed
        submissions = session.scalars(select(Submission).where(Submission.attempt_id == attempt.id)).all()
        assert {row.question_id: row.answer_payload["answer"] for row in submissions} == answers
        assert {row.question_id: row.evaluation_result for row in submissions} == {
            row["question_id"]: row for row in direct_result["question_results"]
        }
        print(f"PARITY {label}: direct={direct_result['score']} stored={attempt.total_score} "
              f"passed={attempt.passed} flags={direct_result['critical_flags']}")


def test_invalid_missing_and_zero_distance_are_safe(audit_api, audit_content):
    client, app, headers, db = audit_api
    data, _ = audit_content[0]
    user = unlock(client, headers, db)
    broken = deepcopy(data)
    risk = broken["blueprint"]["cases"][0]["questions"][3]["risk_inputs"]
    risk["entry_price"] = risk["stop_price"]
    assert direct(broken, broken["perfect_submissions"]) == {"error": "ContentValidationError"}
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, broken)
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    with Session(db) as session:
        assert session.scalar(select(func.count()).select_from(AssessmentAttempt)
                              .where(AssessmentAttempt.user_id == user)) == 0
    app.state.assessment_content = audit_content[0][1]
    state = start(client, headers)
    while state["questionId"] != "c1_risk_budget":
        body = (command(state) if state["submitted"] else
                command(state, answer=data["perfect_submissions"][state["questionId"]], idempotencyKey=str(uuid4())))
        state = move(client, headers, state, "advance" if state["submitted"] else "questions", body)
    for invalid in (12.0, True, "NaN", "Infinity", "0", "1e3", "-2", None, "1000.001",
                    "1000.000000000000000000000000000001", "9" * 128):
        body = command(state, answer=invalid, idempotencyKey=str(uuid4()))
        assert send(client, headers, state, "questions", body).status_code == 422
    assert send(client, headers, state, "questions", command(state, idempotencyKey=str(uuid4()))).status_code == 422
    assert send(client, headers, state, "evaluate", {"position": state["position"]}).status_code == 409
    assert client.get(f"{BASE}/attempts/current", headers=headers).json() == state
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, UUID(state["attemptId"]))
        assert attempt.result is None and attempt.total_score is None
        assert session.scalar(select(func.count()).select_from(Submission).where(
            Submission.attempt_id == attempt.id, Submission.question_id == "c1_risk_budget")) == 0
    for overrides, code in (({"c1_risk_budget": 12.1}, "INVALID_INPUT"), ({}, "INSUFFICIENT_DATA")):
        answers = {**data["perfect_submissions"], **overrides}
        if not overrides:
            del answers["c1_risk_budget"]
        result = direct(data, answers)["result"]
        row = next(row for row in result["question_results"] if row["question_id"] == "c1_risk_budget")
        assert row["reason_code"] == code and Decimal(row["awarded_marks"]) == 0


def test_rollback_after_evaluation_flush(audit_api, audit_content, monkeypatch):
    client, _, headers, db = audit_api
    data, _ = audit_content[0]
    unlock(client, headers, db)
    submitted = finish(client, headers, start(client, headers), data["perfect_submissions"])
    original = AssessmentService._snapshot

    def fail_after_flush(service, attempt):
        if attempt.status == "evaluated":
            assert attempt.result and attempt.evaluated_at
            raise AssessmentError(503, "Synthetic audit failure after flush")
        return original(service, attempt)

    monkeypatch.setattr(AssessmentService, "_snapshot", fail_after_flush)
    body = {"position": submitted["position"]}
    assert send(client, headers, submitted, "evaluate", body).status_code == 503
    assert client.get(f"{BASE}/attempts/current", headers=headers).json() == submitted
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, UUID(submitted["attemptId"]))
        assert attempt.result is None and attempt.total_score is None
        assert all(case.status == "submitted" for case in attempt.cases)
        rows = session.scalars(select(Submission).where(Submission.attempt_id == attempt.id)).all()
        assert len(rows) == len(data["perfect_submissions"])
        assert all(row.evaluation_result is None and row.evaluated_at is None for row in rows)
    monkeypatch.setattr(AssessmentService, "_snapshot", original)
    assert move(client, headers, submitted, "evaluate", body)["status"] == "completed"


def test_selector_skips_incompatible_approved_variant(audit_api, audit_content):
    client, app, headers, db = audit_api
    _, content = audit_content[0]
    first = content.slots[0].variants[0]
    with Session(db) as session, session.begin():
        catalog = ScenarioCatalog(session)
        case = deepcopy(reference()["blueprint"]["cases"][0])
        # This published scenario is catalog-eligible but has a different evaluator timeframe.
        draft = publish(catalog, import_draft(catalog, grading_config={"assessment_case": case}), ScenarioUse.ASSESSMENT)
    incompatible = first.model_copy(update={"scenario_id": draft.scenario_id, "scenario_version_id": draft.version_id})
    unlock(client, headers, db)
    app.state.assessment_content = content.model_copy(update={
        "slots": (CaseSlot(variants=(incompatible,)), *content.slots[1:]),
    })
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    app.state.assessment_content = content.model_copy(update={
        "slots": (CaseSlot(variants=(incompatible, first)), *content.slots[1:]),
    })
    state = start(client, headers)
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, UUID(state["attemptId"]))
        assert attempt.cases[0].scenario_version_id == first.scenario_version_id


def test_invalid_zone_policy_is_rejected_before_attempt_creation(audit_api, audit_content):
    client, app, headers, db = audit_api
    data = deepcopy(audit_content[0][0])
    data["blueprint"]["cases"][0]["questions"][1]["full_credit_iou"] = "2"
    assert direct(data, {})["result"]["score"] == "0"
    assert direct(data, data["perfect_submissions"]) == {"error": "ContentValidationError"}
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data)
    user = unlock(client, headers, db)
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    assert client.get(f"{BASE}/attempts/current", headers=headers).status_code == 404
    with Session(db) as session:
        assert session.scalar(select(func.count()).select_from(AssessmentAttempt)
                              .where(AssessmentAttempt.user_id == user)) == 0


@pytest.mark.parametrize("field,value,expected", [
    ("c2_stop", "201.499999999999", "100"),
    ("c2_stop", "201.500000000001", "95"),
    ("c2_stop", "201.500000000000000000000000000001", "100"),
    ("c1_risk_budget", "1000.000000000000000000000000000001", "95"),
])
def test_unrealistic_high_precision_remains_upstream_characterization(field, value, expected):
    data = reference()
    answers = {**data["perfect_submissions"], field: value}
    assert Decimal(direct(data, answers)["result"]["score"]) == Decimal(expected)


def test_original_fractional_threshold_characterization():
    data = reference()
    data["blueprint"]["cases"][1]["questions"][2]["max_deviation"] = "1.70"
    answers = {**data["perfect_submissions"], **TWO_WRONG, "c2_stop": "201.500000000001"}
    assert direct(data, answers)["result"]["score"] == "79.99999999999583333333333333"


@pytest.mark.parametrize("part,value", [("0.1234", "0.001234"), ("1.000000", "0.01"), ("100", "1")])
def test_percentage_conversion_exact(part, value):
    assert percentage_to_fraction(part) == Decimal(value)


@pytest.mark.parametrize("invalid", ["0.12345", "101", "NaN", "Infinity", "0", "1e-4", True, "9" * 31])
def test_percentage_rejects_invalid_precision_and_format(invalid):
    with pytest.raises(NumericInputError):
        percentage_to_fraction(invalid)


@pytest.mark.parametrize("invalid", [101, "100.1", "125.0001", "NaN", "Infinity", "9" * 31])
def test_quantity_rejects_noninteger_and_off_lot_values(invalid):
    with pytest.raises(NumericInputError):
        quantity(invalid, 25)


def test_approved_units_and_trailing_zeros_reach_evaluator_unchanged(audit_api):
    client, app, headers, db = audit_api
    data = reference()
    upstream = deepcopy(data)
    first = data["blueprint"]["cases"][0]
    first["minimum_tick"] = "0.25"
    budget = first["questions"][3]["risk_inputs"]
    del budget["permitted_risk_fraction"]
    budget["permitted_risk_percent"] = "1.0000"
    data["blueprint"]["cases"][2]["questions"][2]["risk_inputs"]["lot_size"] = 25
    upstream["blueprint"]["cases"][0]["minimum_tick"] = "0.25"
    upstream["blueprint"]["cases"][2]["questions"][2]["risk_inputs"]["lot_size"] = 25
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data, {
            0: {"currency": "KWD", "currency_decimals": 3}, 1: {"risk_per_unit_increment": "0.005"},
        })
    unlock(client, headers, db)
    state = start(client, headers)
    accepted = {**data["perfect_submissions"], "c1_zone": {"low": "108.2500", "high": "110.00"},
                "c1_risk_budget": "1000.00100", "c2_stop": "201.55000", "c2_risk_per_unit": "5.005000",
                "c3_pos_size": "100.000"}
    invalid = {"c1_zone": {"low": "108.05", "high": "110.00"}, "c1_risk_budget": "1000.0001",
               "c2_stop": "201.499999999999999999999999999999", "c2_risk_per_unit": "5.0005", "c3_pos_size": "99"}
    while state["status"] == "in_progress":
        if state["submitted"]:
            state = move(client, headers, state, "advance", command(state))
            continue
        qid = state["questionId"]
        if qid in invalid:
            body = command(state, idempotencyKey=str(uuid4()), answer=invalid[qid])
            assert send(client, headers, state, "questions", body).status_code == 422
            assert client.get(f"{BASE}/attempts/current", headers=headers).json() == state
            with Session(db) as session:
                assert session.scalar(select(func.count()).select_from(Submission).where(
                    Submission.attempt_id == UUID(state["attemptId"]), Submission.question_id == qid)) == 0
        state = move(client, headers, state, "questions",
                     command(state, idempotencyKey=str(uuid4()), answer=accepted[qid]))
    move(client, headers, state, "evaluate", {"position": state["position"]})
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, UUID(state["attemptId"]))
        assert attempt.result == direct(upstream, accepted)["result"]
        rows = session.scalars(select(Submission).where(Submission.attempt_id == attempt.id)).all()
        assert {row.question_id: row.answer_payload["answer"] for row in rows} == accepted


@pytest.mark.parametrize("problem", ["missing tick", "bad tolerance", "missing ATR", "wrong critical",
                                      "off-tick reference", "invalid checklist", "invalid breakout choices",
                                      "invalid trend choices", "invalid risk percent", "missing currency"])
def test_preflight_validates_grading_branches_before_writes(audit_api, problem):
    client, app, headers, db = audit_api
    data = reference()
    first, second, third = data["blueprint"]["cases"]
    opts = {}
    if problem == "missing tick":
        opts = {0: {"tick_size": None}}
    elif problem == "bad tolerance":
        second["questions"][2]["max_deviation"] = "0.50"
    elif problem == "missing ATR":
        del second["atr_14"]
    elif problem == "wrong critical":
        third["questions"][2]["critical_check"] = "risk_budget"
    elif problem == "off-tick reference":
        second["questions"][2]["expected_price"] = "201.02"
    elif problem == "invalid checklist":
        third["questions"][3]["checklist_items"]["zone_aligned"] = "9"
    elif problem == "invalid breakout choices":
        first["questions"][2]["accepted_values"] = []
    elif problem == "invalid trend choices":
        first["questions"][0]["accepted_values"] = []
    elif problem == "invalid risk percent":
        budget = first["questions"][3]["risk_inputs"]
        del budget["permitted_risk_fraction"]
        budget["permitted_risk_percent"] = "1.00001"
    elif problem == "missing currency":
        opts = {0: {"currency_decimals": None}}
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data, opts)
    user = unlock(client, headers, db)
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    with Session(db) as session:
        assert session.scalar(select(func.count()).select_from(AssessmentAttempt)
                              .where(AssessmentAttempt.user_id == user)) == 0
        assert session.scalar(select(LevelProgress.state).where(LevelProgress.user_id == user)) == "assessment_available"


def test_existing_invalid_pinned_content_is_invalidated(audit_api, monkeypatch):
    client, app, headers, db = audit_api
    data = reference()
    data["blueprint"]["cases"][0]["questions"][1]["full_credit_iou"] = "2"
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data)
    unlock(client, headers, db)
    with monkeypatch.context() as previous_release:
        # Emulate an attempt made before the preflight fix.
        previous_release.setattr(orchestration, "preflight", lambda *_: None)
        submitted = finish(client, headers, start(client, headers), data["perfect_submissions"])
    response = send(client, headers, submitted, "evaluate", {"position": submitted["position"]})
    assert response.status_code == 200
    assert response.json()["invalidationReason"] == "invalid_assessment_content"
    assert response.json()["status"] == "invalidated"
    assert client.get(f"{BASE}/attempts/current", headers=headers).status_code == 404
    with Session(db) as session:
        assert session.get(AssessmentAttempt, UUID(submitted["attemptId"])).result is None
