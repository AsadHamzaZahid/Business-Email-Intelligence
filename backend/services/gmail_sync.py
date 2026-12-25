from datetime import datetime, timedelta, timezone
from uuid import UUID
from sqlalchemy import select

from googleapiclient.discovery import Resource
from sqlalchemy.orm import Session

from backend.models import EmailAccount, Email
from backend.services.email_ingestion import (
    ingest_email,
    mark_email_deleted,
)
from backend.services.email_parser import parse_gmail_message
from backend.services.gmail_client import build_gmail_client
from googleapiclient.errors import HttpError


def list_gmail_messages(
    gmail: Resource,
    max_messages: int | None = 100,
    query: str | None = None,
) -> list[dict]:
    """Retrieve Gmail message references across multiple pages."""

    if max_messages is not None and max_messages < 1:
        raise ValueError("max_messages must be greater than zero.")

    messages = []
    page_token = None

    while max_messages is None or len(messages) < max_messages:
        remaining = (
            100
            if max_messages is None
            else min(100, max_messages - len(messages))
        )

        request_kwargs = {
            "userId": "me",
            "maxResults": remaining,
        }

        if page_token:
            request_kwargs["pageToken"] = page_token

        if query:
            request_kwargs["q"] = query

        response = (
            gmail.users()
            .messages()
            .list(**request_kwargs)
            .execute()
        )

        messages.extend(response.get("messages", []))
        page_token = response.get("nextPageToken")

        if not page_token:
            break

    if max_messages is not None:
        return messages[:max_messages]

    return messages


def fetch_gmail_message(
    gmail: Resource,
    message_id: str,
) -> dict:
    """Fetch the complete contents of one Gmail message."""

    return (
        gmail.users()
        .messages()
        .get(
            userId="me",
            id=message_id,
            format="full",
        )
        .execute()
    )


def get_gmail_history_id(
    gmail: Resource,
) -> str:
    """Retrieve the current Gmail history cursor."""

    profile = (
        gmail.users()
        .getProfile(userId="me")
        .execute()
    )

    history_id = profile.get("historyId")

    if not history_id:
        raise ValueError("Gmail history ID is missing.")

    return str(history_id)


def list_gmail_history(
    gmail: Resource,
    start_history_id: str,
) -> dict:
    """Retrieve Gmail changes and the latest history cursor."""

    history_records = []
    page_token = None
    latest_history_id = None

    while True:
        request = gmail.users().history().list(
            userId="me",
            startHistoryId=start_history_id,
            maxResults=100,
            **(
                {"pageToken": page_token}
                if page_token
                else {}
            ),
        )

        response = request.execute()

        history_records.extend(
            response.get("history", [])
        )

        latest_history_id = response.get("historyId")

        page_token = response.get("nextPageToken")

        if not page_token:
            break

    if not latest_history_id:
        raise ValueError("Latest Gmail history ID is missing.")

    return {
        "history_records": history_records,
        "latest_history_id": str(latest_history_id),
    }


def perform_full_gmail_sync(
    db: Session,
    account_id: UUID,
    gmail: Resource,
) -> dict:
    """Import the recent 90-day window and recover changes during scanning."""

    # Capture the cursor before scanning so changes during the scan
    # can be processed afterward.
    starting_history_id = get_gmail_history_id(gmail)

    cutoff = datetime.now(timezone.utc) - timedelta(days=90)

    # Import the complete recent window, not the UI's 100-message page size.
    message_references = list_gmail_messages(
        gmail=gmail,
        max_messages=None,
        query="newer_than:90d",
    )

    remote_message_ids = set()
    processed = 0

    for reference in message_references:
        message_id = reference.get("id")

        if not message_id:
            continue

        raw_message = fetch_gmail_message(
            gmail=gmail,
            message_id=message_id,
        )

        parsed_email = parse_gmail_message(raw_message)
        internal_date = parsed_email.get("internal_date")

        # The Gmail search query is a broad server-side filter.
        # Enforce the actual 90-day boundary locally as well.
        if internal_date is not None:
            received_at = datetime.fromtimestamp(
                int(internal_date) / 1000,
                tz=timezone.utc,
            )

            if received_at < cutoff:
                continue

        remote_message_ids.add(message_id)

        ingest_email(
            db=db,
            account_id=account_id,
            parsed_email=parsed_email,
            analysis_priority=10,
        )

        processed += 1

    # Process changes that occurred while the initial scan was running.
    history_result = list_gmail_history(
        gmail=gmail,
        start_history_id=starting_history_id,
    )

    changes = extract_history_changes(
        history_result["history_records"]
    )

    change_result = process_gmail_history_changes(
        db=db,
        account_id=account_id,
        gmail=gmail,
        changes=changes,
    )

    return {
        "messages_found": len(remote_message_ids),
        "messages_processed": (
            processed + change_result["messages_processed"]
        ),
        "messages_deleted": change_result["messages_deleted"],
        "latest_history_id": history_result["latest_history_id"],
        "sync_type": "full",
    }


