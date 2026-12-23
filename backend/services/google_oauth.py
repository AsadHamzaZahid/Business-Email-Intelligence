import json
import secrets
import time

from google_auth_oauthlib.flow import Flow

from backend.core.config import settings
from backend.services.token_encryption import encrypt_token, decrypt_token


GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly"
]

OAUTH_STATE_TTL_SECONDS = 600


def generate_code_verifier() -> str:
    return secrets.token_urlsafe(64)


def create_oauth_state(code_verifier: str) -> str:
    if not code_verifier:
        raise ValueError("A PKCE code verifier is required.")

    payload = {
        "code_verifier": code_verifier,
        "issued_at": int(time.time()),
    }

    return encrypt_token(json.dumps(payload, separators=(",", ":")))


def read_oauth_state(state: str) -> str:
    try:
        payload = json.loads(decrypt_token(state))
    except (ValueError, TypeError):
        raise ValueError(
            "Invalid or expired Google authorization state."
        ) from None

    if not isinstance(payload, dict):
        raise ValueError("Invalid Google authorization state.")

    verifier = payload.get("code_verifier")
    issued_at = payload.get("issued_at")
    now = int(time.time())

    if (
        not isinstance(verifier, str)
        or len(verifier) < 43
        or not isinstance(issued_at, int)
        or issued_at > now + 30
        or now - issued_at > OAUTH_STATE_TTL_SECONDS
    ):
        raise ValueError(
            "Invalid or expired Google authorization state."
        )

    return verifier


def create_google_flow(
    state: str | None = None,
    code_verifier: str | None = None,
    autogenerate_code_verifier: bool = False,
    redirect_uri: str | None = None,
) -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri or settings.google_redirect_uri],
        }
    }

    return Flow.from_client_config(
        client_config,
        scopes=GMAIL_SCOPES,
        state=state,
        redirect_uri=redirect_uri or settings.google_redirect_uri,
        code_verifier=code_verifier,
        autogenerate_code_verifier=autogenerate_code_verifier,
    )


def create_authorization_url():
    code_verifier = generate_code_verifier()
    flow = create_google_flow(code_verifier=code_verifier)
    state = create_oauth_state(code_verifier)

    authorization_url, _ = flow.authorization_url(
        state=state,
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    return authorization_url, state, code_verifier
