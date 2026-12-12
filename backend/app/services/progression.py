"""Level 1 rules. Call operations inside a caller-owned database transaction."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app import repositories
from app.models import LevelProgress
from app.schemas.progression import ProgressionResponse, StageSummary, ProgressionState as State

STAGES = (
    ("Understand a Candle", "Understand OHLC, candle bodies, wicks, bullish and bearish closes, and timeframes."),
    ("Read Market Structure", "Identify swing highs, swing lows, HH/HL, LH/LL and sideways markets."),
    ("Find Important Price Levels", "Identify support and resistance zones."),
    ("Understand Breakouts", "Understand breakout attempts, acceptance, retests and failed breakouts."),
    ("Plan Risk Before a Trade", "Understand entry, stop, target, invalidation and position sizing."),
    ("First Market Challenge", "Combine candle, structure, level, breakout and risk concepts."),
)
ALL_STAGES = list(range(1, len(STAGES) + 1))


TRANSITIONS = {
    State.NOT_STARTED: frozenset({State.TUTORIAL_IN_PROGRESS}),
    State.TUTORIAL_IN_PROGRESS: frozenset({State.TUTORIAL_COMPLETED}),
    State.TUTORIAL_COMPLETED: frozenset({State.ASSESSMENT_AVAILABLE}),
    State.ASSESSMENT_AVAILABLE: frozenset({State.ASSESSMENT_IN_PROGRESS}),
    State.ASSESSMENT_IN_PROGRESS: frozenset({State.ASSESSMENT_AVAILABLE, State.GRADUATED}),
    State.GRADUATED: frozenset(),
}


class ProgressionConflict(Exception):
    """A caller attempted an invalid operation or the persisted state is inconsistent."""


def validate_transition(current: str, target: str) -> None:
    """Validate a state edge without mutating data or authorizing an assessment."""
    try:
        source, destination = State(current), State(target)
    except ValueError:
        raise ProgressionConflict("Unknown progression state") from None
    if source != destination and destination not in TRANSITIONS[source]:
        raise ProgressionConflict("Progression state transition is not allowed")


def assessment_lock_reason(progress: LevelProgress) -> str | None:
    if sorted(progress.completed_stages) != ALL_STAGES or not progress.tutorial_completed:
        return "tutorial_incomplete"
    if progress.state == State.ASSESSMENT_IN_PROGRESS:
        return "assessment_in_progress"
    if progress.state not in (State.ASSESSMENT_AVAILABLE, State.GRADUATED):
        return "assessment_not_available"
    return None


def assessment_is_eligible(progress: LevelProgress) -> bool:
    """Future assessment services must call this while holding the progress lock."""
    return assessment_lock_reason(progress) is None


class ProgressionService:
    def __init__(self, session: Session, user_id: UUID):
        self.session = session
        self.user_id = user_id

    def get_or_initialize(self) -> LevelProgress:
        progress = repositories.get_progress(self.session, self.user_id, for_update=True)
        if progress is None:
            repositories.initialize_level_one_progress(self.session, self.user_id)
            progress = repositories.get_progress(self.session, self.user_id, for_update=True)
        if progress is None:
            raise ProgressionConflict("Progression initialization failed")
        completed = sorted(progress.completed_stages)
        if completed != list(range(1, len(completed) + 1)):
            raise ProgressionConflict("Stored tutorial progress is not sequential")
        if progress.state not in TRANSITIONS:
            raise ProgressionConflict("Unknown progression state")
        if progress.tutorial_completed != (completed == ALL_STAGES):
            raise ProgressionConflict("Stored tutorial completion is inconsistent")
        if progress.state == State.NOT_STARTED and completed:
            raise ProgressionConflict("Unstarted tutorial has completed stages")
        early_states = (State.NOT_STARTED, State.TUTORIAL_IN_PROGRESS)
        expects_completed_tutorial = progress.state not in early_states
        if progress.tutorial_completed != expects_completed_tutorial:
            raise ProgressionConflict("Stored progression state is inconsistent")
        if progress.graduated != (progress.state == State.GRADUATED):
            raise ProgressionConflict("Stored graduation state is inconsistent")
        expected_stage = len(completed) + 1 if len(completed) < len(STAGES) else None
        # Older storage-only records may have a null initial stage or retain stage
        # six after completion. Normalize the cursor without changing achievements.
        if progress.current_stage != expected_stage:
            progress.current_stage = expected_stage
        return progress

    def start_or_resume(self) -> LevelProgress:
        progress = self.get_or_initialize()
        if progress.state == State.NOT_STARTED:
            validate_transition(progress.state, State.TUTORIAL_IN_PROGRESS)
            progress.state = State.TUTORIAL_IN_PROGRESS
        elif progress.state == State.TUTORIAL_COMPLETED:
            validate_transition(progress.state, State.ASSESSMENT_AVAILABLE)
            progress.state = State.ASSESSMENT_AVAILABLE
        self.session.flush()
        return progress

    def complete_verified_stage(self, stage_number: int) -> LevelProgress:
        """Internal only: the trusted tutorial engine must first verify checkpoints.

        No HTTP route exposes this operation, and no client assertion is accepted
        as proof. The future engine must share this session/transaction.
        """
        if type(stage_number) is not int or stage_number not in ALL_STAGES:
            raise ProgressionConflict("Stage must be an integer from 1 through 6")
        progress = self.get_or_initialize()
        if stage_number in progress.completed_stages:
            return progress
        if progress.state != State.TUTORIAL_IN_PROGRESS:
            raise ProgressionConflict("The tutorial must be started before completing a stage")
        if stage_number != progress.current_stage:
            raise ProgressionConflict("Stages must be completed sequentially")
        progress.completed_stages = [*progress.completed_stages, stage_number]
        if stage_number == len(STAGES):
            validate_transition(progress.state, State.TUTORIAL_COMPLETED)
            progress.state = State.TUTORIAL_COMPLETED
            progress.tutorial_completed = True
            progress.tutorial_completed_at = datetime.now(timezone.utc)
            progress.current_stage = None
            validate_transition(progress.state, State.ASSESSMENT_AVAILABLE)
            progress.state = State.ASSESSMENT_AVAILABLE
        else:
            progress.current_stage = stage_number + 1
        self.session.flush()
        return progress

    def snapshot(self, progress: LevelProgress) -> ProgressionResponse:
        stages = []
        for number, (title, objective) in enumerate(STAGES, start=1):
            status = "locked"
            if number in progress.completed_stages:
                status = "completed"
            elif number == progress.current_stage:
                status = "current"
            stages.append(StageSummary(number=number, title=title, objective=objective, status=status))
        return ProgressionResponse(
            levelId=1,
            state=progress.state,
            stages=stages,
            completedStages=sorted(progress.completed_stages),
            completedStagesCount=len(progress.completed_stages),
            currentStage=progress.current_stage,
            tutorialCompleted=progress.tutorial_completed,
            assessmentEligible=assessment_is_eligible(progress),
            assessmentLockReason=assessment_lock_reason(progress),
            bestScore=progress.best_score,
            graduated=progress.graduated,
            xpBalance=repositories.get_xp_balance(self.session, self.user_id),
        )
