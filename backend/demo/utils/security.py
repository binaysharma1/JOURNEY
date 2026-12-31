import os
from datetime import UTC, datetime, timedelta

import jwt
from dotenv import load_dotenv
from passlib.context import CryptContext

load_dotenv()


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
if ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
    raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be greater than zero")

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be configured")

MAX_PASSWORD_BYTES = 72


def validate_password_length(password: str) -> str:
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} UTF-8 bytes")
    return password


def hash_password(password: str) -> str:
    return pwd_context.hash(validate_password_length(password))


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if len(plain_password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return False
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    data: dict[str, object],
    expires_at: datetime | None = None,
) -> str:
    data_to_encode = data.copy()
    expire = expires_at or access_token_expiry_time()
    data_to_encode.update({"exp": expire})
    return jwt.encode(data_to_encode, SECRET_KEY, algorithm="HS256")


def access_token_expiry_time() -> datetime:
    return (datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)).replace(
        microsecond=0
    )


def decode_access_token(token: str) -> dict[str, object]:
    return jwt.decode(
        token,
        SECRET_KEY,
        algorithms=["HS256"],
        options={"require": ["exp", "sub", "jti"]},
    )
