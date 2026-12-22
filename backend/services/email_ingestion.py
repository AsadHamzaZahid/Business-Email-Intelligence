
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy import update

from backend.models import Email, EmailAccount, EmailThread


def ingest_email(
    db: Session,
    account_id: UUID,
    parsed_email: dict,
) -> Email:

    try:
        # 1. Verify the connected email account exists.
        account = db.get(EmailAccount, account_id)

        if account is None:
            raise ValueError("Email account not found.")

        gmail_thread_id = parsed_email.get("thread_id")
        gmail_message_id = parsed_email.get("message_id")

        if not gmail_thread_id or not gmail_message_id:
            raise ValueError("Gmail message or thread ID is missing.")

        # 2. Check whether this message already exists.
        existing_email = db.scalar(
            select(Email).where(
                Email.email_account_id == account_id,
                Email.gmail_message_id == gmail_message_id,
            )
        )

        # 3. Update labels if the email already exists.
        if existing_email is not None:
            existing_email.gmail_labels = parsed_email.get(
                "labels", []
            )
            db.commit()
            db.refresh(existing_email)
            return existing_email

        # 4. Find or create the corresponding thread.
        thread = db.scalar(
            select(EmailThread).where(
                EmailThread.email_account_id == account_id,
                EmailThread.gmail_thread_id == gmail_thread_id,
            )
        )

        if thread is None:
            thread = EmailThread(
                email_account_id=account_id,
                gmail_thread_id=gmail_thread_id,
                subject=parsed_email.get("subject"),
            )
            db.add(thread)
            db.flush()

        # 5. Convert Gmail milliseconds into a UTC datetime.
        internal_date = parsed_email.get("internal_date")

        if internal_date is None:
            raise ValueError("Email internal date is missing.")

        received_at = datetime.fromtimestamp(
            int(internal_date) / 1000,
            tz=timezone.utc,
        )

        # 6. Create the email record.
        email = Email(
            email_account_id=account_id,
            thread_id=thread.id,
            gmail_message_id=gmail_message_id,
            sender=parsed_email.get("sender"),
            subject=parsed_email.get("subject"),
            body_text=parsed_email.get("body_text"),
            body_html=parsed_email.get("body_html"),
            received_at=received_at,
            gmail_labels=parsed_email.get("labels", []),
            is_deleted=False,
        )

        db.add(email)

        # 7. Update the thread's latest message timestamp.
        if (
            thread.last_message_at is None
            or received_at > thread.last_message_at
        ):
            thread.last_message_at = received_at

        # 8. Commit the transaction.
        db.commit()
        db.refresh(email)

        return email

    except Exception:
        db.rollback()
        raise


def mark_email_deleted(
    db: Session,
    account_id: UUID,
    gmail_message_id: str,
) -> bool:
    """Mark an email as deleted in Gmail without removing its record."""

    try:
        email = db.scalar(
            select(Email).where(
                Email.email_account_id == account_id,
                Email.gmail_message_id == gmail_message_id,
            )
        )

        if email is None:
            return False

        if not email.is_deleted:
            email.is_deleted = True
            email.deleted_at = datetime.now(timezone.utc)

            db.commit()

        return True

    except Exception:
        db.rollback()
        raise
