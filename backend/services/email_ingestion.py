
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy import update

from backend.models import Email, EmailAccount, EmailThread
from backend.models.email_analysis_job import EmailAnalysisJob
from backend.models.email_intelligence import EmailIntelligence


def ingest_email(
    db: Session,
    account_id: UUID,
    parsed_email: dict,
    analysis_priority: int = 100,
) -> Email:
    """Persist an email and enqueue its first analysis in one transaction."""

    if analysis_priority < 0:
        raise ValueError("Analysis priority cannot be negative.")

    try:
        account = db.get(EmailAccount, account_id)

        if account is None:
            raise ValueError("Email account not found.")

        gmail_thread_id = parsed_email.get("thread_id")
        gmail_message_id = parsed_email.get("message_id")

        if not gmail_thread_id or not gmail_message_id:
            raise ValueError("Gmail message or thread ID is missing.")

        existing_email = db.scalar(
            select(Email).where(
                Email.email_account_id == account_id,
                Email.gmail_message_id == gmail_message_id,
            )
        )

        if existing_email is not None:
            existing_email.gmail_labels = parsed_email.get(
                "labels", []
            )

            # Repair an email that predates the job system, but do not
            # enqueue it again if it already has intelligence or a job.
            existing_job = db.scalar(
                select(EmailAnalysisJob).where(
                    EmailAnalysisJob.email_id == existing_email.id
                )
            )

            existing_intelligence = db.scalar(
                select(EmailIntelligence).where(
                    EmailIntelligence.email_id == existing_email.id
                )
            )

            if (
                existing_job is None
                and existing_intelligence is None
            ):
                db.add(
                    EmailAnalysisJob(
                        email_id=existing_email.id,
                        priority=analysis_priority,
                    )
                )

            db.commit()
            db.refresh(existing_email)
            return existing_email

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

        internal_date = parsed_email.get("internal_date")

        if internal_date is None:
            raise ValueError("Email internal date is missing.")

        received_at = datetime.fromtimestamp(
            int(internal_date) / 1000,
            tz=timezone.utc,
        )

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
        db.flush()

        if (
            thread.last_message_at is None
            or received_at > thread.last_message_at
        ):
            thread.last_message_at = received_at

        # Same transaction as the email insert. There can be no committed
        # newly ingested email without its initial analysis job.
        db.add(
            EmailAnalysisJob(
                email_id=email.id,
                priority=analysis_priority,
            )
        )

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
