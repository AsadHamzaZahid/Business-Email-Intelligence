from backend.schemas.email_intelligence import EmailIntelligenceOutput


def evaluate_email_intelligence(
    result: EmailIntelligenceOutput,
    expected: dict,
) -> dict[str, bool]:
    """Compare validated model output against expected evaluation results."""

    actual_deadlines = sorted({
        deadline.normalized_date
        for deadline in result.deadlines
        if deadline.normalized_date is not None
    })

    date_entities_absent = not any(
        entity.entity_type.lower() in {"date", "deadline"}
        for entity in result.entities
    )

    return {
        "category": result.category.value == expected["category"],
        "sender_type": result.sender_type.value == expected["sender_type"],
        "department": result.department.value == expected["department"],
        "urgency": result.urgency.value == expected["urgency"],
        "business_impact": (
            result.business_impact.value == expected["business_impact"]
        ),
        "action_count": (
            max(0, expected["expected_action_count"] - 1)
            <= len(result.action_items)
            <= expected["expected_action_count"] + 1
        ),
        "deadlines": (
            actual_deadlines == sorted(expected["expected_deadlines"])
        ),
        "date_entities": (
            expected["date_entities_allowed"] or date_entities_absent
        ),
    }
