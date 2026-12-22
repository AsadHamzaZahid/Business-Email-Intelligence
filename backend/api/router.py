
from fastapi import APIRouter, Depends

from backend.api.auth_dependencies import require_admin
from backend.api.routes import (
    accounts,
    actions,
    auth,
    emails,
    google_auth,
    health,
)


api_router = APIRouter()

# Public routes
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(google_auth.router)

# Protected routes: administrator authentication required
api_router.include_router(
    accounts.router,
    dependencies=[Depends(require_admin)],
)

api_router.include_router(
    emails.router,
    dependencies=[Depends(require_admin)],
)

api_router.include_router(
    actions.router,
    dependencies=[Depends(require_admin)],
)
