import os
import threading
from concurrent.futures import ThreadPoolExecutor
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.orm import sessionmaker

import backend.models  # Register all models.

from backend.models import (
    Email,
    EmailAccount,
    EmailAnalysisJob,
    EmailThread,
)
from backend.models.email_action import EmailAction
from backend.models.email_intelligence import EmailIntelligence
from backend.services import email_analysis_worker as worker_module
from backend.services.email_analysis_worker import (
    EmailAnalysisWorker,
    claim_next_job,
    recover_expired_jobs,
    renew_job_lease,
)

DATABASE_URL = os.environ.get("WINGMATE_TEST_DATABASE_URL")
ALLOW_TESTS = os.environ.get("WINGMATE_ALLOW_POSTGRES_INTEGRATION")

if not DATABASE_URL:
    pytest.skip(
        "WINGMATE_TEST_DATABASE_URL is not configured.",
        allow_module_level=True,
    )

if ALLOW_TESTS != "YES":
    pytest.skip(
        "Explicit PostgreSQL integration-test approval required.",
        allow_module_level=True,
    )

if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionFactory = sessionmaker(
    bind=engine,
    expire_on_commit=False,
)

@pytest.fixture(scope="session", autouse=True)
def verify_postgresql_branch():
    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "psycopg"

    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar() == 1
        assert connection.execute(
            text("SELECT to_regclass('public.email_analysis_jobs')")
        ).scalar() is not None

    yield
    engine.dispose()


@pytest.fixture
def synthetic_data():
    token = uuid.uuid4().hex

    account_id = uuid.uuid4()
    thread_id = uuid.uuid4()
    email_id = uuid.uuid4()
    job_id = uuid.uuid4()

    with SessionFactory() as db:
        account = EmailAccount(
            id=account_id,
            email_address=f"worker-test-{token}@example.invalid",
            provider="gmail",
        )
        db.add(account)
        db.flush()

        thread = EmailThread(
            id=thread_id,
            email_account_id=account_id,
            gmail_thread_id=f"worker-test-thread-{token}",
        )
        db.add(thread)
        db.flush()

        email = Email(
            id=email_id,
            email_account_id=account_id,
            thread_id=thread_id,
            gmail_message_id=f"worker-test-message-{token}",
            sender="integration-test@example.invalid",
            subject="Synthetic worker integration test",
            body_text="This is synthetic test data.",
            received_at=datetime.now(timezone.utc),
        )
        db.add(email)
        db.flush()

        job = EmailAnalysisJob(
            id=job_id,
            email_id=email_id,
            priority=100,
            max_attempts=3,
        )
        db.add(job)
        db.commit()

    yield {
        "account_id": account_id,
        "thread_id": thread_id,
        "email_id": email_id,
        "job_id": job_id,
    }

    # Delete only records belonging to this synthetic account.
    with SessionFactory() as db:
        email_ids = select(Email.id).where(
            Email.email_account_id == account_id
        )

        db.execute(
            delete(EmailAnalysisJob).where(
                EmailAnalysisJob.email_id.in_(email_ids)
            )
        )
        db.execute(
            delete(EmailAction).where(
                EmailAction.email_id.in_(email_ids)
            )
        )
        db.execute(
            delete(EmailIntelligence).where(
                EmailIntelligence.email_id.in_(email_ids)
            )
        )
        db.execute(
            delete(Email).where(
                Email.email_account_id == account_id
            )
        )
        db.execute(
            delete(EmailThread).where(
                EmailThread.email_account_id == account_id
            )
        )
        db.execute(
            delete(EmailAccount).where(
                EmailAccount.id == account_id
            )
        )
        db.commit()


def load_job(job_id):
    with SessionFactory() as db:
        return db.get(EmailAnalysisJob, job_id)


