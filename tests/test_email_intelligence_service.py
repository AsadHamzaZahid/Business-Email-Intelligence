import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from backend.services import email_intelligence_service as service


VALID_OUTPUT = {
    "category": "client",
    "sender_type": "client",
    "department": "sales",
    "summary": "Client requests a project proposal.",
    "key_points": ["Prepare a proposal"],
    "urgency": "high",
    "business_impact": "medium",
    "priority_reason": "Urgent commercial request.",
    "action_items": [
        {
            "description": "Prepare the project proposal.",
            "owner_role": "sales",
            "deadline": "2026-12-25",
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
            "entity_type": "company",
            "value": "Example Client",
        }
    ],
    "confidence": 0.9,
}


def make_client(content, refusal=None):
    message = SimpleNamespace(
        content=content,
        refusal=refusal,
    )

    response = SimpleNamespace(
        choices=[SimpleNamespace(message=message)]
    )

    client = MagicMock()
    client.chat.completions.create.return_value = response

    return client


def test_analyze_email_success_and_priority(monkeypatch):
    client = make_client(json.dumps(VALID_OUTPUT))

    monkeypatch.setattr(
        service,
        "get_groq_client",
        lambda: client,
    )

    result = service.analyze_email(
        "Please prepare our project proposal.",
        reference_date=date(2026, 12, 20),
    )

    assert result.analysis.category.value == "client"
    assert result.analysis.urgency.value == "high"
    assert result.priority_score == 70

    call_kwargs = client.chat.completions.create.call_args.kwargs

    assert "2026-12-20" in call_kwargs["messages"][0]["content"]
    assert call_kwargs["messages"][1]["content"] == (
        "Please prepare our project proposal."
    )
    assert call_kwargs["response_format"]["json_schema"]["strict"] is True


def test_analyze_email_rejects_empty_input(monkeypatch):
    client_factory = MagicMock()

    monkeypatch.setattr(
        service,
        "get_groq_client",
        client_factory,
    )

    with pytest.raises(ValueError, match="cannot be empty"):
        service.analyze_email("   ")

    client_factory.assert_not_called()


def test_analyze_email_handles_model_refusal(monkeypatch):
    client = make_client(
        content=None,
        refusal="Request refused.",
    )

    monkeypatch.setattr(
        service,
        "get_groq_client",
        lambda: client,
    )

    with pytest.raises(RuntimeError, match="Request refused"):
        service.analyze_email("Analyze this email.")


def test_analyze_email_rejects_empty_model_response(monkeypatch):
    client = make_client(content="")

    monkeypatch.setattr(
        service,
        "get_groq_client",
        lambda: client,
    )

    with pytest.raises(RuntimeError, match="Empty model response"):
        service.analyze_email("Analyze this email.")


def test_analyze_email_rejects_invalid_structured_output(monkeypatch):
    invalid_output = VALID_OUTPUT.copy()
    invalid_output["category"] = "invalid_category"

    client = make_client(json.dumps(invalid_output))

    monkeypatch.setattr(
        service,
        "get_groq_client",
        lambda: client,
    )

    with pytest.raises(ValidationError):
        service.analyze_email("Analyze this email.")


def test_system_prompt_requires_all_schema_fields():
    from backend.prompts import SYSTEM_PROMPT

    required_fields = [
        "category",
        "sender_type",
        "department",
        "summary",
        "key_points",
        "urgency",
        "business_impact",
        "priority_reason",
        "action_items",
        "deadlines",
        "entities",
        "confidence",
    ]

    assert "MANDATORY OUTPUT CONTRACT" in SYSTEM_PROMPT
    assert "all 12 top-level fields" in SYSTEM_PROMPT

    for field in required_fields:
        assert f"{field}:" in SYSTEM_PROMPT, (
            f"Required output field missing from prompt: {field}"
        )
