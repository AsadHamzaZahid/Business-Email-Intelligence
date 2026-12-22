
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from backend.models.email import Email
from backend.services.email_intelligence_service import analyze_email
from backend.services.email_intelligence_persistence import (
    persist_email_intelligence,
)


class EmailProcessingError(Exception):
    """Base exception for email processing."""


class EmailNotFoundError(EmailProcessingError):
    """Raised when the requested email does not exist."""


def process_email(
    session: Session,
    email_id: UUID,
    reference_date: date | None = None,
):
    """
    Analyze an email and persist its intelligence.

    Reads through a separate short-lived session so the caller's
    transaction is not rolled back before AI inference.

    The caller controls the final commit or rollback.
    """

    with Session(bind=session.get_bind()) as read_session:
        email = read_session.get(Email, email_id)

        if email is None:
            raise EmailNotFoundError(
                f"Email {email_id} was not found."
            )

        subject = (email.subject or "").strip()
        body = (email.body_text or "").strip()

        if not subject and not body:
            raise ValueError(
                "Email contains no subject or body to analyze."
            )

        email_text = (
            f"From: {email.sender or 'Unknown'}\n"
            f"Subject: {subject or 'No subject'}\n\n"
            f"{body}"
        ).strip()

    result = analyze_email(
        email_text=email_text,
        reference_date=reference_date,
    )

    return persist_email_intelligence(
        session=session,
        email_id=email_id,
        result=result,
    )
