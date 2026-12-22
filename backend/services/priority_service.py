from backend.schemas.email_intelligence import Urgency, BusinessImpact


URGENCY_SCORES = {
    Urgency.LOW: 10,
    Urgency.MEDIUM: 35,
    Urgency.HIGH: 65,
    Urgency.CRITICAL: 85,
}

IMPACT_SCORES = {
    BusinessImpact.LOW: 0,
    BusinessImpact.MEDIUM: 5,
    BusinessImpact.HIGH: 15,
}


def calculate_priority_score(
    urgency: Urgency,
    business_impact: BusinessImpact,
) -> int | None:
    """Calculate a deterministic priority score between 0 and 100."""

    if urgency == Urgency.UNKNOWN or business_impact == BusinessImpact.UNKNOWN:
        return None

    urgency_score = URGENCY_SCORES[urgency]
    impact_score = IMPACT_SCORES[business_impact]

    return min(100, urgency_score + impact_score)
