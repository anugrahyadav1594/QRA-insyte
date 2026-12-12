import logging
from collections import OrderedDict
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.schemas.progression import StartTutorialRequest
from app.schemas.replay import CheckpointAnswer, ReplayAction, ReplayState
from app.services.progression import ProgressionConflict
from app.services.replay import ReplayError, ReplayService

logger = logging.getLogger(__name__)
MAX_BODY_BYTES = 8192


class ReplayRoute(APIRoute):
    """Bound the body before JSON decoding and omit raw inputs from validation errors."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            if request.method == "POST":
                data = bytearray()
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_BODY_BYTES:
                        raise HTTPException(413, "Replay request is too large")
                    data.extend(chunk)

                async def receive():
                    return {"type": "http.request", "body": bytes(data), "more_body": False}

                request = Request(request.scope, receive=receive)
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Invalid replay request") from None

        return handle


class ReplayWriteLimit:
    """Short, process-local fixed windows keyed by verified user ID."""

    def __init__(self, *, requests: int = 30, seconds: int = 10, capacity: int = 10_000):
        self.requests, self.seconds, self.capacity = requests, seconds, capacity
        self.windows: OrderedDict[UUID, tuple[float, int]] = OrderedDict()
        self.lock = Lock()

    def check(self, user_id: UUID) -> None:
        with self.lock:
            now = monotonic()
            while self.windows and next(iter(self.windows.values()))[0] <= now - self.seconds:
                self.windows.popitem(last=False)
            window = self.windows.get(user_id)
            if ((window is None and len(self.windows) >= self.capacity)
                    or (window is not None and window[1] >= self.requests)):
                raise HTTPException(429, "Too many replay requests", headers={"Retry-After": str(self.seconds)})
            start, count = window or (now, 0)
            self.windows[user_id] = (start, count + 1)


router = APIRouter(prefix="/api/v1/level1/tutorial", tags=["Level 1 replay"], route_class=ReplayRoute,
                   responses={401: {"description": "Authentication required"},
                              404: {"description": "Replay not found"},
                              409: {"description": "Replay state conflict"},
                              503: {"description": "Required content or service unavailable"}})
WRITE_RESPONSES = {413: {"description": "Replay request exceeds 8 KiB"},
                   422: {"description": "Invalid replay request"}, 429: {"description": "Write limit exceeded"}}

User = Annotated[CurrentUser, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_session)]


def _run(request: Request, user: CurrentUser, session: Session, operation, *args, write=False):
    if write:
        request.app.state.replay_write_limit.check(user.id)
    service = ReplayService(session, user, request.app.state.tutorial_library, request.app.state.checkpoint_evaluator)
    try:
        with session.begin():
            return operation(service, *args)
    except ReplayError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except ProgressionConflict:
        raise HTTPException(409, "Replay conflicts with saved progression") from None
    except SQLAlchemyError:
        logger.warning("Tutorial replay storage unavailable")
        raise HTTPException(503, "Replay storage unavailable") from None


@router.get("", response_model=ReplayState)
def get_tutorial(request: Request, user: User, session: Database) -> ReplayState:
    """Retrieve the user's saved replay, including only the visible candles and active prompt."""
    return _run(request, user, session, ReplayService.get)


@router.post("/replay/start", response_model=ReplayState, responses=WRITE_RESPONSES)
def start_replay(request: Request, user: User, session: Database,
                 payload: StartTutorialRequest = StartTutorialRequest()) -> ReplayState:
    """Start or resume the approved replay. The existing progression start is separate."""
    return _run(request, user, session, ReplayService.start, write=True)


@router.post("/replay/{replay_id}/submit", response_model=ReplayState, responses=WRITE_RESPONSES)
def submit(request: Request, user: User, session: Database, replay_id: UUID, payload: CheckpointAnswer) -> ReplayState:
    """Evaluate and persist an answer for the current owned checkpoint."""
    return _run(request, user, session, ReplayService.submit, replay_id, payload, write=True)


@router.post("/replay/{replay_id}/advance", response_model=ReplayState, responses=WRITE_RESPONSES)
def advance(request: Request, user: User, session: Database, replay_id: UUID, payload: ReplayAction) -> ReplayState:
    """Perform one authored advancement at the supplied current position."""
    return _run(request, user, session, ReplayService.advance, replay_id, payload, write=True)
