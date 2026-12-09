"""Ownership-scoped access for routes using a verified CurrentUser dependency."""

from typing import Annotated, TypeVar
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app import repositories
from app.auth import CurrentUser, get_current_user
from app.db import get_session

T = TypeVar("T")


def require_owned(record: T | None) -> T:
    if record is None:
        raise HTTPException(404, "Record not found")
    return record


def require_permission(allowed: bool) -> None:
    """Use after authentication for explicit feature-level permission policies."""
    if not allowed:
        raise HTTPException(403, "Permission denied")


class OwnedRecords:
    def __init__(self, session: Session, user: CurrentUser):
        self.session = session
        self.user = user

    def profile(self):
        return require_owned(repositories.get_user(self.session, self.user.id))

    def progress(self):
        return require_owned(repositories.get_progress(self.session, self.user.id))

    def replay(self, replay_id: UUID):
        return require_owned(repositories.get_replay(self.session, self.user.id, replay_id))

    def attempt(self, attempt_id: UUID, *, for_update: bool = False):
        return require_owned(repositories.get_attempt(
            self.session, self.user.id, attempt_id, for_update=for_update
        ))

    def cases(self, attempt_id: UUID):
        self.attempt(attempt_id)
        return repositories.list_cases(self.session, self.user.id, attempt_id)

    def submission(self, idempotency_key: str):
        return require_owned(repositories.get_submission(self.session, self.user.id, idempotency_key))

    def xp_award(self, attempt_id: UUID):
        return require_owned(repositories.get_xp_award(self.session, self.user.id, attempt_id))

    def unlocks(self):
        return repositories.list_unlocks(self.session, self.user.id)


def get_owned_records(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> OwnedRecords:
    return OwnedRecords(session, user)
