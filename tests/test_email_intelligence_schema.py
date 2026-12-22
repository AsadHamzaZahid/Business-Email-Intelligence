import pytest
from pydantic import ValidationError

from backend.schemas.email_intelligence import EmailIntelligenceOutput


@pytest.fixture
def valid_response():
    return {
        "category": "client",
        "sender_type": "client",
        "department": "sales",
        "summary": "A client is requesting a project proposal.",
        "key_points": [
            "Client needs a proposal.",
            "Client requested a response."
        ],
        "urgency": "high",
        "business_impact": "high",
        "priority_reason": "Potential new client opportunity.",
        "action_items": [
            {
                "description": "Prepare the project proposal.",
                "owner_role": "Sales team",
                "deadline": "Next Friday"
            }
        ],
        "deadlines": [
            {
                "original_text": "Next Friday",
                "normalized_date": None
            }
        ],
        "entities": [
            {
                "entity_type": "organization",
                "value": "Example Client"
            }
        ],
        "confidence": 0.92
    }


def test_valid_intelligence_response_is_accepted(valid_response):
    result = EmailIntelligenceOutput.model_validate(valid_response)

    assert result.category.value == "client"
    assert result.urgency.value == "high"
    assert result.confidence == 0.92


@pytest.mark.parametrize("confidence", [0.0, 1.0])
def test_confidence_boundaries_are_accepted(valid_response, confidence):
    valid_response["confidence"] = confidence

    result = EmailIntelligenceOutput.model_validate(valid_response)

    assert result.confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_confidence_outside_range_is_rejected(valid_response, confidence):
    valid_response["confidence"] = confidence

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


def test_invalid_category_is_rejected(valid_response):
    valid_response["category"] = "unknown_category"

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


def test_missing_required_field_is_rejected(valid_response):
    del valid_response["summary"]

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


def test_unexpected_top_level_field_is_rejected(valid_response):
    valid_response["unexpected_field"] = "untrusted data"

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


def test_unexpected_nested_field_is_rejected(valid_response):
    valid_response["action_items"][0]["unexpected_field"] = "untrusted data"

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


@pytest.mark.parametrize(
    "normalized_date",
    ["21-12-2026", "2026-13-01", "2026-02-30"]
)
def test_invalid_normalized_date_is_rejected(valid_response, normalized_date):
    valid_response["deadlines"][0]["normalized_date"] = normalized_date

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


def test_empty_summary_is_rejected(valid_response):
    valid_response["summary"] = ""

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)


def test_empty_action_description_is_rejected(valid_response):
    valid_response["action_items"][0]["description"] = ""

    with pytest.raises(ValidationError):
        EmailIntelligenceOutput.model_validate(valid_response)
