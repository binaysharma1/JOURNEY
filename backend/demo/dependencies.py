from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from sqlmodel import Session

from crud.user_sessions import get_user_session_by_jti
from database import engine
from models.sessions import UserSession
from models.users import User
from utils.oauth import oauth2_scheme, verify_access_token


@dataclass(frozen=True)
class AuthenticatedSession:
    user: User
    user_session: UserSession


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


def get_current_session(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: Annotated[Session, Depends(get_session)],
) -> AuthenticatedSession:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = verify_access_token(token)
    except jwt.InvalidTokenError:
        raise credentials_exception from None

    subject = payload.get("sub")
    token_id = payload.get("jti")
    if not isinstance(subject, str) or not isinstance(token_id, str):
        raise credentials_exception

    user_session = get_user_session_by_jti(session, token_id)
    if user_session is None or user_session.revoked_at is not None:
        raise credentials_exception

    expires_at = user_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        raise credentials_exception

    user = session.get(User, user_session.user_id)
    if user is None or not user.is_active or user.email != subject:
        raise credentials_exception
    return AuthenticatedSession(user=user, user_session=user_session)


def get_current_user(
    current_session: Annotated[AuthenticatedSession, Depends(get_current_session)],
) -> User:
    return current_session.user
