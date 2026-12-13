import logging
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from alembic.script import ScriptDirectory
from alembic.util import CommandError
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Column, MetaData, String, Table, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["Health"])
version_table = Table("alembic_version", MetaData(), Column("version_num", String), schema="public")


@lru_cache(maxsize=1)
def expected_schema_heads() -> tuple[str, ...]:
    migrations = Path(__file__).resolve().parents[2] / "migrations"
    return tuple(ScriptDirectory(str(migrations)).get_heads())


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class DatabaseUnavailable(BaseModel):
    detail: Literal["Database unavailable"]


class NotReady(BaseModel):
    detail: Literal["Database schema is not ready"]


@router.get("", summary="Check whether the API is running")
def check_api() -> HealthResponse:
    return HealthResponse()


@router.get(
    "/ready",
    summary="Check database connectivity and application schema compatibility",
    responses={503: {"model": NotReady, "description": "Database schema is unavailable or incompatible"}},
)
def check_readiness(session: Annotated[Session, Depends(get_session)]) -> HealthResponse:
    try:
        expected = expected_schema_heads()
        revisions = set(session.scalars(select(version_table.c.version_num)))
    except (SQLAlchemyError, CommandError, OSError) as exc:
        logger.warning("PostgreSQL readiness check failed (%s)", type(exc).__name__)
    else:
        if len(expected) == 1 and revisions == set(expected):
            return HealthResponse()
    raise HTTPException(status_code=503, detail="Database schema is not ready")


@router.get(
    "/db",
    summary="Check whether PostgreSQL accepts queries",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": DatabaseUnavailable,
            "description": "PostgreSQL query failed",
        },
    },
)
def check_database(session: Annotated[Session, Depends(get_session)]) -> HealthResponse:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL health check failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    return HealthResponse()