def create_second_job(account_id, thread_id):
    token = uuid.uuid4().hex

    with SessionFactory() as db:
        email = Email(
            email_account_id=account_id,
            thread_id=thread_id,
            gmail_message_id=f"worker-test-second-{token}",
            sender="integration-test@example.invalid",
            subject="Second synthetic message",
            body_text="Second synthetic test message.",
            received_at=datetime.now(timezone.utc),
        )
        db.add(email)
        db.flush()

        job = EmailAnalysisJob(
            email_id=email.id,
            priority=10,
            max_attempts=3,
        )
        db.add(job)
        db.commit()
        return job.id


def test_postgres_skip_locked_allows_second_worker_to_claim_another_job(
    synthetic_data,
):
    first_id = synthetic_data["job_id"]
    second_id = create_second_job(
        synthetic_data["account_id"],
        synthetic_data["thread_id"],
    )

    # Session A locks the highest-priority job.
    with SessionFactory() as first_session:
        first_session.execute(
            select(EmailAnalysisJob)
            .where(EmailAnalysisJob.id == first_id)
            .with_for_update()
        ).scalar_one()

        # Session B must skip the locked row and claim the second job.
        with SessionFactory() as second_session:
            claimed = claim_next_job(second_session)

        assert claimed is not None
        assert claimed[0] == second_id

        first_session.commit()

    # The first job becomes claimable after the lock is released.
    with SessionFactory() as db:
        claimed_again = claim_next_job(db)

    assert claimed_again is not None
    assert claimed_again[0] == first_id


def test_postgres_lease_renewal_preserves_claim_ownership(
    synthetic_data,
):
    with SessionFactory() as db:
        claimed = claim_next_job(db)

    assert claimed is not None
    job_id, claim_token = claimed

    before = load_job(job_id).locked_until

    assert renew_job_lease(
        SessionFactory,
        job_id,
        claim_token,
    ) is True

    refreshed = load_job(job_id)

    assert refreshed.locked_at == claim_token
    assert refreshed.locked_until > before


def test_postgres_lease_rejects_wrong_owner(synthetic_data):
    with SessionFactory() as db:
        claimed = claim_next_job(db)

    assert claimed is not None
    job_id, claim_token = claimed

    wrong_token = claim_token - timedelta(seconds=1)

    assert renew_job_lease(
        SessionFactory,
        job_id,
        wrong_token,
    ) is False

    refreshed = load_job(job_id)
    assert refreshed.status == "processing"
    assert refreshed.locked_at == claim_token


def test_postgres_expired_lease_cannot_be_renewed(synthetic_data):
    with SessionFactory() as db:
        claimed = claim_next_job(db)

    assert claimed is not None
    job_id, claim_token = claimed

    with SessionFactory() as db:
        job = db.get(EmailAnalysisJob, job_id)
        job.locked_until = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    assert renew_job_lease(
        SessionFactory,
        job_id,
        claim_token,
    ) is False


def test_postgres_crash_recovery_returns_job_to_pending(synthetic_data):
    with SessionFactory() as db:
        job = db.get(
            EmailAnalysisJob,
            synthetic_data["job_id"],
        )
        job.status = "processing"
        job.attempts = 1
        job.locked_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        job.locked_until = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    with SessionFactory() as db:
        recovered = recover_expired_jobs(db)

    refreshed = load_job(synthetic_data["job_id"])

    assert recovered == 1
    assert refreshed.status == "pending"
    assert refreshed.next_retry_at is not None
    assert refreshed.locked_at is None
    assert refreshed.locked_until is None


def test_postgres_exhausted_crashed_job_becomes_failed(synthetic_data):
    with SessionFactory() as db:
        job = db.get(
            EmailAnalysisJob,
            synthetic_data["job_id"],
        )
        job.status = "processing"
        job.attempts = job.max_attempts
        job.locked_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        job.locked_until = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    with SessionFactory() as db:
        recovered = recover_expired_jobs(db)

    refreshed = load_job(synthetic_data["job_id"])

    assert recovered == 1
    assert refreshed.status == "failed"
    assert refreshed.locked_until is None
    assert refreshed.next_retry_at is None


