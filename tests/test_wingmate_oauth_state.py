import pytest

from backend.services import google_oauth


def test_oauth_state_round_trip(monkeypatch):
    monkeypatch.setattr(
        google_oauth,
        "encrypt_token",
        lambda value: value,
    )
    monkeypatch.setattr(
        google_oauth,
        "decrypt_token",
        lambda value: value,
    )

    verifier = "v" * 43

    state = google_oauth.create_oauth_state(verifier)

    assert google_oauth.read_oauth_state(state) == verifier


def test_oauth_state_rejects_expired_state(monkeypatch):
    current_time = [1000]

    monkeypatch.setattr(
        google_oauth,
        "encrypt_token",
        lambda value: value,
    )
    monkeypatch.setattr(
        google_oauth,
        "decrypt_token",
        lambda value: value,
    )
    monkeypatch.setattr(
        google_oauth.time,
        "time",
        lambda: current_time[0],
    )

    state = google_oauth.create_oauth_state("v" * 43)

    current_time[0] += google_oauth.OAUTH_STATE_TTL_SECONDS + 1

    with pytest.raises(ValueError, match="Invalid or expired"):
        google_oauth.read_oauth_state(state)


def test_oauth_state_rejects_invalid_encrypted_data(monkeypatch):
    monkeypatch.setattr(
        google_oauth,
        "decrypt_token",
        lambda value: (_ for _ in ()).throw(ValueError("invalid")),
    )

    with pytest.raises(ValueError, match="Invalid or expired"):
        google_oauth.read_oauth_state("invalid-state")


def test_oauth_state_rejects_short_verifier(monkeypatch):
    monkeypatch.setattr(
        google_oauth,
        "encrypt_token",
        lambda value: value,
    )
    monkeypatch.setattr(
        google_oauth,
        "decrypt_token",
        lambda value: value,
    )

    state = google_oauth.create_oauth_state("short")

    with pytest.raises(ValueError, match="Invalid or expired"):
        google_oauth.read_oauth_state(state)


def test_oauth_state_uses_real_fernet_encryption():
    verifier = "v" * 43

    state = google_oauth.create_oauth_state(verifier)

    assert state != verifier
    assert google_oauth.read_oauth_state(state) == verifier


def test_oauth_state_rejects_real_invalid_fernet_token():
    with pytest.raises(ValueError, match="Invalid or expired"):
        google_oauth.read_oauth_state("not-a-valid-fernet-token")


def test_generated_code_verifier_is_valid_for_pkce():
    verifier = google_oauth.generate_code_verifier()

    assert 43 <= len(verifier) <= 128
    assert all(
        char.isalnum() or char in "-._~"
        for char in verifier
    )