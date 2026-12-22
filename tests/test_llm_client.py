from unittest.mock import Mock

from backend.services import llm_client


def test_groq_client_uses_explicit_timeout_and_retries(monkeypatch):
    llm_client.get_groq_client.cache_clear()

    fake_client = object()
    groq_constructor = Mock(return_value=fake_client)

    monkeypatch.setattr(
        llm_client,
        "Groq",
        groq_constructor,
    )
    monkeypatch.setattr(
        llm_client.settings,
        "groq_api_key",
        "test-api-key",
    )

    try:
        client = llm_client.get_groq_client()

        assert client is fake_client

        groq_constructor.assert_called_once_with(
            api_key="test-api-key",
            timeout=60.0,
            max_retries=2,
        )
    finally:
        llm_client.get_groq_client.cache_clear()
