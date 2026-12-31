from fastapi.security import OAuth2PasswordBearer

from utils.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/token")


def verify_access_token(token: str) -> dict[str, object]:
    return decode_access_token(token)
