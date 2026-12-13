import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api.replay import Database, ReplayRoute, User
from app.schemas.assessment import (
    AssessmentEntry, AssessmentHint, AssessmentPosition, AssessmentState,
    QuestionCommand, StartAssessment, SubmitQuestion,
)
from app.services.assessment import AssessmentError, AssessmentService
from app.services.progression import ProgressionConflict
from app.services.rewards import RewardFinalizer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/level1/assessment", tags=["Level 1 assessment"], route_class=ReplayRoute,
                   responses={401: {"description": "Authentication required"}, 404: {"description": "Attempt not found"},
                              409: {"description": "Assessment locked or saved state conflict"},
                              413: {"description": "Request exceeds 8 KiB"}, 422: {"description": "Invalid command"},
                              429: {"description": "Write limit exceeded"}, 503: {"description": "Assessment unavailable"}})


def _run(request, user, session, operation, *args, reward_phase=False):
    if request.method == "POST" and not reward_phase:
        request.app.state.assessment_write_limit.check(user.id)
    service = AssessmentService(session, user, request.app.state.assessment_content)
    try:
        with session.begin():
            return operation(service, *args)
    except AssessmentError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except ProgressionConflict:
        raise HTTPException(409, "Assessment conflicts with saved progression") from None
    except IntegrityError:
        if reward_phase:
            logger.warning("Assessment reward transaction failed")
            raise HTTPException(503, "Assessment rewards unavailable; retry evaluation") from None
        raise HTTPException(409, "Assessment conflicts with saved state") from None
    except SQLAlchemyError:
        logger.warning("Assessment storage unavailable")
        raise HTTPException(503, "Assessment storage unavailable") from None
    except Exception:
        if not reward_phase:
            raise
        logger.warning("Assessment reward finalization unavailable")
        raise HTTPException(503, "Assessment rewards unavailable; retry evaluation") from None


@router.get("/entry", response_model=AssessmentEntry)
def entry(request: Request, user: User, session: Database) -> AssessmentEntry:
    return _run(request, user, session, AssessmentService.entry)


@router.post("/attempts", response_model=AssessmentState)
def start(request: Request, user: User, session: Database, command: StartAssessment = StartAssessment()) -> AssessmentState:
    return _run(request, user, session, AssessmentService.start, command)


@router.get("/attempts/current", response_model=AssessmentState)
def current(request: Request, user: User, session: Database) -> AssessmentState:
    return _run(request, user, session, AssessmentService.current)


@router.get("/attempts/{attempt_id}", response_model=AssessmentState)
def retrieve(request: Request, user: User, session: Database, attempt_id: UUID) -> AssessmentState:
    return _run(request, user, session, AssessmentService.retrieve, attempt_id)


@router.post("/attempts/{attempt_id}/questions", response_model=AssessmentState)
def submit(request: Request, user: User, session: Database, attempt_id: UUID, command: SubmitQuestion) -> AssessmentState:
    return _run(request, user, session, AssessmentService.submit, attempt_id, command)


@router.post("/attempts/{attempt_id}/hint", response_model=AssessmentState)
def hint(request: Request, user: User, session: Database, attempt_id: UUID, command: AssessmentHint) -> AssessmentState:
    return _run(request, user, session, AssessmentService.hint, attempt_id, command)


@router.post("/attempts/{attempt_id}/advance", response_model=AssessmentState)
def advance(request: Request, user: User, session: Database, attempt_id: UUID, command: QuestionCommand) -> AssessmentState:
    return _run(request, user, session, AssessmentService.advance, attempt_id, command)


@router.post("/attempts/{attempt_id}/evaluate", response_model=AssessmentState)
def evaluate(request: Request, user: User, session: Database, attempt_id: UUID, command: AssessmentPosition) -> AssessmentState:
    evaluated = _run(request, user, session, AssessmentService.evaluate, attempt_id, command)
    if evaluated.status != "evaluated":
        return evaluated
    # Commit grading first. A failed reward transaction can be retried without regrading.
    return _run(request, user, session, _finalize, attempt_id, reward_phase=True)


def _finalize(service: AssessmentService, attempt_id: UUID) -> AssessmentState:
    RewardFinalizer(service.db, service.user).finalize(attempt_id)
    return service.retrieve(attempt_id)
