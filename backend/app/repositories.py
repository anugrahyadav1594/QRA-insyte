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


def get_xp_balance(session: Session, user_id: UUID) -> Decimal:
    return session.scalar(
        select(func.coalesce(func.sum(XPTransaction.xp_earned), 0))
        .where(XPTransaction.user_id == user_id)
    )


def get_replay(session: Session, user_id: UUID, replay_id: UUID) -> ReplaySession | None:
    return session.scalar(select(ReplaySession).where(ReplaySession.id == replay_id, ReplaySession.user_id == user_id))


def get_attempt(session: Session, user_id: UUID, attempt_id: UUID, *, for_update: bool = False) -> AssessmentAttempt | None:
    query = select(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id, AssessmentAttempt.user_id == user_id)
    if for_update:
        query = query.with_for_update()
    return session.scalar(query)


def list_attempts(session: Session, user_id: UUID, *, limit: int = 50, offset: int = 0) -> list[AssessmentAttempt]:
    return list(session.scalars(select(AssessmentAttempt).where(AssessmentAttempt.user_id == user_id)
                .order_by(AssessmentAttempt.created_at, AssessmentAttempt.id).limit(limit).offset(offset)))


def list_cases(session: Session, user_id: UUID, attempt_id: UUID) -> list[AttemptCase]:
    return list(session.scalars(select(AttemptCase).join(AssessmentAttempt)
                .where(AssessmentAttempt.user_id == user_id, AssessmentAttempt.id == attempt_id)
                .order_by(AttemptCase.case_order)))


def get_submission(session: Session, user_id: UUID, idempotency_key: str) -> Submission | None:
    return session.scalar(select(Submission).where(Submission.user_id == user_id, Submission.idempotency_key == idempotency_key))


def get_xp_award(session: Session, user_id: UUID, attempt_id: UUID) -> XPTransaction | None:
    return session.scalar(select(XPTransaction).where(XPTransaction.user_id == user_id, XPTransaction.attempt_id == attempt_id))


def list_unlocks(session: Session, user_id: UUID) -> list[CodexUnlock]:
    return list(session.scalars(select(CodexUnlock).where(CodexUnlock.user_id == user_id).order_by(CodexUnlock.created_at)))


def get_scenario(session: Session, scenario_id: UUID) -> Scenario | None:
    return session.get(Scenario, scenario_id)


def get_scenario_version(session: Session, scenario_id: UUID, version: int) -> ScenarioVersion | None:
    """Returns private content, including answers. Never serialize directly to clients."""
    return session.scalar(select(ScenarioVersion).where(
        ScenarioVersion.scenario_id == scenario_id, ScenarioVersion.version == version
    ))
