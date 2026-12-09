"""Supabase signature verification and provider-independent current-user context."""

from dataclasses import dataclass
import logging
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError
from sqlalchemy.exc import SQLAlchemyError

from app import repositories
from app.config import Settings

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False, scheme_name="SupabaseAccessToken")


@dataclass(frozen=True)
class VerifiedIdentity:
    issuer: str
    subject: UUID


@dataclass(frozen=True)
class CurrentUser:
    id: UUID


class InvalidToken(Exception):
    pass


class AuthUnavailable(Exception):
    pass


class PublicKeyClient(PyJWKClient):
    def get_signing_keys(self, refresh: bool = False):
        try:
            return super().get_signing_keys(refresh)
        except (jwt.PyJWTError, ValueError, TypeError, KeyError):
            # Network errors and unusable provider responses are availability
            # failures. An unknown kid in a usable key set remains invalid.
            raise AuthUnavailable() from None


class SupabaseTokenVerifier:
    def __init__(self, settings: Settings):
        self.issuer = settings.supabase_url + "/auth/v1" if settings.supabase_url else ""
        self.audience = settings.supabase_jwt_audience
        self.keys = PublicKeyClient(
            self.issuer + "/.well-known/jwks.json",
            cache_keys=False,
            lifespan=300,
            timeout=5,
        ) if self.issuer else None

    def verify(self, token: str) -> VerifiedIdentity:
        if not self.keys:
            raise AuthUnavailable()
        if len(token) > 16384:
            raise InvalidToken()
        try:
            header = jwt.get_unverified_header(token)
            # The header selects only a known algorithm and a key from our fixed
            # project endpoint. Token-provided URLs are never used.
            algorithm = header.get("alg")
            if algorithm not in ("ES256", "RS256") or not isinstance(header.get("kid"), str):
                raise InvalidToken()
            key = self.keys.get_signing_key(header["kid"])
            if key.algorithm_name != algorithm:
                raise InvalidToken()
            claims = jwt.decode(
                token,
                key.key,
                algorithms=[algorithm],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["exp", "iat", "iss", "aud", "sub", "role", "is_anonymous"]},
            )
            if claims["role"] != "authenticated" or claims["is_anonymous"] is not False:
                raise InvalidToken()
            return VerifiedIdentity(issuer=self.issuer, subject=UUID(claims["sub"]))
        except PyJWKClientConnectionError:
            raise AuthUnavailable() from None
        except PyJWKClientError:
            raise InvalidToken() from None
        except (jwt.InvalidTokenError, ValueError, TypeError, KeyError, OverflowError):
            raise InvalidToken() from None


def get_verifier(request: Request) -> SupabaseTokenVerifier:
    return request.app.state.token_verifier


def verify_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    verifier: Annotated[SupabaseTokenVerifier, Depends(get_verifier)],
) -> VerifiedIdentity:
    if credentials is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    try:
        return verifier.verify(credentials.credentials)
    except InvalidToken:
        raise HTTPException(401, "Invalid access token", headers={"WWW-Authenticate": "Bearer"}) from None
    except AuthUnavailable:
        logger.warning("Authentication verification unavailable")
        raise HTTPException(503, "Authentication service unavailable") from None


def get_current_user(
    request: Request,
    identity: Annotated[VerifiedIdentity, Depends(verify_identity)],
) -> CurrentUser:
    # Provisioning is its own short transaction. Future request operations retain
    # independent transaction ownership through the existing get_session dependency.
    try:
        with request.app.state.session_factory.begin() as session:
            user_id = repositories.ensure_identity_profile(session, identity.issuer, identity.subject)
        return CurrentUser(id=user_id)
    except SQLAlchemyError:
        logger.warning("Authenticated profile storage unavailable")
        raise HTTPException(503, "User storage unavailable") from None