def test_postgres_failed_analysis_uses_first_retry_delay(
    synthetic_data,
    monkeypatch,
):
    def simulated_failure(**kwargs):
        raise RuntimeError("Synthetic provider failure")

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        simulated_failure,
    )

    before = datetime.now(timezone.utc)

    worker = EmailAnalysisWorker(SessionFactory, poll_interval=0.01)
    assert worker.run_once() is True

    refreshed = load_job(synthetic_data["job_id"])

    assert refreshed.status == "pending"
    assert refreshed.attempts == 1
    assert refreshed.next_retry_at >= before + timedelta(seconds=29)
    assert refreshed.last_error is not None
    assert "Synthetic provider failure" not in refreshed.last_error
    assert refreshed.locked_until is None


def test_postgres_exhausted_analysis_becomes_terminal_failure(
    synthetic_data,
    monkeypatch,
):
    with SessionFactory() as db:
        job = db.get(
            EmailAnalysisJob,
            synthetic_data["job_id"],
        )
        job.max_attempts = 1
        db.commit()

    def simulated_failure(**kwargs):
        raise RuntimeError("Synthetic terminal failure")

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        simulated_failure,
    )

    worker = EmailAnalysisWorker(SessionFactory, poll_interval=0.01)
    assert worker.run_once() is True

    refreshed = load_job(synthetic_data["job_id"])

    assert refreshed.status == "failed"
    assert refreshed.attempts == 1
    assert refreshed.next_retry_at is None
    assert refreshed.locked_until is None


def test_postgres_successful_analysis_and_job_completion(
    synthetic_data,
    monkeypatch,
):
    def fake_analysis(**kwargs):
        return object()

    def fake_persistence(session, email_id, result):
        session.add(
            EmailIntelligence(
                email_id=email_id,
                category="other",
                sender_type="unknown",
                department="other",
                summary="Synthetic integration analysis.",
                key_points=["Synthetic key point"],
                urgency="low",
                business_impact="low",
                priority_reason="Synthetic test result.",
                priority_score=10,
                deadlines=[],
                entities=[],
                confidence=0.95,
            )
        )

    monkeypatch.setattr(
        worker_module,
        "analyze_email_for_email",
        fake_analysis,
    )
    monkeypatch.setattr(
        worker_module,
        "persist_email_intelligence",
        fake_persistence,
    )

    worker = EmailAnalysisWorker(SessionFactory, poll_interval=0.01)
    assert worker.run_once() is True

    refreshed = load_job(synthetic_data["job_id"])

    assert refreshed.status == "completed"
    assert refreshed.attempts == 1
    assert refreshed.completed_at is not None
    assert refreshed.locked_at is None
    assert refreshed.locked_until is None

    with SessionFactory() as db:
        intelligence = db.execute(
            select(EmailIntelligence).where(
                EmailIntelligence.email_id == synthetic_data["email_id"]
            )
        ).scalar_one_or_none()

    assert intelligence is not None
    assert intelligence.summary == "Synthetic integration analysis."



def test_postgres_two_concurrent_workers_claim_distinct_jobs(
    synthetic_data,
):
    first_job_id = synthetic_data["job_id"]
    second_job_id = create_second_job(
        synthetic_data["account_id"],
        synthetic_data["thread_id"],
    )

    barrier = threading.Barrier(2)

    def concurrent_claim():
        with SessionFactory() as db:
            barrier.wait(timeout=10)
            return claim_next_job(db)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(concurrent_claim)
        second_future = executor.submit(concurrent_claim)

        first_claim = first_future.result(timeout=30)
        second_claim = second_future.result(timeout=30)

    assert first_claim is not None
    assert second_claim is not None

    claimed_ids = {
        first_claim[0],
        second_claim[0],
    }

    assert claimed_ids == {
        first_job_id,
        second_job_id,
    }
