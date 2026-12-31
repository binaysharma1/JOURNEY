import asyncio
import logging
from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    status,
)
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session

from crud.otp_store import (
    delete_otp_record,
    get_otp_record,
    record_failed_otp_attempt,
    restore_otp_record,
    upsert_otp_record,
)
from crud.users import get_user_by_email, update_user_password
from crud.user_sessions import (
    create_user_session,
    revoke_user_session,
    revoke_user_sessions,
)
from dependencies import (
    AuthenticatedSession,
    get_current_session,
    get_current_user,
    get_session,
)
from models.otp import EmailOTP
from models.users import User
from schemas.users import (
    ForgotPasswordRequest,
    MessageResponse,
    OTPVerifyInput,
    RegisterOTPResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserRead,
)
from utils.email import send_login_alert, send_otp_email
from utils.otp import (
    MAX_OTP_ATTEMPTS,
    generate_otp_code,
    is_otp_expired,
    verify_otp_code,
)
from utils.rate_limit import (
    LOGIN_EMAIL_MAX_REQUESTS,
    LOGIN_IP_MAX_REQUESTS,
    OTP_SEND_EMAIL_MAX_REQUESTS,
    OTP_SEND_IP_MAX_REQUESTS,
    OTP_VERIFY_EMAIL_MAX_REQUESTS,
    OTP_VERIFY_IP_MAX_REQUESTS,
    enforce_rate_limit,
)
from utils.security import (
    access_token_expiry_time,
    create_access_token,
    hash_password,
    verify_password,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])


def _normalized_email(email: str) -> str:
    return email.strip().lower()


def _get_verified_otp(
    session: Session,
    request: Request,
    email: str,
    otp_code: str,
    purpose: str,
    invalid_detail: str = "Invalid or expired OTP",
    expired_detail: str = "Invalid or expired OTP",
    locked_detail: str = "Too many invalid OTP attempts",
) -> EmailOTP:
    enforce_rate_limit(
        request,
        session,
        f"otp_verify:{purpose}",
        email,
        OTP_VERIFY_EMAIL_MAX_REQUESTS,
        OTP_VERIFY_IP_MAX_REQUESTS,
    )
    otp_record = get_otp_record(session, email, purpose)
    if otp_record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=invalid_detail,
        )

    if is_otp_expired(otp_record.expires_at):
        delete_otp_record(session, otp_record)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=expired_detail,
        )

    if otp_record.attempts >= MAX_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=locked_detail,
        )

    if not verify_otp_code(otp_code, email, otp_record.code_hash):
        record_failed_otp_attempt(session, otp_record)
        logger.warning(
            "OTP verification failed",
            extra={"event": "otp_verification_failed", "purpose": purpose},
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=invalid_detail,
        )

    return otp_record


def _send_otp_or_restore(
    session: Session,
    email: str,
    code: str,
    purpose: str,
    current_record: EmailOTP,
    previous_record: EmailOTP | None,
) -> None:
    try:
        asyncio.run(send_otp_email(email, code, purpose))
    except Exception as delivery_error:
        logger.error(
            "OTP email delivery failed; restoring prior OTP state",
            extra={"event": "otp_email_failed", "purpose": purpose},
        )
        try:
            restore_otp_record(session, current_record, previous_record)
        except SQLAlchemyError:
            logger.exception(
                "Could not restore OTP state after email delivery failure",
                extra={"event": "otp_state_restore_failed", "purpose": purpose},
            )
            if purpose == "register":
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Could not deliver verification email. Please try again later.",
                ) from delivery_error
            return

        if purpose == "register":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not deliver verification email. Please try again later.",
            ) from delivery_error


def _issue_access_token(session: Session, user: User) -> TokenResponse:
    expires_at = access_token_expiry_time()
    token_id = str(uuid4())
    access_token = create_access_token(
        data={"sub": user.email, "jti": token_id},
        expires_at=expires_at,
    )
    create_user_session(session, user.id, token_id, expires_at)
    return TokenResponse(access_token=access_token)


