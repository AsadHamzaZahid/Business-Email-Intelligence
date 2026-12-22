import pytest

from backend.schemas.email_intelligence import EmailIntelligenceOutput
from backend.services.email_evaluation import evaluate_email_intelligence


@pytest.fixture
def result():
    return EmailIntelligenceOutput.model_validate({
        "category": "client",
        "sender_type": "client",
        "department": "sales",
        "summary": "A client requests a project proposal.",
        "key_points": ["Prepare a proposal."],
        "urgency": "high",
        "business_impact": "high",
        "priority_reason": "Potential business opportunity.",
        "action_items": [
            {
                "description": "Prepare the project proposal.",
                "owner_role": "Sales",
                "deadline": "Friday",
            }
        ],
        "deadlines": [
            {
                "original_text": "December 25",
                "normalized_date": "2026-12-25",
            }
        ],
        "entities": [
            {
                "entity_type": "organization",
                "value": "Example Client",
            }
        ],
        "confidence": 0.92,
    })


@pytest.fixture
def expected():
    return {
        "category": "client",
        "sender_type": "client",
        "department": "sales",
        "urgency": "high",
        "business_impact": "high",
        "expected_action_count": 2,
        "expected_deadlines": ["2026-12-25"],
        "date_entities_allowed": False,
    }


def test_all_evaluation_checks_pass(result, expected):
    checks = evaluate_email_intelligence(result, expected)

    assert len(checks) == 8
    assert all(checks.values())


@pytest.mark.parametrize(
    ("field", "wrong_value"),
    [
        ("category", "promotion"),
        ("sender_type", "vendor"),
        ("department", "finance"),
        ("urgency", "low"),
        ("business_impact", "low"),
    ],
)
def test_classification_mismatches_fail(result, expected, field, wrong_value):
    expected[field] = wrong_value

    checks = evaluate_email_intelligence(result, expected)

    assert checks[field] is False


@pytest.mark.parametrize("action_count", [1, 3])
def test_action_count_within_tolerance_passes(
    result, expected, action_count
):
    result.action_items = [
        {
            "description": f"Action {index}",
            "owner_role": None,
            "deadline": None,
        }
        for index in range(action_count)
    ]

    checks = evaluate_email_intelligence(result, expected)

    assert checks["action_count"] is True


@pytest.mark.parametrize("action_count", [0, 4])
def test_action_count_outside_tolerance_fails(
    result, expected, action_count
):
    result.action_items = [
        {
            "description": f"Action {index}",
            "owner_role": None,
            "deadline": None,
        }
        for index in range(action_count)
    ]

    checks = evaluate_email_intelligence(result, expected)

    assert checks["action_count"] is False


def test_deadline_mismatch_fails(result, expected):
    expected["expected_deadlines"] = ["2026-12-26"]

    checks = evaluate_email_intelligence(result, expected)

    assert checks["deadlines"] is False


def test_forbidden_date_entity_fails(result, expected):
    entity_type = type(result.entities[0])
    result.entities.append(
        entity_type(
            entity_type="date",
            value="December 25",
        )
    )

    checks = evaluate_email_intelligence(result, expected)

    assert checks["date_entities"] is False


def test_allowed_date_entity_passes(result, expected):
    entity_type = type(result.entities[0])
    result.entities.append(
        entity_type(
            entity_type="date",
            value="December 25",
        )
    )
    expected["date_entities_allowed"] = True

    checks = evaluate_email_intelligence(result, expected)

    assert checks["date_entities"] is True
