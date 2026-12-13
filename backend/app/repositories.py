"""Storage operations share the caller's session. The caller owns commit/rollback."""

from uuid import UUID
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert

from app.models import (
    AssessmentAttempt, AttemptCase, CodexUnlock, LevelProgress, ReplaySession,
    Scenario, ScenarioVersion, Submission, UserProfile, XPTransaction,
)

Record = (
    UserProfile | LevelProgress | ReplaySession | AssessmentAttempt | AttemptCase
    | Submission | XPTransaction | CodexUnlock | Scenario | ScenarioVersion
)


def ensure_identity_profile(session: Session, issuer: str, subject: UUID) -> UUID:
    session.execute(
        insert(UserProfile).values(auth_issuer=issuer, auth_subject=subject)
        .on_conflict_do_nothing(constraint="uq_user_auth_identity")
    )
    return session.scalars(select(UserProfile.id).where(
        UserProfile.auth_issuer == issuer, UserProfile.auth_subject == subject
    )).one()


def store(session: Session, record: Record) -> None:
    """Insert or persist a tracked record without committing the transaction."""
    session.add(record)
    session.flush()


def get_user(session: Session, user_id: UUID, *, for_update: bool = False) -> UserProfile | None:
    query = select(UserProfile).where(UserProfile.id == user_id)
    if for_update:
        query = query.with_for_update()
    return session.scalar(query)


def get_progress(session: Session, user_id: UUID, level_id: int = 1, *, for_update: bool = False) -> LevelProgress | None:
    query = select(LevelProgress).where(LevelProgress.user_id == user_id, LevelProgress.level_id == level_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return session.scalar(query)


def initialize_level_one_progress(session: Session, user_id: UUID) -> None:
    session.execute(
        insert(LevelProgress).values(user_id=user_id, level_id=1, current_stage=1)
        .on_conflict_do_nothing(constraint="uq_progress_user_level")
    )


def _xp_balance_query(user_id: UUID):
    return select(func.coalesce(func.sum(XPTransaction.xp_earned), 0)).where(XPTransaction.user_id == user_id)


def get_xp_balance(session: Session, user_id: UUID) -> Decimal:
    return session.scalar(_xp_balance_query(user_id))


def get_profile_view_state(session: Session, user_id: UUID) -> tuple[LevelProgress | None, Decimal]:
    # One statement sees a consistent snapshot even while finalization commits.
    progress, balance = session.execute(
        select(LevelProgress, _xp_balance_query(user_id).scalar_subquery())
        .select_from(UserProfile)
        .outerjoin(LevelProgress, (LevelProgress.user_id == UserProfile.id) & (LevelProgress.level_id == 1))
        .where(UserProfile.id == user_id)
    ).one()
    return progress, balance


def get_market_foundations_view_state(session: Session, user_id: UUID):
    return session.execute(
        select(LevelProgress.graduated, CodexUnlock.created_at)
        .select_from(UserProfile)
        .outerjoin(LevelProgress, (LevelProgress.user_id == UserProfile.id) & (LevelProgress.level_id == 1))
        .outerjoin(CodexUnlock, (CodexUnlock.user_id == UserProfile.id)
                   & (CodexUnlock.entry_id == "market-foundations") & (CodexUnlock.level_id == 1))
        .where(UserProfile.id == user_id)
    ).one()


def get_replay(session: Session, user_id: UUID, replay_id: UUID) -> ReplaySession | None:
    return session.scalar(select(ReplaySession).where(ReplaySession.id == replay_id, ReplaySession.user_id == user_id))


def recent_tutorial_replays(session: Session, user_id: UUID, status: str) -> list[ReplaySession]:
    return list(session.scalars(select(ReplaySession).where(
        ReplaySession.user_id == user_id, ReplaySession.level_id == 1, ReplaySession.status == status,
    ).order_by(ReplaySession.created_at.desc(), ReplaySession.id).limit(2)
      .execution_options(populate_existing=True)))


def get_checkpoint_submission(session: Session, replay: ReplaySession) -> Submission | None:
    return session.scalar(select(Submission).where(
        Submission.user_id == replay.user_id, Submission.replay_session_id == replay.id,
        Submission.stage == replay.current_stage, Submission.checkpoint == replay.checkpoint,
    ))


def list_stage_submissions(session: Session, replay: ReplaySession) -> dict[int, Submission]:
    rows = session.scalars(select(Submission).where(
        Submission.user_id == replay.user_id, Submission.replay_session_id == replay.id,
        Submission.stage == replay.current_stage,
    ))
    return {submission.checkpoint: submission for submission in rows}


def get_attempt(session: Session, user_id: UUID, attempt_id: UUID, *, for_update: bool = False) -> AssessmentAttempt | None:
    query = select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id, AssessmentAttempt.user_id == user_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return session.scalar(query)


def list_attempts(session: Session, user_id: UUID, *, limit: int = 50, offset: int = 0) -> list[AssessmentAttempt]:
    return list(session.scalars(select(AssessmentAttempt).where(AssessmentAttempt.user_id == user_id)
                .order_by(AssessmentAttempt.created_at, AssessmentAttempt.id).limit(limit).offset(offset)))


def list_cases(session: Session, user_id: UUID, attempt_id: UUID) -> list[AttemptCase]:
    return list(session.scalars(select(AttemptCase).join(AssessmentAttempt)
                .where(AssessmentAttempt.user_id == user_id, AssessmentAttempt.id == attempt_id)
                .order_by(AttemptCase.case_order)))


def assessment_attempts_by_activity(
    session: Session, user_id: UUID, *, active: bool, completed_only: bool = False,
) -> list[AssessmentAttempt]:
    terminal = ("completed", "invalidated")
    if active:
        status = AssessmentAttempt.status.not_in(terminal)
    else:
        status = AssessmentAttempt.status.in_(("completed",) if completed_only else terminal)
    return list(session.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.user_id == user_id, AssessmentAttempt.level_id == 1, status,
    ).order_by(AssessmentAttempt.created_at.desc(), AssessmentAttempt.id.desc()).limit(2 if active else 1)
      .execution_options(populate_existing=True)))


