
from uuid import UUID

from sqlalchemy.orm import Session

from backend.models.email import Email
from backend.models.email_action import EmailAction
from backend.models.email_intelligence import EmailIntelligence
from backend.services.email_intelligence_service import EmailIntelligenceResult


class EmailNotFoundError(Exception):
    """Raised when the target email does not exist."""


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

    if is_first_analysis:
        for item in analysis.action_items:
            session.add(
                EmailAction(
                    email_id=email.id,
                    description=item.description,
                    original_description=item.description,
                    owner_role=item.owner_role,
                    deadline=item.deadline,
                    approval_status="pending",
                )
            )

    session.flush()

    return intelligence