def sync_gmail_account(
    db: Session,
    account_id: UUID,
    max_messages: int = 100,
) -> dict:
    """Synchronize Gmail using full or incremental synchronization."""

    if max_messages < 1:
        raise ValueError("max_messages must be greater than zero.")

    account = db.get(EmailAccount, account_id)

    if account is None:
        raise ValueError("Email account not found.")

    gmail = build_gmail_client(
        db=db,
        account_id=account_id,
    )

    try:
        if account.history_id is None:
            # First synchronization.
            result = perform_full_gmail_sync(
                db=db,
                account_id=account_id,
                gmail=gmail,
            )

        else:
            # Normal incremental synchronization.
            try:
                history_result = list_gmail_history(
                    gmail=gmail,
                    start_history_id=account.history_id,
                )

            except HttpError as error:
                # Gmail returns 404 when the history cursor expires.
                if getattr(error.resp, "status", None) != 404:
                    raise

                # Recover using a fresh full synchronization.
                result = perform_full_gmail_sync(
                    db=db,
                    account_id=account_id,
                    gmail=gmail,
                )

            else:
                changes = extract_history_changes(
                    history_result["history_records"]
                )

                change_result = process_gmail_history_changes(
                    db=db,
                    account_id=account_id,
                    gmail=gmail,
                    changes=changes,
                )

                result = {
                    "messages_found": (
                        change_result["messages_processed"]
                        + change_result["messages_deleted"]
                    ),
                    "messages_processed": change_result["messages_processed"],
                    "messages_deleted": change_result["messages_deleted"],
                    "latest_history_id": history_result["latest_history_id"],
                    "sync_type": "incremental",
                }

        # Advance the cursor only after all processing succeeds.
        account.history_id = result["latest_history_id"]

        synced_at = datetime.now(timezone.utc)
        account.last_synced_at = synced_at

        db.commit()

        return {
            "account_id": str(account_id),
            "messages_found": result["messages_found"],
            "messages_processed": result["messages_processed"],
            "messages_deleted": result["messages_deleted"],
            "sync_type": result["sync_type"],
            "history_id": account.history_id,
            "last_synced_at": synced_at.isoformat(),
        }

    except Exception:
        db.rollback()
        raise


def extract_history_changes(
    history_records: list[dict],
) -> dict:
    """Separate Gmail history events by their type."""

    changes = {
        "added": set(),
        "deleted": set(),
        "labels_added": {},
        "labels_removed": {},
    }

    for record in history_records:

        for event in record.get("messagesAdded", []):
            message_id = event.get("message", {}).get("id")

            if message_id:
                changes["added"].add(message_id)

        for event in record.get("messagesDeleted", []):
            message_id = event.get("message", {}).get("id")

            if message_id:
                changes["deleted"].add(message_id)

        for event_type, category in (
            ("labelsAdded", "labels_added"),
            ("labelsRemoved", "labels_removed"),
        ):
            for event in record.get(event_type, []):
                message = event.get("message", {})
                message_id = message.get("id")

                if not message_id:
                    continue

                labels = set(event.get("labelIds", []))

                changes[category].setdefault(
                    message_id, set()
                ).update(labels)

    return changes


def process_gmail_history_changes(
    db: Session,
    account_id: UUID,
    gmail: Resource,
    changes: dict,
) -> dict:
    """Apply Gmail history changes without importing old, unstored messages."""

    deleted_count = 0
    processed_count = 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)

    # Process deletions without fetching deleted messages.
    for message_id in changes["deleted"]:
        deleted = mark_email_deleted(
            db=db,
            account_id=account_id,
            gmail_message_id=message_id,
        )

        if deleted:
            deleted_count += 1

    changed_message_ids = (
        changes["added"]
        | set(changes["labels_added"])
        | set(changes["labels_removed"])
    )

    # Deletion takes precedence over fetching.
    changed_message_ids -= changes["deleted"]

    for message_id in changed_message_ids:
        raw_message = fetch_gmail_message(
            gmail=gmail,
            message_id=message_id,
        )

        parsed_email = parse_gmail_message(raw_message)
        internal_date = parsed_email.get("internal_date")

        if internal_date is not None:
            received_at = datetime.fromtimestamp(
                int(internal_date) / 1000,
                tz=timezone.utc,
            )

            if received_at < cutoff:
                # A label change to an old, unimported message should not
                # silently pull it into the normal inbox.
                existing_email = db.scalar(
                    select(Email.id).where(
                        Email.email_account_id == account_id,
                        Email.gmail_message_id == message_id,
                    )
                )

                if existing_email is None:
                    continue

        ingest_email(
            db=db,
            account_id=account_id,
            parsed_email=parsed_email,
            analysis_priority=100,
        )

        processed_count += 1

    return {
        "messages_processed": processed_count,
        "messages_deleted": deleted_count,
    }


def reconcile_gmail_mailbox(
    db: Session,
    account_id: UUID,
    remote_message_ids: set[str],
    received_after: datetime | None = None,
) -> int:
    """Mark missing local messages deleted, optionally within a date window."""

    conditions = [
        Email.email_account_id == account_id,
        Email.is_deleted.is_(False),
    ]

    if received_after is not None:
        conditions.append(Email.received_at >= received_after)

    local_emails = db.scalars(
        select(Email).where(*conditions)
    ).all()

    deleted_count = 0
    deleted_at = datetime.now(timezone.utc)

    for email in local_emails:
        if email.gmail_message_id not in remote_message_ids:
            email.is_deleted = True
            email.deleted_at = deleted_at
            deleted_count += 1

    if deleted_count:
        db.commit()

    return deleted_count
