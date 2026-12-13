"""Level 1 assessment state machine. The API owns the enclosing transaction."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app import repositories as repo
from app.auth import CurrentUser
from app.domain.level1.contracts import EvaluationResponse
from app.models import AssessmentAttempt, AttemptCase, LevelProgress, ScenarioVersion, Submission
from app.schemas.assessment import (
    AssessmentEntry, AssessmentHint, AssessmentPosition, AssessmentState, QuestionCommand,
    StartAssessment, SubmitQuestion,
)
from app.services.assessment_content import (
    AssessmentContent, CaseContent, PinnedBlueprint, Question, assessment_passed, evaluate_pinned, preflight,
    validate_learner_numeric, validate_result,
)
from app.services.assessment_precision import ContentError, NumericInputError
from app.services.candles import CatalogError
from app.services.progression import ProgressionService, State, assessment_is_eligible, validate_transition
from app.services.scenarios import ScenarioUse, is_approved_for, project_revealed_prefix


class AssessmentError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def conflict() -> AssessmentError:
    return AssessmentError(409, "Assessment command conflicts with saved state; retrieve the current assessment")


def unavailable() -> AssessmentError:
    return AssessmentError(503, "Approved assessment content unavailable")


def invalid_pinned() -> AssessmentError:
    return AssessmentError(409, "Pinned assessment content is invalid; contact support")


def now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Cursor:
    assignment: AttemptCase
    authored: CaseContent
    question: Question
    scenario: ScenarioVersion
    submission: Submission | None


class AssessmentService:
    def __init__(self, session: Session, user: CurrentUser, content: AssessmentContent | None):
        self.db, self.user, self.content = session, user, content
        self.progression = ProgressionService(session, user.id)

    def _active(self) -> AssessmentAttempt | None:
        rows = repo.assessment_attempts_by_activity(self.db, self.user.id, active=True)
        if len(rows) > 1:
            raise conflict()
        return rows[0] if rows else None

    def _previous(self) -> AssessmentAttempt | None:
        rows = repo.assessment_attempts_by_activity(self.db, self.user.id, active=False)
        return rows[0] if rows else None

    def entry(self) -> AssessmentEntry:
        progress = self.progression.get_or_initialize()
        active, previous = self._active(), self._previous()
        snapshot = self.progression.snapshot(progress).model_dump()
        if active is not None:
            snapshot.update(assessmentEligible=False, assessmentLockReason="assessment_in_progress")
        completed = repo.assessment_attempts_by_activity(self.db, self.user.id, active=False, completed_only=True)
        return AssessmentEntry(**snapshot, activeAttemptId=active.id if active else None,
                               lastCompletedAttemptId=completed[0].id if completed else None,
                               retryFromAttemptId=previous.id if previous else None,
                               contentInstalled=self.content is not None)

    def _owned(self, attempt_id: UUID) -> AssessmentAttempt:
        # All assessment commands serialize using the same user/level lock.
        progress = repo.get_progress(self.db, self.user.id, for_update=True)
        attempt = repo.get_attempt(self.db, self.user.id, attempt_id, for_update=True) if progress else None
        if attempt is None:
            raise AssessmentError(404, "Assessment attempt not found")
        if attempt.status not in ("completed", "invalidated") and progress.state not in (
            State.ASSESSMENT_IN_PROGRESS, State.GRADUATED,
        ):
            raise conflict()
        return attempt

    def _scenario(self, authored: CaseContent) -> ScenarioVersion:
        scenario = repo.get_pinned_scenario_version(self.db, authored.scenario_version_id)
        maximum = max([authored.initial_reveal_through] + [
            question.reveal_through for question in authored.questions if question.reveal_through is not None
        ])
        if (scenario is None or scenario.scenario_id != authored.scenario_id
                or not is_approved_for(scenario, ScenarioUse.ASSESSMENT) or maximum >= len(scenario.candles)):
            raise unavailable()
        return scenario

    def _select(self, previous: frozenset[UUID]) -> PinnedBlueprint:
        if self.content is None:
            raise unavailable()
        slots = []
        for slot in self.content.slots:
            options = []
            for variant in slot.variants:
                try:
                    options.append((variant, self._scenario(variant)))
                except AssessmentError:
                    continue
            slots.append(options)
        combinations = sorted(product(*slots), key=lambda group: sum(case.scenario_id in previous for case, _ in group))
        for group in combinations:
            authored, versions = zip(*group, strict=True)
            if any(case.scenario_id in previous for case in authored) and not self.content.reuse_reason:
                continue
            try:
                pinned = PinnedBlueprint(rubric_version=self.content.rubric_version,
                                         evaluator_version=self.content.evaluator_version, cases=authored)
                preflight(pinned, list(versions))
            except (ContentError, ValidationError):
                continue
            except Exception:
                raise AssessmentError(503, "Assessment grading validation unavailable") from None
            return pinned
        raise unavailable()

    def start(self, command: StartAssessment) -> AssessmentState:
        progress = self.progression.get_or_initialize()
        active = self._active()
        if active is not None:
            if progress.state not in (State.ASSESSMENT_IN_PROGRESS, State.GRADUATED):
                raise conflict()
            return self._snapshot(active)
        if not assessment_is_eligible(progress):
            raise AssessmentError(409, "Assessment is locked")
        previous = self._previous()
        if (previous and command.retryFromAttemptId != previous.id) or (not previous and command.retryFromAttemptId):
            raise AssessmentError(409, "A new retry must reference the latest terminal attempt")
        previous_scenarios = frozenset(row.scenario_id for row in repo.list_cases(self.db, self.user.id, previous.id)) if previous else frozenset()
        pinned = self._select(previous_scenarios)
        attempt = AssessmentAttempt(user_id=self.user.id, scenario_set_version=pinned.version,
                                    blueprint=pinned.model_dump(mode="json"))
        repo.store(self.db, attempt)
        for order, case in enumerate(pinned.cases, 1):
            reused = case.scenario_id in previous_scenarios
            repo.store(self.db, AttemptCase(
                attempt_id=attempt.id, case_order=order, scenario_id=case.scenario_id,
                scenario_version_id=case.scenario_version_id, status="in_progress" if order == 1 else "assigned",
                revealed_candle_index=case.initial_reveal_through, reused=reused,
                reuse_reason=self.content.reuse_reason if reused else None,
            ))
        if not progress.graduated:
            validate_transition(progress.state, State.ASSESSMENT_IN_PROGRESS)
            progress.state = State.ASSESSMENT_IN_PROGRESS
        attempt.status = "in_progress"
        attempt.started_at = now()
        self.db.flush()
        return self._snapshot(attempt)

    def current(self) -> AssessmentState:
        progress = repo.get_progress(self.db, self.user.id, for_update=True)
        attempt = self._active() if progress else None
        if attempt is None:
            raise AssessmentError(404, "Assessment attempt not found")
        return self._snapshot(self._owned(attempt.id))

    def retrieve(self, attempt_id: UUID) -> AssessmentState:
        return self._snapshot(self._owned(attempt_id))

    def _blueprint(self, attempt: AssessmentAttempt) -> tuple[PinnedBlueprint, list[AttemptCase]]:
        try:
            blueprint = PinnedBlueprint.model_validate(attempt.blueprint)
        except ValueError:
            raise unavailable() from None
        rows = repo.list_cases(self.db, self.user.id, attempt.id)
        if (attempt.scenario_set_version != blueprint.version or len(rows) != 3
                or any(row.case_order != i or row.scenario_version_id != case.scenario_version_id
                       or row.scenario_id != case.scenario_id
                       for i, (row, case) in enumerate(zip(rows, blueprint.cases, strict=True), 1))):
            raise conflict()
        return blueprint, rows

    def _cursor(self, attempt: AssessmentAttempt) -> Cursor:
        if attempt.status != "in_progress":
            raise conflict()
        blueprint, rows = self._blueprint(attempt)
        running = [row for row in rows if row.status == "in_progress"]
        if len(running) != 1:
            raise conflict()
        row = running[0]
        authored = blueprint.cases[row.case_order - 1]
        if row.question_index >= len(authored.questions):
            raise conflict()
        question = authored.questions[row.question_index]
        answers = [answer for answer in repo.list_question_answers(self.db, self.user.id, attempt.id)
                   if answer.attempt_case_id == row.id and answer.question_id == question.id]
        submission = answers[0] if answers else None
        permitted = authored.initial_reveal_through
        for previous in authored.questions[:row.question_index]:
            if previous.reveal_through is not None:
                permitted = previous.reveal_through
        boundaries = {permitted}
        if submission is not None and question.reveal_through is not None:
            boundaries.add(question.reveal_through)
        if row.revealed_candle_index not in boundaries:
            raise conflict()
        return Cursor(row, authored, question, self._scenario(authored), submission)

    @staticmethod
    def _position(attempt: AssessmentAttempt, cursor: Cursor | None, *, status: str | None = None) -> str:
        values = [str(attempt.id), status or attempt.status, str(attempt.hints_used)]
        if cursor:
            values.extend(map(str, (cursor.assignment.id, cursor.assignment.question_index,
                                    cursor.assignment.revealed_candle_index,
                                    cursor.submission.id if cursor.submission else "")))
        return sha256("/".join(values).encode()).hexdigest()

    def _check(self, attempt: AssessmentAttempt, cursor: Cursor, command: QuestionCommand) -> None:
        if command.position != self._position(attempt, cursor) or command.questionId != cursor.question.id:
            raise conflict()

    @staticmethod
    def _current_hint(attempt: AssessmentAttempt, cursor: Cursor) -> dict | None:
        return next((hint for hint in attempt.hint_receipts if hint["questionId"] == cursor.question.id), None)

    def _snapshot(self, attempt: AssessmentAttempt) -> AssessmentState:
        if attempt.blueprint is None or attempt.status == "created":
            raise unavailable()
        cursor = self._cursor(attempt) if attempt.status == "in_progress" else None
        visible = []
        actions = []
        hint = None
        if cursor:
            try:
                visible = project_revealed_prefix(cursor.scenario.candles, cursor.assignment.revealed_candle_index)
            except CatalogError:
                raise unavailable() from None
            hint = self._current_hint(attempt, cursor)
            actions.append("advance" if cursor.submission else "submit")
            if not cursor.submission and not hint and cursor.question.hint and attempt.hints_used < 3:
                actions.append("hint")
        elif attempt.status == "submitted":
            actions.append("evaluate")
        elif attempt.status == "evaluated":
            actions.append("evaluate")
        return AssessmentState(attemptId=attempt.id, status=attempt.status, position=self._position(attempt, cursor),
                               caseIndex=cursor.assignment.case_order - 1 if cursor else None,
                               questionId=cursor.question.id if cursor else None, promptId=cursor.question.id if cursor else None,
                               prompt=cursor.question.prompt if cursor else None,
                               answerFormat=cursor.question.answer_format if cursor else None,
                               answerOptions=cursor.question.answer_options if cursor else (),
                               visibleCandles=visible, submitted=bool(cursor and cursor.submission),
                               hintsRemaining=3 - attempt.hints_used, activeHintText=hint["text"] if hint else None,
                               allowedActions=actions, rewardsPending=attempt.status == "evaluated",
                               invalidationReason=attempt.invalidation_reason,
                               invalidatedAt=(attempt.invalidated_at.astimezone(timezone.utc)
                                              if attempt.invalidated_at is not None else None))

    def submit(self, attempt_id: UUID, command: SubmitQuestion) -> AssessmentState:
        attempt = self._owned(attempt_id)
        key = str(command.idempotencyKey)
        data = command.model_dump(mode="json", include={"position", "questionId", "answer"})
        prior = repo.get_submission(self.db, self.user.id, key)
        if prior is not None:
            if prior.attempt_id != attempt.id or prior.answer_payload != data:
                raise conflict()
            return self._snapshot(attempt)
        if any(receipt["key"] == key for receipt in attempt.hint_receipts):
            raise conflict()
        cursor = self._cursor(attempt)
        self._check(attempt, cursor, command)
        if cursor.submission:
            raise conflict()
        validate_answer(cursor, command.answer)
        repo.store(self.db, Submission(user_id=self.user.id, attempt_id=attempt.id,
                                      attempt_case_id=cursor.assignment.id, question_id=cursor.question.id,
                                      idempotency_key=key, answer_payload=data))
        return self._snapshot(attempt)

    def hint(self, attempt_id: UUID, command: AssessmentHint) -> AssessmentState:
        attempt = self._owned(attempt_id)
        key = str(command.idempotencyKey)
        for receipt in attempt.hint_receipts:
            if receipt["key"] == key:
                if receipt["questionId"] != command.questionId or receipt["position"] != command.position:
                    raise conflict()
                return self._snapshot(attempt)
        cursor = self._cursor(attempt)
        self._check(attempt, cursor, command)
        if (cursor.submission or attempt.hints_used >= 3 or not cursor.question.hint
                or self._current_hint(attempt, cursor) or repo.get_submission(self.db, self.user.id, key)):
            raise conflict()
        attempt.hints_used += 1
        attempt.hint_receipts = [*attempt.hint_receipts, {"key": key, "position": command.position,
                                  "questionId": cursor.question.id, "text": cursor.question.hint}]
        self.db.flush()
        return self._snapshot(attempt)

    def advance(self, attempt_id: UUID, command: QuestionCommand) -> AssessmentState:
        attempt = self._owned(attempt_id)
        cursor = self._cursor(attempt)
        self._check(attempt, cursor, command)
        if not cursor.submission:
            raise conflict()
        assignment, target = cursor.assignment, cursor.question.reveal_through
        if target is not None and assignment.revealed_candle_index < target:
            assignment.revealed_candle_index = target
        elif assignment.question_index + 1 < len(cursor.authored.questions):
            assignment.question_index += 1
        else:
            assignment.status = "submitted"
            blueprint, rows = self._blueprint(attempt)
            if assignment.case_order < 3:
                following = rows[assignment.case_order]
                if following.status != "assigned":
                    raise conflict()
                self._scenario(blueprint.cases[assignment.case_order])
                following.status = "in_progress"
            else:
                attempt.status = "submitted"
                attempt.submitted_at = now()
        self.db.flush()
        return self._snapshot(attempt)

    def evaluate(self, attempt_id: UUID, command: AssessmentPosition) -> AssessmentState:
        attempt = self._owned(attempt_id)
        positions = {self._position(attempt, None, status="submitted")}
        if attempt.status in ("evaluated", "completed"):
            positions.update(self._position(attempt, None, status=status) for status in ("evaluated", attempt.status))
        if command.position not in positions:
            raise conflict()
        if attempt.status in ("evaluated", "completed", "invalidated"):
            return self._snapshot(attempt)
        if attempt.status != "submitted":
            raise conflict()
        blueprint, assignments = self._blueprint(attempt)
        submissions = repo.list_question_answers(self.db, self.user.id, attempt.id)
        expected = {question.id: row.id for case, row in zip(blueprint.cases, assignments, strict=True)
                    for question in case.questions}
        if (any(row.status != "submitted" for row in assignments) or len(submissions) != len(expected)
                or {row.question_id: row.attempt_case_id for row in submissions} != expected):
            raise conflict()
        scenarios = [self._scenario(case) for case in blueprint.cases]
        try:
            result = evaluate_pinned(blueprint, scenarios,
                                     {row.question_id: row.answer_payload["answer"] for row in submissions})
            validate_result(blueprint, result)
        except ContentError:
            return self._invalidate_confirmed_content_failure(attempt)
        except Exception:
            raise AssessmentError(503, "Assessment evaluation unavailable") from None
        attempt.result = result.model_dump(mode="json")
        attempt.total_score = result.score
        for field, value in result.critical_flags.model_dump().items():
            setattr(attempt, field, value)
        attempt.passed = assessment_passed(result.score, result.critical_flags)
        attempt.status = "evaluated"
        attempt.evaluated_at = now()
        question_results = {item.question_id: item.model_dump(mode="json") for item in result.question_results}
        for row in submissions:
            row.evaluation_result = question_results[row.question_id]
            row.evaluated_at = attempt.evaluated_at
        for row in assignments:
            row.status = "evaluated"
        self.db.flush()
        return self._snapshot(attempt)

    def _invalidate_confirmed_content_failure(self, attempt: AssessmentAttempt) -> AssessmentState:
        """Only invoked after an owned, complete submission receives a deterministic content error."""
        if attempt.status != "submitted":
            raise conflict()
        progress = repo.get_progress(self.db, self.user.id, for_update=True)
        if not progress.graduated:
            validate_transition(progress.state, State.ASSESSMENT_AVAILABLE)
            progress.state = State.ASSESSMENT_AVAILABLE
        attempt.status = "invalidated"
        attempt.invalidation_reason = "invalid_assessment_content"
        attempt.invalidated_at = now()
        self.db.flush()
        return self._snapshot(attempt)

    def for_reward_finalization(self, attempt_id: UUID) -> tuple[LevelProgress, AssessmentAttempt, EvaluationResponse]:
        """Return the locked prerequisites for an eligible reward transaction."""
        attempt = self._owned(attempt_id)
        return repo.get_progress(self.db, self.user.id, for_update=True), attempt, self.verified_reward_result(attempt)

    def verified_reward_result(self, attempt: AssessmentAttempt) -> EvaluationResponse:
        """Read and reconcile a persisted result for an already locked, owned attempt."""
        if attempt.status != "evaluated" or attempt.result is None:
            raise conflict()
        blueprint, cases = self._blueprint(attempt)
        try:
            result = EvaluationResponse.model_validate(attempt.result)
            validate_result(blueprint, result)
        except (ValueError, ArithmeticError, TypeError):
            raise AssessmentError(409, "Persisted assessment evaluation is inconsistent") from None
        if (attempt.result != result.model_dump(mode="json") or result.score != attempt.total_score
                or any(getattr(attempt, name) is not flag for name, flag in result.critical_flags.model_dump().items())
                or attempt.passed is not assessment_passed(result.score, result.critical_flags)
                or attempt.evaluated_at is None or any(case.status != "evaluated" for case in cases)):
            raise AssessmentError(409, "Persisted assessment evaluation is inconsistent")
        return result


def validate_answer(cursor: Cursor, answer) -> None:
    question = cursor.question
    match question.answer_format:
        case "price_zone" | "price_level" | "risk_value" | "position_size":
            try:
                validate_learner_numeric(question, cursor.scenario, cursor.assignment.question_index, answer)
                return
            except ContentError:
                raise invalid_pinned() from None
            except NumericInputError:
                valid = False
        case "categorical":
            valid = isinstance(answer, str) and answer in question.answer_options
        case "rationale_checklist":
            valid = isinstance(answer, list) and len(set(answer)) == len(answer) and set(answer) <= set(question.answer_options)
    if not valid:
        raise AssessmentError(422, "Answer does not match the active assessment question")
