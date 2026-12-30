import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import sessionmaker

from backend.models import (
    Email,
    EmailAccount,
    EmailAnalysisJob,
    EmailThread,
)
from backend.models.email_intelligence import EmailIntelligence
from backend.services import email_analysis_worker as worker_module
from backend.services.email_analysis_worker import (
    EmailAnalysisWorker,
    claim_next_job,
    recover_expired_jobs,
)


def make_factory(db_session):
    return sessionmaker(
        bind=db_session.get_bind(),
        expire_on_commit=False,
    )


def create_email_and_job(db_session, priority=10, max_attempts=3):
    token = uuid.uuid4().hex

    account = EmailAccount(
        email_address=f"worker-{token}@example.com",
        provider="gmail",
    )
    db_session.add(account)
    db_session.flush()

    thread = EmailThread(
        email_account_id=account.id,
        gmail_thread_id=f"worker-thread-{token}",
    )
    db_session.add(thread)
    db_session.flush()

    email = Email(
        email_account_id=account.id,
        thread_id=thread.id,
        gmail_message_id=f"worker-message-{token}",
        sender="sender@example.com",
        subject="Test email",
        body_text="Please review this test message.",
        received_at=datetime.now(timezone.utc),
    )
    db_session.add(email)
    db_session.flush()

    job = EmailAnalysisJob(
        email_id=email.id,
        priority=priority,
        max_attempts=max_attempts,
    )
    db_session.add(job)
    db_session.commit()

    return email, job


def reload_job(db_session, job_id):
    db_session.expire_all()
    return db_session.get(EmailAnalysisJob, job_id)


def normalize_datetime(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def test_claim_next_job_increments_attempt_and_sets_lease(db_session):
    _, job = create_email_and_job(db_session)

    claimed = claim_next_job(db_session)

    assert claimed is not None
    claimed_id, claim_token = claimed

    refreshed = reload_job(db_session, job.id)

    assert claimed_id == job.id
    assert refreshed.status == "processing"
    assert refreshed.attempts == 1
    assert refreshed.locked_at is not None
    assert refreshed.locked_until is not None
    assert normalize_datetime(refreshed.locked_at) == normalize_datetime(claim_token)
    assert normalize_datetime(refreshed.locked_until) > normalize_datetime(claim_token)


def test_claim_prefers_higher_priority(db_session):
    _, low = create_email_and_job(db_session, priority=1)
    _, high = create_email_and_job(db_session, priority=100)

    claimed = claim_next_job(db_session)

    assert claimed is not None
    assert claimed[0] == high.id


def test_worker_completes_job_and_skips_duplicate_analysis(
    db_session,
    monkeypatch,
):
    email, job = create_email_and_job(db_session)

    email.intelligence = EmailIntelligence(
        category="other",
        sender_type="unknown",
        department="other",
        summary="Already analyzed.",
        key_points=[],
        urgency="low",
        business_impact="low",
        priority_reason="Existing analysis.",
        priority_score=1,
        deadlines=[],
        entities=[],
        confidence=0.9,
    )
    db_session.commit()

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        lambda **kwargs: None,
    )

    worker = EmailAnalysisWorker(make_factory(db_session))

    assert worker.run_once() is True

    refreshed = reload_job(db_session, job.id)
    assert refreshed.status == "completed"
    assert refreshed.attempts == 1
    assert refreshed.locked_until is None


def test_worker_retries_failed_analysis(db_session, monkeypatch):
    _, job = create_email_and_job(db_session)

    def fail_analysis(**kwargs):
        raise RuntimeError("Simulated provider failure.")

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        fail_analysis,
    )

    worker = EmailAnalysisWorker(make_factory(db_session))

    assert worker.run_once() is True

    refreshed = reload_job(db_session, job.id)

    assert refreshed.status == "pending"
    assert refreshed.attempts == 1
    assert refreshed.next_retry_at is not None
    assert "RuntimeError" in refreshed.last_error
    assert "Simulated provider failure" not in refreshed.last_error
    assert refreshed.locked_until is None


def test_worker_marks_job_failed_after_last_attempt(
    db_session,
    monkeypatch,
):
    _, job = create_email_and_job(
        db_session,
        max_attempts=1,
    )

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        lambda **kwargs: (_ for _ in ()).throw(
            RuntimeError("Simulated failure.")
        ),
    )

    worker = EmailAnalysisWorker(make_factory(db_session))

    assert worker.run_once() is True

    refreshed = reload_job(db_session, job.id)

    assert refreshed.status == "failed"
    assert refreshed.attempts == 1
    assert refreshed.next_retry_at is None
    assert refreshed.locked_until is None


def test_recover_expired_job_returns_it_to_pending(db_session):
    _, job = create_email_and_job(db_session)

    job.status = "processing"
    job.attempts = 1
    job.locked_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    job.locked_until = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    recovered = recover_expired_jobs(db_session)

    refreshed = reload_job(db_session, job.id)

    assert recovered == 1
    assert refreshed.status == "pending"
    assert refreshed.next_retry_at is not None
    assert refreshed.locked_at is None
    assert refreshed.locked_until is None


def test_recover_expired_exhausted_job_marks_failed(db_session):
    _, job = create_email_and_job(
        db_session,
        max_attempts=1,
    )

    job.status = "processing"
    job.attempts = 1
    job.locked_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    job.locked_until = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    recovered = recover_expired_jobs(db_session)

    refreshed = reload_job(db_session, job.id)

    assert recovered == 1
    assert refreshed.status == "failed"
    assert refreshed.locked_until is None


def test_claim_does_not_claim_job_before_retry_time(db_session):
    _, job = create_email_and_job(db_session)

    job.next_retry_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    db_session.commit()

    assert claim_next_job(db_session) is None

    refreshed = reload_job(db_session, job.id)
    assert refreshed.status == "pending"
    assert refreshed.attempts == 0


# PHASE3_RELIABILITY_TESTS

import threading
import time

from backend.services.email_analysis_worker import renew_job_lease


def test_lease_renewal_extends_expiry_without_changing_claim_token(db_session):
    _, job = create_email_and_job(db_session)
    factory = make_factory(db_session)

    claimed = claim_next_job(db_session)
    assert claimed is not None

    job_id, claim_token = claimed
    before = reload_job(db_session, job.id).locked_until

    time.sleep(0.02)

    assert renew_job_lease(factory, job_id, claim_token) is True

    refreshed = reload_job(db_session, job.id)

    assert refreshed.status == "processing"
    assert normalize_datetime(refreshed.locked_at) == normalize_datetime(claim_token)
    assert normalize_datetime(refreshed.locked_until) > normalize_datetime(before)


def test_lease_renewal_rejects_wrong_claim_token(db_session):
    _, job = create_email_and_job(db_session)
    factory = make_factory(db_session)

    claimed = claim_next_job(db_session)
    assert claimed is not None

    job_id, claim_token = claimed
    wrong_token = claim_token - timedelta(seconds=1)

    assert renew_job_lease(factory, job_id, wrong_token) is False

    refreshed = reload_job(db_session, job.id)
    assert refreshed.status == "processing"
    assert normalize_datetime(refreshed.locked_at) == normalize_datetime(claim_token)


def test_lease_renewal_rejects_expired_lease(db_session):
    _, job = create_email_and_job(db_session)
    factory = make_factory(db_session)

    claimed = claim_next_job(db_session)
    assert claimed is not None

    job_id, claim_token = claimed

    stored = reload_job(db_session, job.id)
    stored.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    assert renew_job_lease(factory, job_id, claim_token) is False


def test_worker_survives_temporary_database_cycle_failure(monkeypatch):
    worker = EmailAnalysisWorker(
        session_factory=lambda: None,
        poll_interval=0.01,
    )

    calls = {"count": 0}
    sleeps = []

    def simulated_cycle():
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("Temporary database outage.")
        raise KeyboardInterrupt()

    monkeypatch.setattr(worker, "run_once", simulated_cycle)
    monkeypatch.setattr(
        worker._stop_event,
        "wait",
        lambda duration: sleeps.append(duration) or False,
    )

    worker.run_forever()

    assert calls["count"] == 2
    assert len(sleeps) == 1
    assert sleeps[0] > 0




def test_worker_does_not_persist_after_lease_ownership_is_lost(
    db_session,
    monkeypatch,
):
    email, job = create_email_and_job(db_session)
    factory = make_factory(db_session)

    def lose_ownership(**kwargs):
        with factory() as other_session:
            current = other_session.get(EmailAnalysisJob, job.id)
            current.locked_at = (
                current.locked_at + timedelta(seconds=1)
            )
            other_session.commit()

        return object()

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        lose_ownership,
    )

    worker = EmailAnalysisWorker(factory)

    assert worker.run_once() is True

    refreshed = reload_job(db_session, job.id)

    assert refreshed.status == "processing"
    assert refreshed.locked_at is not None
    assert email.intelligence is None


def test_worker_does_not_claim_after_shutdown_requested(db_session):
    factory = make_factory(db_session)
    worker = EmailAnalysisWorker(factory)

    worker.request_stop()

    assert worker.run_once() is False


