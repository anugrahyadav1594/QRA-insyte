import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.schemas.progression import ProgressionResponse, StartTutorialRequest
from app.services.progression import ProgressionConflict, ProgressionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/level1", tags=["Level 1 progression"], responses={
    401: {"description": "Authentication required"},
    409: {"description": "Progression state conflict"},
    503: {"description": "Authentication or database unavailable"},
})


@router.get("/progression", response_model=ProgressionResponse)
def get_progression(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ProgressionResponse:
    """Retrieve persistent progress, initializing it on the first authenticated visit."""
    try:
        with session.begin():
            service = ProgressionService(session, user.id)
            return service.snapshot(service.get_or_initialize())
    except ProgressionConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except SQLAlchemyError:
        logger.warning("Level 1 progression storage unavailable")
        raise HTTPException(503, "Progression storage unavailable") from None


@router.post("/tutorial/start", response_model=ProgressionResponse)
def start_tutorial(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    payload: StartTutorialRequest = StartTutorialRequest(),
) -> ProgressionResponse:
    """Start or resume saved tutorial progress. This action completes no stages."""
    try:
        with session.begin():
            service = ProgressionService(session, user.id)
            return service.snapshot(service.start_or_resume())
    except ProgressionConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except SQLAlchemyError:
        logger.warning("Level 1 progression storage unavailable")
        raise HTTPException(503, "Progression storage unavailable") from None
