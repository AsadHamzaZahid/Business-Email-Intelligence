from uuid import UUID

from googleapiclient.discovery import build
from googleapiclient.discovery import Resource
from sqlalchemy.orm import Session

from backend.services.google_credentials import (
    get_valid_google_credentials,
)


def build_gmail_client(
    db: Session,
    account_id: UUID,
) -> Resource:
    credentials = get_valid_google_credentials(
        db=db,
        account_id=account_id,
    )

    gmail = build(
        "gmail",
        "v1",
        credentials=credentials,
        cache_discovery=False,
    )

    return gmail