def list_question_answers(session: Session, user_id: UUID, attempt_id: UUID) -> list[Submission]:
    return list(session.scalars(select(Submission).where(
        Submission.user_id == user_id, Submission.attempt_id == attempt_id, Submission.question_id.is_not(None),
    )))


def get_submission(session: Session, user_id: UUID, idempotency_key: str) -> Submission | None:
    return session.scalar(select(Submission).where(Submission.user_id == user_id, Submission.idempotency_key == idempotency_key))


def get_xp_award(session: Session, user_id: UUID, attempt_id: UUID) -> XPTransaction | None:
    return session.scalar(select(XPTransaction).where(XPTransaction.user_id == user_id, XPTransaction.attempt_id == attempt_id))


def list_unlocks(session: Session, user_id: UUID) -> list[CodexUnlock]:
    return list(session.scalars(select(CodexUnlock).where(CodexUnlock.user_id == user_id).order_by(CodexUnlock.created_at)))


def get_market_foundations_unlock(session: Session, user_id: UUID) -> CodexUnlock | None:
    return session.scalar(select(CodexUnlock).where(
        CodexUnlock.user_id == user_id, CodexUnlock.entry_id == "market-foundations",
    ).with_for_update())


def get_scenario(session: Session, scenario_id: UUID, *, for_update: bool = False) -> Scenario | None:
    if for_update:
        return session.scalar(select(Scenario).where(Scenario.id == scenario_id).with_for_update())
    return session.get(Scenario, scenario_id)


def get_scenario_version(
    session: Session, scenario_id: UUID, version: int, *, for_update: bool = False,
) -> ScenarioVersion | None:
    """Returns private content, including answers. Never serialize directly to clients."""
    query = select(ScenarioVersion).where(
        ScenarioVersion.scenario_id == scenario_id, ScenarioVersion.version == version
    )
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return session.scalar(query)


def next_scenario_version(session: Session, scenario_id: UUID) -> int:
    return session.scalar(select(func.coalesce(func.max(ScenarioVersion.version), 0) + 1)
                          .where(ScenarioVersion.scenario_id == scenario_id))


def get_pinned_scenario_version(session: Session, version_id: UUID) -> ScenarioVersion | None:
    return session.get(ScenarioVersion, version_id)


def catalog_candidates(session: Session, *, approval: dict, tags: tuple[str, ...], metadata: dict,
                       excluded: frozenset[UUID], only: frozenset[UUID] | None, limit: int):
    version = ScenarioVersion
    filters = {"catalog_approval": approval, "metadata": metadata}
    rank = func.row_number().over(partition_by=version.scenario_id, order_by=version.version.desc())
    query = select(version.scenario_id, version.id, version.version, rank.label("rank")).where(
        version.status == "published", version.validation_status == "validated",
        version.usage_rights_status == "approved", version.provenance.contains(filters),
        version.scenario_id.not_in(excluded),
    )
    if tags:
        query = query.where(version.tags.contains(list(tags)))
    if only is not None:
        query = query.where(version.scenario_id.in_(only))
    ranked = query.subquery()
    return session.execute(select(ranked.c.scenario_id, ranked.c.id, ranked.c.version)
                           .where(ranked.c.rank == 1).order_by(ranked.c.scenario_id).limit(limit)).all()


def owned_replay_window(session: Session, user_id: UUID, replay_id: UUID):
    version = ScenarioVersion
    return session.execute(select(
        ReplaySession.revealed_candle_index, version.candles, version.provenance,
        version.status, version.validation_status, version.usage_rights_status,
    ).join(version, ReplaySession.scenario_version_id == version.id).where(
        ReplaySession.id == replay_id, ReplaySession.user_id == user_id,
    )).one_or_none()
