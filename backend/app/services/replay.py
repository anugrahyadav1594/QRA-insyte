"""Server-controlled Level 1 replay. The caller owns the transaction."""

import json
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app import repositories as repo
from app.auth import CurrentUser
from app.models import LevelProgress, ReplaySession, ScenarioVersion, Submission
from app.schemas.replay import CheckpointAnswer, ReplayAction, ReplayState
from app.services.candles import CatalogError
from app.services.progression import ProgressionService
from app.services.scenarios import ScenarioUse, is_approved_for, project_revealed_prefix
from app.services.tutorial_content import (
    Checkpoint, CheckpointContext, CheckpointEvaluator, Evaluation, TutorialContent, TutorialLibrary, TutorialStage,
)


class ReplayError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def _conflict() -> ReplayError:
    return ReplayError(409, "Replay action conflicts with saved state; retrieve the current replay")


def _unavailable() -> ReplayError:
    return ReplayError(503, "Approved tutorial replay content unavailable")


def _feedback(submission: Submission | None) -> Evaluation | None:
    if submission is None:
        return None
    try:
        return Evaluation.model_validate_json(json.dumps(submission.evaluation_result))
    except ValidationError:
        raise _conflict() from None


def _allows_advance(checkpoint: Checkpoint, feedback: Evaluation | None) -> bool:
    if checkpoint.completion == "acknowledge":
        return True
    return bool(feedback and feedback.can_complete and (feedback.correct or checkpoint.completion == "eligible"))


@dataclass
class Cursor:
    replay: ReplaySession
    content: TutorialContent
    stage: TutorialStage
    checkpoint: Checkpoint
    scenario: ScenarioVersion
    submission: Submission | None

    @property
    def position(self) -> str:
        values = (self.replay.id, self.replay.current_stage, self.replay.checkpoint,
                  self.replay.revealed_candle_index, self.replay.status,
                  self.submission.id if self.submission else "")
        return sha256("/".join(map(str, values)).encode()).hexdigest()

    def feedback(self) -> Evaluation | None:
        return _feedback(self.submission)

    def allows_advance(self, feedback: Evaluation | None) -> bool:
        return _allows_advance(self.checkpoint, feedback)

    def check_action(self, request: ReplayAction) -> None:
        if (self.replay.status != "active" or request.position != self.position
                or request.checkpointId != self.checkpoint.id):
            raise _conflict()


