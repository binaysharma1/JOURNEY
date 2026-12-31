import hashlib
import hmac
import logging
import math
from datetime import UTC, datetime

from fastapi import HTTPException, Request, status
from sqlmodel import Session

from crud.rate_limits import consume_rate_limit_buckets
from utils.security import SECRET_KEY

logger = logging.getLogger(__name__)

LOGIN_EMAIL_MAX_REQUESTS = 5
LOGIN_IP_MAX_REQUESTS = 50
OTP_SEND_EMAIL_MAX_REQUESTS = 3
OTP_SEND_IP_MAX_REQUESTS = 30
OTP_VERIFY_EMAIL_MAX_REQUESTS = 5
OTP_VERIFY_IP_MAX_REQUESTS = 50
RATE_LIMIT_WINDOW_SECONDS = 15 * 60


def enforce_rate_limit(
    request: Request,
    session: Session,
    category: str,
    email: str,
    email_max_requests: int,
    ip_max_requests: int,
) -> None:
    client_host = request.client.host if request.client is not None else "unknown"
    scopes = (
        f"{category}:email:{email.strip().lower()}",
        f"{category}:ip:{client_host}",
    )
    scope_hashes = [
        hmac.new(
            SECRET_KEY.encode("utf-8"),
            scope.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        for scope in scopes
    ]
    now = datetime.now(UTC)
    bucket_results = consume_rate_limit_buckets(
        session,
        scope_hashes,
        [email_max_requests, ip_max_requests],
        RATE_LIMIT_WINDOW_SECONDS,
    )
    blocked_buckets = [
        reset_at
        for (attempts, reset_at), max_requests in zip(
            bucket_results,
            (email_max_requests, ip_max_requests),
            strict=True,
        )
        if attempts > max_requests
    ]
    if not blocked_buckets:
        return

    retry_after = max(
        1,
        math.ceil((max(blocked_buckets) - now).total_seconds()),
    )
    logger.warning(
        "Request rate limit exceeded",
        extra={"event": "rate_limit_exceeded", "category": category},
    )
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )
