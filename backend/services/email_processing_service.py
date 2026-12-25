from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from backend.models.email import Email
from backend.services.email_intelligence_service import (
    EmailIntelligenceResult,
    analyze_email,
)
from backend.services.email_intelligence_persistence import (
    persist_email_intelligence,
)


class EmailProcessingError(Exception):
    """Base exception for email processing."""


class EmailNotFoundError(EmailProcessingError):
    """Raised when the requested email does not exist."""


def _build_email_text(email: Email) -> str:
    subject = (email.subject or "").strip()
    body = (email.body_text or "").strip()

    if not subject and not body:
        raise ValueError(
            "Email contains no subject or body to analyze."
        )

    return (
        f"From: {email.sender or 'Unknown'}\n"
        f"Subject: {subject or 'No subject'}\n\n"
        f"{body}"
    ).strip()


def analyze_email_for_email(
    session_factory: sessionmaker,
    email_id: UUID,
    reference_date: date | None = None,
) -> EmailIntelligenceResult | None:
    """
    Read the email in a short-lived session, then perform AI inference
    after that session has closed.

    Returns None if the email already has intelligence.
    Does not write to the database.
    """

    with session_factory() as read_session:
        email = read_session.get(Email, email_id)

        if email is None:
            raise EmailNotFoundError(
                f"Email {email_id} was not found."
            )

        if email.intelligence is not None:
            return None

        email_text = _build_email_text(email)

    # No database session or transaction is held during inference.
    return analyze_email(
        email_text=email_text,
        reference_date=reference_date,
    )


def process_email(
    session: Session,
    email_id: UUID,
    reference_date: date | None = None,
):
    """
    Backwards-compatible analyze-and-persist operation.

    The caller controls the final commit or rollback.
    """

    with Session(bind=session.get_bind()) as read_session:
        email = read_session.get(Email, email_id)

        if email is None:
            raise EmailNotFoundError(
                f"Email {email_id} was not found."
            )

        email_text = _build_email_text(email)

    result = analyze_email(
        email_text=email_text,
        reference_date=reference_date,
    )

    return persist_email_intelligence(
        session=session,
        email_id=email_id,
        result=result,
    )


__all__ = [
    "EmailProcessingError",
    "EmailNotFoundError",
    "analyze_email_for_email",
    "process_email",
]