class ReplayService:
    def __init__(self, session: Session, user: CurrentUser, library: TutorialLibrary,
                 evaluator: CheckpointEvaluator | None = None):
        self.db, self.user, self.library, self.evaluator = session, user, library, evaluator
        self.progression = ProgressionService(session, user.id)

    def _scenario(self, stage: TutorialStage) -> ScenarioVersion:
        scenario = repo.get_pinned_scenario_version(self.db, stage.scenario_version_id)
        if scenario is None or not is_approved_for(scenario, ScenarioUse.TUTORIAL):
            raise _unavailable()
        indexes = [stage.initial_reveal_through, *(cp.reveal_through for cp in stage.checkpoints
                                                  if cp.reveal_through is not None)]
        if max(indexes) >= len(scenario.candles):
            raise _unavailable()
        return scenario

    def _current_replay(self) -> ReplaySession | None:
        rows = repo.recent_tutorial_replays(self.db, self.user.id, "active")
        if len(rows) > 1:
            raise _conflict()
        if not rows:
            rows = repo.recent_tutorial_replays(self.db, self.user.id, "completed")
        return rows[0] if rows else None

    def _cursor(self, replay: ReplaySession, progress: LevelProgress) -> Cursor:
        content = self.library.get(replay.content_version)
        if content is None:
            raise _unavailable()
        if replay.status == "active" and (progress.current_stage != replay.current_stage
                                           or progress.state != "tutorial_in_progress"):
            raise _conflict()
        if replay.status == "completed" and (replay.current_stage != 6 or not progress.tutorial_completed):
            raise _conflict()
        stage = content.stages[replay.current_stage - 1]
        if replay.scenario_version_id != stage.scenario_version_id or replay.checkpoint >= len(stage.checkpoints):
            raise _conflict()
        checkpoint = stage.checkpoints[replay.checkpoint]
        expected_index = stage.initial_reveal_through
        for preceding in stage.checkpoints[:replay.checkpoint]:
            if preceding.reveal_through is not None:
                expected_index = preceding.reveal_through
        submission = repo.get_checkpoint_submission(self.db, replay)
        cursor = Cursor(replay, content, stage, checkpoint, self._scenario(stage), submission)
        permitted_indexes = {expected_index}
        if checkpoint.reveal_through is not None and cursor.allows_advance(cursor.feedback()):
            permitted_indexes.add(checkpoint.reveal_through)
        if replay.revealed_candle_index not in permitted_indexes:
            raise _conflict()
        return cursor

    def _visible(self, cursor: Cursor):
        try:
            return project_revealed_prefix(cursor.scenario.candles, cursor.replay.revealed_candle_index)
        except CatalogError:
            raise _unavailable() from None

    def _snapshot(self, cursor: Cursor, progress: LevelProgress) -> ReplayState:
        replay, checkpoint = cursor.replay, cursor.checkpoint
        feedback = cursor.feedback()
        actions = []
        if replay.status == "active":
            if cursor.allows_advance(feedback):
                actions.append("advance")
            elif cursor.submission is None:
                actions.append("submit")
        active = replay.status == "active"
        return ReplayState(
            sessionId=replay.id, status=replay.status, stageNumber=replay.current_stage,
            checkpointIndex=replay.checkpoint, promptId=checkpoint.id,
            explanation=cursor.stage.explanation if active else None, prompt=checkpoint.prompt if active else None,
            answerFields=checkpoint.answer_fields if active else (), visibleCandles=self._visible(cursor),
            position=cursor.position, allowedActions=actions, submitted=cursor.submission is not None,
            feedbackCode=feedback.feedback_code if feedback else None,
            feedbackMessage=feedback.public_feedback if feedback else None,
            completed=not active, progression=self.progression.snapshot(progress),
        )

    def _locked_progress(self) -> LevelProgress | None:
        # All replay writes take this same user/level lock before reading sessions or submissions.
        return repo.get_progress(self.db, self.user.id, for_update=True)

    def start(self) -> ReplayState:
        progress = self.progression.get_or_initialize()
        replay = self._current_replay()
        if replay is None:
            content = self.library.current
            if content is None:
                raise _unavailable()
            if progress.tutorial_completed or progress.current_stage is None:
                raise _conflict()
            for stage in content.stages:
                self._scenario(stage)
            progress = self.progression.start_or_resume()
            stage = content.stages[progress.current_stage - 1]
            replay = ReplaySession(user_id=self.user.id, content_version=content.version,
                                   scenario_version_id=stage.scenario_version_id, current_stage=stage.number,
                                   checkpoint=0, revealed_candle_index=stage.initial_reveal_through)
            repo.store(self.db, replay)
        return self._snapshot(self._cursor(replay, progress), progress)

    def get(self) -> ReplayState:
        progress = self._locked_progress()
        replay = self._current_replay() if progress is not None else None
        if replay is None:
            raise ReplayError(404, "Tutorial replay not found")
        return self._snapshot(self._cursor(replay, progress), progress)

    def _owned_cursor(self, replay_id: UUID) -> tuple[Cursor, LevelProgress]:
        progress = self._locked_progress()
        replay = repo.get_replay(self.db, self.user.id, replay_id) if progress is not None else None
        if replay is None or replay.status not in ("active", "completed"):
            raise ReplayError(404, "Tutorial replay not found")
        if replay.status == "active" and self._current_replay().id != replay.id:
            raise _conflict()
        return self._cursor(replay, progress), progress

    def submit(self, replay_id: UUID, request: CheckpointAnswer) -> ReplayState:
        cursor, progress = self._owned_cursor(replay_id)
        replay = cursor.replay
        key = str(request.idempotencyKey)
        stored = {"position": request.position, "checkpointId": request.checkpointId, "answer": request.answer}
        prior = repo.get_submission(self.db, self.user.id, key)
        if prior is not None:
            if prior.replay_session_id != replay.id or json.dumps(prior.answer_payload, sort_keys=True) != json.dumps(stored, sort_keys=True):
                raise ReplayError(409, "Idempotency key already used for a different submission")
            return self._snapshot(cursor, progress)
        cursor.check_action(request)
        if cursor.submission is not None or not cursor.checkpoint.answer_fields:
            raise _conflict()
        _validate_answer(cursor.checkpoint, request.answer)
        result = self._evaluate(cursor, request.answer)
        submission = Submission(user_id=self.user.id, replay_session_id=replay.id,
                                stage=replay.current_stage, checkpoint=replay.checkpoint,
                                answer_payload=stored, evaluation_result=result.model_dump(mode="json"),
                                evaluated_at=datetime.now(timezone.utc), idempotency_key=key)
        repo.store(self.db, submission)
        cursor.submission = submission
        return self._snapshot(cursor, progress)

    def _evaluate(self, cursor: Cursor, answer: dict) -> Evaluation:
        if self.evaluator is None:
            raise ReplayError(503, "Checkpoint evaluation unavailable")
        scenario = cursor.scenario
        context = CheckpointContext(
            cursor.checkpoint, cursor.stage.number, cursor.replay.content_version, scenario.id,
            scenario.instrument, scenario.timeframe, tuple(self._visible(cursor)),
            deepcopy(scenario.answer_key), deepcopy(scenario.grading_config),
        )
        try:
            result = self.evaluator.evaluate(context, dict(answer))
            if isinstance(result, Evaluation):
                return Evaluation.model_validate_json(result.model_dump_json())
        except Exception:
            raise ReplayError(503, "Checkpoint evaluation unavailable") from None
        raise ReplayError(503, "Checkpoint evaluation unavailable")

    def _verify_stage(self, cursor: Cursor) -> None:
        # The sequential cursor represents acknowledgement-only checkpoints.
        # Independently verify all persisted evaluations before awarding progress.
        submissions = repo.list_stage_submissions(self.db, cursor.replay)
        for ordinal, checkpoint in enumerate(cursor.stage.checkpoints):
            if checkpoint.completion == "acknowledge":
                continue
            submission = submissions.get(ordinal)
            if (submission is None or submission.answer_payload.get("checkpointId") != checkpoint.id
                    or not _allows_advance(checkpoint, _feedback(submission))):
                raise _conflict()

    def advance(self, replay_id: UUID, request: ReplayAction) -> ReplayState:
        cursor, progress = self._owned_cursor(replay_id)
        cursor.check_action(request)
        if not cursor.allows_advance(cursor.feedback()):
            raise _conflict()
        replay = cursor.replay
        target = cursor.checkpoint.reveal_through
        if target is not None and replay.revealed_candle_index < target:
            replay.revealed_candle_index = target
        elif replay.checkpoint + 1 < len(cursor.stage.checkpoints):
            replay.checkpoint += 1
        else:
            self._verify_stage(cursor)
            progress = self.progression.complete_verified_stage(replay.current_stage)
            if progress.tutorial_completed:
                replay.status = "completed"
                replay.completed_at = datetime.now(timezone.utc)
            else:
                stage = cursor.content.stages[progress.current_stage - 1]
                self._scenario(stage)
                replay.current_stage = stage.number
                replay.checkpoint = 0
                replay.scenario_version_id = stage.scenario_version_id
                replay.revealed_candle_index = stage.initial_reveal_through
        self.db.flush()
        return self._snapshot(self._cursor(replay, progress), progress)


def _validate_answer(checkpoint: Checkpoint, answer: dict) -> None:
    if set(answer) != {field.name for field in checkpoint.answer_fields}:
        raise ReplayError(422, "Answer does not match the active checkpoint format")
    for field in checkpoint.answer_fields:
        value = answer[field.name]
        valid = {
            "text": type(value) is str,
            "number": type(value) in (int, float),
            "boolean": type(value) is bool,
            "choice": type(value) is str and value in field.choices,
        }
        if not valid[field.kind]:
            raise ReplayError(422, "Answer does not match the active checkpoint format")
