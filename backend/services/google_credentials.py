
from datetime import timezone
from uuid import UUID

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.models import EmailAccount, OAuthCredential
from backend.services.token_encryption import (
    decrypt_token,
    encrypt_token,
)


GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"


def get_valid_google_credentials(
    db: Session,
    account_id: UUID,
) -> Credentials:
    account = db.scalar(
        select(EmailAccount).where(
            EmailAccount.id == account_id
        )
    )

    if account is None:
        raise ValueError("Gmail account not found.")

    stored = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.email_account_id == account.id
        )
    )

    if stored is None:
        raise ValueError("OAuth credentials not found.")

    access_token = decrypt_token(
        stored.encrypted_access_token
    )

    refresh_token = (
        decrypt_token(stored.encrypted_refresh_token)
        if stored.encrypted_refresh_token
        else None
    )

    # Google Auth expects a naive UTC datetime.
    expiry = stored.token_expiry

    if expiry is not None and expiry.tzinfo is not None:
        expiry = expiry.astimezone(
            timezone.utc
        ).replace(tzinfo=None)

    credentials = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri=GOOGLE_TOKEN_URI,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=stored.scopes,
        expiry=expiry,
    )

    if not credentials.valid:
        if not credentials.refresh_token:
            raise ValueError(
                "No refresh token available. "
                "Reconnect the Google account."
            )

        credentials.refresh(Request())

        stored.encrypted_access_token = encrypt_token(
            credentials.token
        )

        if credentials.refresh_token:
            stored.encrypted_refresh_token = encrypt_token(
                credentials.refresh_token
            )

        # Store expiry as timezone-aware UTC in PostgreSQL.
        if credentials.expiry is not None:
            stored.token_expiry = credentials.expiry.replace(
                tzinfo=timezone.utc
            )

        db.commit()
        db.refresh(stored)

    return credentials
