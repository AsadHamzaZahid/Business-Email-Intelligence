from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from backend.models.email_action import EmailAction


class EmailActionError(Exception):
    """Base exception for email action business logic."""


class EmailActionNotFoundError(EmailActionError):
    """Raised when an action does not exist."""


class InvalidActionTransitionError(EmailActionError):
    """Raised when an action transition is not permitted."""


def get_action(session: Session, action_id: UUID) -> EmailAction:
    action = session.get(EmailAction, action_id)

    if action is None:
        raise EmailActionNotFoundError(
            f"Email action {action_id} was not found."
        )

    return action


def approve_action(
    session: Session,
    action_id: UUID,
    review_note: str | None = None,
) -> EmailAction:
    action = get_action(session, action_id)

    if action.approval_status != "pending":
        raise InvalidActionTransitionError(
            "Only pending actions can be approved."
        )

    action.approval_status = "approved"
    action.reviewed_at = datetime.now(timezone.utc)
    action.review_note = review_note

    return action


def reject_action(
    session: Session,
    action_id: UUID,
    review_note: str | None = None,
) -> EmailAction:
    action = get_action(session, action_id)

    if action.approval_status != "pending":
        raise InvalidActionTransitionError(
            "Only pending actions can be rejected."
        )

    action.approval_status = "rejected"
    action.reviewed_at = datetime.now(timezone.utc)
    action.review_note = review_note

    return action


def edit_action(
    session: Session,
    action_id: UUID,
    new_description: str,
) -> EmailAction:
    action = get_action(session, action_id)

    new_description = new_description.strip()

    if not new_description:
        raise ValueError("Action description cannot be empty.")

    action.description = new_description
    action.approval_status = "pending"
    action.reviewed_at = None
    action.review_note = None

    return action
