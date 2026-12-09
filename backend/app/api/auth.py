from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.auth import CurrentUser, get_current_user

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class IdentityResponse(BaseModel):
    id: UUID


@router.get("/me", response_model=IdentityResponse, responses={
    401: {"description": "Missing or invalid access token"},
    503: {"description": "Authentication or profile storage unavailable"},
})
def get_me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> IdentityResponse:
    return IdentityResponse(id=user.id)
