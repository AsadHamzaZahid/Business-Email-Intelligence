from pydantic import ValidationError

from backend.schemas.email_intelligence import EmailIntelligenceOutput


valid_response = {
    "category": "client",
    "sender_type": "client",
    "department": "sales",
    "summary": "A client is requesting a proposal for a new project.",
    "key_points": [
        "Client needs a project proposal.",
        "Client requested a response."
    ],
    "urgency": "high",
    "business_impact": "high",
    "priority_reason": "Potential new client opportunity with a requested response.",
    "action_items": [
        {
            "description": "Prepare and send the project proposal.",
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

print("--- VALID RESPONSE ---")
result = EmailIntelligenceOutput.model_validate(valid_response)
print("Validation: PASSED")
print("Category:", result.category.value)
print("Urgency:", result.urgency.value)
print("Confidence:", result.confidence)

print("\n--- INVALID CONFIDENCE ---")
invalid_response = valid_response.copy()
invalid_response["confidence"] = 1.5

try:
    EmailIntelligenceOutput.model_validate(invalid_response)
except ValidationError as error:
    print("Validation: REJECTED")
    print(error)

print("\n--- INVALID FIELD ---")
invalid_response = valid_response.copy()
invalid_response["unexpected_field"] = "untrusted extra data"

try:
    EmailIntelligenceOutput.model_validate(invalid_response)
except ValidationError as error:
    print("Validation: REJECTED")
    print(error)
