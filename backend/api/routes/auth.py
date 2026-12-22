
from fastapi import APIRouter, HTTPException, Request, status

from backend.schemas.auth import (
    AdminLoginRequest,
    AdminLoginResponse,
)
from backend.services.auth_service import (
    InvalidAdminCredentialsError,
    authenticate_admin,
)
from backend.services.login_rate_limiter import (
    get_login_block_seconds,
    record_failed_login,
    reset_login_attempts,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/login",
    response_model=AdminLoginResponse,
)
def admin_login(
    request: Request,
    login_request: AdminLoginRequest,
) -> AdminLoginResponse:
    ip_address = (
        request.client.host
        if request.client is not None
        else "unknown"
    )

    remaining_seconds = get_login_block_seconds(ip_address)

    if remaining_seconds:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(remaining_seconds)},
        )

    try:
        token = authenticate_admin(
            username=login_request.username,
            password=login_request.password,
        )

        reset_login_attempts(ip_address)

        return AdminLoginResponse(
            access_token=token,
        )

    except InvalidAdminCredentialsError:
        record_failed_login(ip_address)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
