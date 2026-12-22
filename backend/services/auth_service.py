
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from backend.core.config import settings


ALGORITHM = "HS256"

password_hasher = PasswordHash.recommended()


class InvalidAdminCredentialsError(Exception):
    """Raised when administrator credentials are invalid."""


def verify_admin_credentials(
    username: str,
    password: str,
) -> bool:
    if username != settings.admin_username:
        return False

    return password_hasher.verify(
        password,
        settings.admin_password_hash,
    )


def authenticate_admin(
    username: str,
    password: str,
) -> str:
    if not verify_admin_credentials(username, password):
        raise InvalidAdminCredentialsError(
            "Invalid administrator credentials."
        )

    return create_access_token(username)


def create_access_token(username: str) -> str:
    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )

    payload = {
        "sub": username,
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )
