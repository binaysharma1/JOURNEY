from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from backend.demo.models.sessions import UserSession


def create_user_session(
    session: Session,
    user_id: UUID,
    jti: str,
    expires_at: datetime,
) -> UserSession:
    user_session = UserSession(
        user_id=user_id,
        jti=jti,
        expires_at=expires_at,
    )
    session.add(user_session)
    try:
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    session.refresh(user_session)
    return user_session


def get_user_session_by_jti(session: Session, jti: str) -> UserSession | None:
    return session.exec(select(UserSession).where(UserSession.jti == jti)).first()


def revoke_user_session(
    session: Session,
    user_session: UserSession,
    commit: bool = True,
) -> UserSession:
    user_session.revoked_at = datetime.now(UTC)
    session.add(user_session)
    if commit:
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise
        session.refresh(user_session)
    return user_session


def revoke_user_sessions(
    session: Session,
    user_id: UUID,
    commit: bool = True,
) -> None:
    session.exec(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    if commit:
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise
