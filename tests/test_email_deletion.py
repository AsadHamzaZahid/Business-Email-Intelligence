from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Email, EmailAccount, EmailThread
from backend.services.email_ingestion import mark_email_deleted


def test_email_soft_deletion(db_session: Session):
    db = db_session

    account = EmailAccount(
        email_address="deletion-test@example.com",
        provider="gmail",
    )

    db.add(account)
    db.flush()

    thread = EmailThread(
        email_account_id=account.id,
        gmail_thread_id="deletion-test-thread",
        subject="Temporary deletion test",
    )

    db.add(thread)
    db.flush()

    email = Email(
        email_account_id=account.id,
        thread_id=thread.id,
        gmail_message_id="deletion-test-message",
        sender="test@example.com",
        subject="Temporary deletion test",
        body_text="Temporary test content.",
        received_at=datetime.now(timezone.utc),
        gmail_labels=["INBOX"],
        is_deleted=False,
    )

    db.add(email)
    db.commit()

    # Test 1: Existing email gets marked as deleted.
    result = mark_email_deleted(
        db=db,
        account_id=account.id,
        gmail_message_id="deletion-test-message",
    )

    assert result is True

    deleted_email = db.scalar(
        select(Email).where(
            Email.email_account_id == account.id,
            Email.gmail_message_id == "deletion-test-message",
        )
    )

    assert deleted_email is not None
    assert deleted_email.is_deleted is True
    assert deleted_email.deleted_at is not None

    original_deleted_at = deleted_email.deleted_at

    # Test 2: Repeated deletion preserves the exact timestamp.
    result = mark_email_deleted(
        db=db,
        account_id=account.id,
        gmail_message_id="deletion-test-message",
    )

    assert result is True

    db.refresh(deleted_email)

    assert deleted_email.deleted_at.replace(tzinfo=timezone.utc) == original_deleted_at.replace(
        tzinfo=timezone.utc
    )

    # Test 3: Unknown email returns False.
    result = mark_email_deleted(
        db=db,
        account_id=account.id,
        gmail_message_id="nonexistent-test-message",
    )

    assert result is False