def _login(
    email: str,
    password: str,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session,
) -> TokenResponse:
    email = _normalized_email(email)
    enforce_rate_limit(
        request,
        session,
        "login",
        email,
        LOGIN_EMAIL_MAX_REQUESTS,
        LOGIN_IP_MAX_REQUESTS,
    )
    user = get_user_by_email(session, email)
    if (
        user is None
        or not user.is_active
        or not verify_password(password, user.hashed_password)
    ):
        logger.warning(
            "Authentication failed",
            extra={"event": "authentication_failed", "method": "password"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token_response = _issue_access_token(session, user)
    background_tasks.add_task(
        send_login_alert,
        email=user.email,
        username=user.email,
    )
    logger.info(
        "Authentication succeeded",
        extra={"event": "authentication_succeeded", "method": "password"},
    )
    return token_response


@router.post(
    "/register/request-otp",
    response_model=RegisterOTPResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_registration_otp(
    payload: UserCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> RegisterOTPResponse:
    email = _normalized_email(str(payload.email))
    enforce_rate_limit(
        request,
        session,
        "otp_send",
        email,
        OTP_SEND_EMAIL_MAX_REQUESTS,
        OTP_SEND_IP_MAX_REQUESTS,
    )
    if get_user_by_email(session, email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    otp_code = generate_otp_code()
    pending_password_hash = hash_password(payload.password)
    previous_record = get_otp_record(session, email, "register")
    previous_snapshot = (
        previous_record.model_copy() if previous_record is not None else None
    )
    otp_record = upsert_otp_record(
        session,
        email,
        otp_code,
        purpose="register",
        pending_password_hash=pending_password_hash,
    )
    _send_otp_or_restore(
        session,
        email,
        otp_code,
        "register",
        otp_record,
        previous_snapshot,
    )
    return RegisterOTPResponse(
        message="A registration verification code has been sent.",
        email=email,
    )


@router.post(
    "/register/verify-otp",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def verify_register_otp(
    payload: OTPVerifyInput,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> User:
    email = _normalized_email(str(payload.email))
    if get_user_by_email(session, email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    otp_record = _get_verified_otp(
        session,
        request,
        email,
        payload.otp_code,
        "register",
    )

    if otp_record.pending_password_hash is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pending registration data missing",
        )

    user = User(email=email, hashed_password=otp_record.pending_password_hash)
    session.add(user)
    session.delete(otp_record)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from error

    session.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLogin,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
    return _login(
        str(payload.email),
        payload.password,
        request,
        background_tasks,
        session,
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> MessageResponse:
    email = _normalized_email(str(payload.email))
    enforce_rate_limit(
        request,
        session,
        "otp_send",
        email,
        OTP_SEND_EMAIL_MAX_REQUESTS,
        OTP_SEND_IP_MAX_REQUESTS,
    )
    if get_user_by_email(session, email):
        otp_code = generate_otp_code()
        previous_record = get_otp_record(session, email, "reset")
        previous_snapshot = (
            previous_record.model_copy() if previous_record is not None else None
        )
        otp_record = upsert_otp_record(
            session,
            email,
            otp_code,
            purpose="reset",
            pending_password_hash=None,
        )
        _send_otp_or_restore(
            session,
            email,
            otp_code,
            "reset",
            otp_record,
            previous_snapshot,
        )

    return MessageResponse(
        message=(
            "If that email is registered, a reset code may be sent. "
            "If you do not receive it, try again later."
        )
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> MessageResponse:
    email = _normalized_email(str(payload.email))
    otp_record = _get_verified_otp(
        session,
        request,
        email,
        payload.otp_code,
        "reset",
        invalid_detail="Invalid or expired OTP code",
        expired_detail="OTP code has expired",
        locked_detail="Too many failed OTP attempts",
    )
    user = get_user_by_email(session, email)
    if user is None:
        delete_otp_record(session, otp_record)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP code",
        )

    update_user_password(session, user, payload.new_password, commit=False)
    delete_otp_record(session, otp_record, commit=False)
    revoke_user_sessions(session, user.id, commit=False)
    try:
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    logger.info("Password reset succeeded", extra={"event": "password_reset"})
    return MessageResponse(message="Password has been reset successfully.")


@router.post("/token", response_model=TokenResponse)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
    return _login(
        form_data.username,
        form_data.password,
        request,
        background_tasks,
        session,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    current_session: Annotated[AuthenticatedSession, Depends(get_current_session)],
    session: Annotated[Session, Depends(get_session)],
) -> MessageResponse:
    revoke_user_session(session, current_session.user_session)
    logger.info("User logged out", extra={"event": "logout"})
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=UserRead)
def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    return current_user
