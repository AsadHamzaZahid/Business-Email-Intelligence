
from uuid import UUID
import re
import unicodedata

from sqlalchemy.orm import Session

from backend.models.email import Email
from backend.models.email_action import EmailAction
from backend.models.email_intelligence import EmailIntelligence
from backend.services.email_intelligence_service import EmailIntelligenceResult


class EmailNotFoundError(Exception):
    """Raised when the target email does not exist."""


def _normalize_action_description(description: str) -> str:
    """Normalize action text for conservative duplicate detection."""
    normalized = unicodedata.normalize("NFKC", description).casefold()
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    return " ".join(normalized.split())


def _existing_action_descriptions(actions) -> set[str]:
    """Include both original and edited descriptions."""
    descriptions = set()

    for action in actions:
        for value in (
            action.original_description,
            action.description,
        ):
            if value:
                normalized = _normalize_action_description(value)
                if normalized:
                    descriptions.add(normalized)

    return descriptions



def persist_email_intelligence(
    session: Session,
    email_id: UUID,
    result: EmailIntelligenceResult,
) -> EmailIntelligence:
    """
    Persist intelligence and create action items on first analysis.

    Re-analysis updates intelligence but preserves existing action items
    and their human approval decisions.

    The caller is responsible for committing or rolling back.
    """

    email = session.get(Email, email_id)

    if email is None:
        raise EmailNotFoundError(
            f"Email {email_id} was not found."
        )

    analysis = result.analysis
    intelligence = email.intelligence
    is_first_analysis = intelligence is None

    if is_first_analysis:
        intelligence = EmailIntelligence()
        email.intelligence = intelligence

    intelligence.category = analysis.category.value
    intelligence.sender_type = analysis.sender_type.value
    intelligence.department = analysis.department.value

    intelligence.summary = analysis.summary
    intelligence.key_points = analysis.key_points

    intelligence.urgency = analysis.urgency.value
    intelligence.business_impact = analysis.business_impact.value

    intelligence.priority_reason = analysis.priority_reason
    intelligence.priority_score = result.priority_score

    intelligence.deadlines = [
        item.model_dump(mode="json")
        for item in analysis.deadlines
    ]

    intelligence.entities = [
        item.model_dump(mode="json")
        for item in analysis.entities
    ]

    intelligence.confidence = analysis.confidence

    # Reconcile newly generated suggestions on every analysis.
    # Existing actions, edits, and human review decisions are preserved.
    existing_actions = list(email.action_items or [])
    known_descriptions = _existing_action_descriptions(existing_actions)

    for item in analysis.action_items:
        normalized = _normalize_action_description(item.description)

        if not normalized or normalized in known_descriptions:
            continue

        email.action_items.append(
            EmailAction(
                description=item.description,
                original_description=item.description,
                owner_role=item.owner_role,
                deadline=item.deadline,
                approval_status="pending",
            )
        )

        # Prevent duplicates within the same model response as well.
        known_descriptions.add(normalized)

    session.flush()

    return intelligence
