import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from backend.models import (
    Email,
    EmailAccount,
    EmailThread,
    EmailAnalysisJob,
)


def create_email(db_session):
    account = EmailAccount(
        email_address="jobs-test@example.com",
        provider="gmail",
    )
    db_session.add(account)
    db_session.flush()

    thread = EmailThread(
        email_account_id=account.id,
        gmail_thread_id="jobs-test-thread",
    )
    db_session.add(thread)
    db_session.flush()

    email = Email(
        email_account_id=account.id,
        thread_id=thread.id,
        gmail_message_id="jobs-test-message",
        sender="sender@example.com",
        received_at=__import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ),
    )
    db_session.add(email)
    db_session.flush()

    return email


def test_analysis_job_uses_expected_defaults(db_session):
    email = create_email(db_session)

    job = EmailAnalysisJob(email_id=email.id)
    db_session.add(job)
    db_session.commit()

    assert job.id is not None
    assert job.status == "pending"
    assert job.priority == 0
    assert job.attempts == 0
    assert job.max_attempts == 3
    assert job.created_at is not None
    assert job.email.id == email.id


def test_analysis_job_rejects_duplicate_email_job(db_session):
    email = create_email(db_session)

    db_session.add(EmailAnalysisJob(email_id=email.id))
    db_session.commit()

    db_session.add(EmailAnalysisJob(email_id=email.id))

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


@pytest.mark.parametrize(
    "status",
    ["unknown", "queued", "done", ""],
)
def test_analysis_job_rejects_invalid_status(db_session, status):
    email = create_email(db_session)

    job = EmailAnalysisJob(
        email_id=email.id,
        status=status,
    )
    db_session.add(job)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_analysis_job_rejects_invalid_attempt_limits(db_session):
    email = create_email(db_session)

    job = EmailAnalysisJob(
        email_id=email.id,
        attempts=4,
        max_attempts=3,
    )
    db_session.add(job)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_email_deletion_cascades_to_analysis_job(db_session):
    email = create_email(db_session)

    job = EmailAnalysisJob(email_id=email.id)
    db_session.add(job)
    db_session.commit()

    job_id = job.id
    db_session.delete(email)
    db_session.commit()

    assert db_session.get(EmailAnalysisJob, job_id) is None
