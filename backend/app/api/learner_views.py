import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.schemas.learner_views import AssessmentResultView, CodexView, ProfileView
from app.services.learner_views import ViewUnavailable, assessment_result_view, codex_view, profile_view

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", responses={
    401: {"description": "Authentication required"},
    503: {"description": "Learner data unavailable"},
})

User = Annotated[CurrentUser, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_session)]
PRIVATE_HEADERS = {"Cache-Control": "no-store"}


def _read(response, session, view, *args):
    response.headers.update(PRIVATE_HEADERS)
    try:
        with session.begin():
            return view(session, *args)
    except ViewUnavailable as exc:
        raise HTTPException(exc.status, str(exc), headers=PRIVATE_HEADERS) from None
    except (SQLAlchemyError, ValidationError):
        logger.warning("Learner view data unavailable")
        raise HTTPException(503, "Learner data unavailable", headers=PRIVATE_HEADERS) from None


@router.get("/profile", response_model=ProfileView, tags=["Profile"],
            summary="Read the current learner's Profile")
def profile(response: Response, user: User, session: Database) -> ProfileView:
    return _read(response, session, profile_view, user.id)


@router.get("/codex/market-foundations", response_model=CodexView, tags=["Codex"],
            summary="Read the Market Foundations unlock and released content")
def codex(request: Request, response: Response, user: User, session: Database) -> CodexView:
    return _read(response, session, codex_view, user.id, request.app.state.learner_publication)


@router.get("/level1/assessment/attempts/{attempt_id}/result", response_model=AssessmentResultView,
            tags=["Level 1 assessment"], summary="Read an owned, finalized assessment result",
            responses={404: {"description": "Owned attempt not found"},
                       409: {"description": "Final result is unavailable"}})
def assessment_result(
    request: Request, response: Response, user: User, session: Database, attempt_id: UUID,
) -> AssessmentResultView:
    return _read(response, session, assessment_result_view, user.id, attempt_id, request.app.state.learner_publication)
