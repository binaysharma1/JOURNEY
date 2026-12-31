from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session, select

from backend.demo.models.otp import EmailOTP
from utils.otp import hash_otp_code, otp_expiry_time


def get_otp_record(
    session: Session,
    email: str,
    purpose: str,
) -> EmailOTP | None:
    # Fetch the OTP record for a normalized email and purpose.
    normalized_email = email.strip().lower()
    statement = select(EmailOTP).where(
        EmailOTP.email == normalized_email,
        EmailOTP.purpose == purpose,
    )
    return session.exec(statement).first()


def upsert_otp_record(
    session: Session,
    email: str,
    otp_code: str,
    purpose: str = "register",
    pending_password_hash: str | None = None,
    ttl_minutes: int = 10,
) -> EmailOTP:
    # Create or replace an OTP record with a fresh hash, expiry, and attempt count.
    normalized_email = email.strip().lower()
    if purpose not in {"register", "reset"}:
        raise ValueError("OTP purpose must be 'register' or 'reset'")

    code_hash = hash_otp_code(otp_code, normalized_email)
    expires_at = otp_expiry_time(ttl_minutes)

    existing = get_otp_record(session, normalized_email, purpose)

    try:
        if existing:
            existing.code_hash = code_hash
            existing.pending_password_hash = pending_password_hash
            existing.attempts = 0
            existing.expires_at = expires_at
            session.add(existing)
            session.commit()
            session.refresh(existing)
            return existing

        record = EmailOTP(
            email=normalized_email,
            purpose=purpose,
            code_hash=code_hash,
            pending_password_hash=pending_password_hash,
            attempts=0,
            expires_at=expires_at,
        )
        session.add(record)
        session.commit()
        session.refresh(record)
        return record
    except IntegrityError:
        session.rollback()
        raise


def record_failed_otp_attempt(session: Session, otp_record: EmailOTP) -> EmailOTP:
    # Increment failed attempt counter on an OTP record.
    otp_record.attempts += 1
    session.add(otp_record)
    session.commit()
    session.refresh(otp_record)
    return otp_record


def delete_otp_record(
    session: Session,
    otp_record: EmailOTP,
    commit: bool = True,
) -> None:
    # Delete an expired or consumed OTP record.
    session.delete(otp_record)
    if commit:
        session.commit()


def restore_otp_record(
    session: Session,
    current_record: EmailOTP,
    previous_record: EmailOTP | None,
) -> None:
    if previous_record is None:
        session.delete(current_record)
    else:
        current_record.code_hash = previous_record.code_hash
        current_record.pending_password_hash = previous_record.pending_password_hash
        current_record.attempts = previous_record.attempts
        current_record.expires_at = previous_record.expires_at
        current_record.created_at = previous_record.created_at
        session.add(current_record)
    try:
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