def test_rate_limit_refunds_attempt_and_persists_cooldown(
    db_session,
    monkeypatch,
):
    from types import SimpleNamespace
    from backend.core.config import settings
    from backend.models import ProviderCooldown

    _, job = create_email_and_job(
        db_session,
        max_attempts=1,
    )

    class FakeRateLimitError(Exception):
        def __init__(self, message="Rate limited"):
            super().__init__(message)
            self.response = SimpleNamespace(
                headers={"retry-after": "120"}
            )

    monkeypatch.setattr(
        worker_module,
        "RateLimitError",
        FakeRateLimitError,
    )

    def rate_limited_analysis(**kwargs):
        raise FakeRateLimitError()

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        rate_limited_analysis,
    )

    factory = make_factory(db_session)
    worker = EmailAnalysisWorker(factory)
    before = datetime.now(timezone.utc)

    assert worker.run_once() is True

    refreshed = reload_job(db_session, job.id)

    assert refreshed.status == "pending"
    assert refreshed.attempts == 0
    assert refreshed.locked_at is None
    assert refreshed.locked_until is None
    assert refreshed.next_retry_at is not None
    assert normalize_datetime(refreshed.next_retry_at) >= (
        before + timedelta(seconds=110)
    )

    with factory() as db:
        cooldown = db.get(
            ProviderCooldown,
            ("groq", settings.groq_model),
        )

        assert cooldown is not None
        assert normalize_datetime(cooldown.cooldown_until) >= (
            before + timedelta(seconds=110)
        )

    assert claim_next_job(db_session) is None


def test_expired_provider_cooldown_allows_claim(db_session):
    from backend.core.config import settings
    from backend.models import ProviderCooldown

    _, job = create_email_and_job(db_session)

    db_session.add(
        ProviderCooldown(
            provider="groq",
            model=settings.groq_model,
            cooldown_until=(
                datetime.now(timezone.utc) - timedelta(seconds=5)
            ),
        )
    )
    db_session.commit()

    claimed = claim_next_job(db_session)

    assert claimed is not None
    assert claimed[0] == job.id


def test_rate_limit_delay_parses_groq_reset_headers():
    from types import SimpleNamespace

    exception = Exception("Rate limited")
    exception.response = SimpleNamespace(
        headers={
            "x-ratelimit-reset-requests": "2m30s",
            "x-ratelimit-reset-tokens": "3m",
        }
    )

    assert worker_module._get_rate_limit_delay(exception) == 180.0


def test_retry_after_header_takes_precedence():
    from types import SimpleNamespace

    exception = Exception("Rate limited")
    exception.response = SimpleNamespace(
        headers={
            "retry-after": "45",
            "x-ratelimit-reset-requests": "2m",
        }
    )

    assert worker_module._get_rate_limit_delay(exception) == 45.0


def test_rate_limit_delay_has_safe_fallback():
    exception = Exception("Rate limited")

    assert worker_module._get_rate_limit_delay(exception) == 60.0



def test_claim_limit_is_newest_30_per_account_and_isolated(db_session):
    token = uuid.uuid4().hex
    base_time = datetime.now(timezone.utc) - timedelta(days=1)

    account_a = EmailAccount(
        email_address=f"capacity-a-{token}@example.com",
        provider="gmail",
    )
    account_b = EmailAccount(
        email_address=f"capacity-b-{token}@example.com",
        provider="gmail",
    )
    db_session.add_all([account_a, account_b])
    db_session.flush()

    thread_a = EmailThread(
        email_account_id=account_a.id,
        gmail_thread_id=f"capacity-thread-a-{token}",
    )
    thread_b = EmailThread(
        email_account_id=account_b.id,
        gmail_thread_id=f"capacity-thread-b-{token}",
    )
    db_session.add_all([thread_a, thread_b])
    db_session.flush()

    account_a_jobs = []
    for index in range(31):
        email = Email(
            email_account_id=account_a.id,
            thread_id=thread_a.id,
            gmail_message_id=f"capacity-a-{token}-{index}",
            sender="sender@example.com",
            subject=f"Capacity test email {index}",
            body_text="Capacity test.",
            received_at=base_time + timedelta(minutes=index),
        )
        db_session.add(email)
        db_session.flush()

        job = EmailAnalysisJob(email_id=email.id, priority=10)
        db_session.add(job)
        account_a_jobs.append((email.id, job))

    email_b = Email(
        email_account_id=account_b.id,
        thread_id=thread_b.id,
        gmail_message_id=f"capacity-b-{token}",
        sender="sender@example.com",
        subject="Other account email",
        body_text="Other account capacity test.",
        received_at=base_time,
    )
    db_session.add(email_b)
    db_session.flush()

    job_b = EmailAnalysisJob(email_id=email_b.id, priority=10)
    db_session.add(job_b)
    db_session.commit()

    expected_account_a_job_ids = {
        job.id for _, job in account_a_jobs[1:]
    }

    claimed_ids = set()
    for _ in range(31):
        claimed = claim_next_job(db_session)
        assert claimed is not None
        claimed_ids.add(claimed[0])

    assert claimed_ids == expected_account_a_job_ids | {job_b.id}

    oldest_job = account_a_jobs[0][1]
    db_session.refresh(oldest_job)
    assert oldest_job.status == "pending"

    for _, job in account_a_jobs[1:]:
        db_session.refresh(job)
        assert job.status == "processing"

    db_session.refresh(job_b)
    assert job_b.status == "processing"

    assert claim_next_job(db_session) is None
