from sqlalchemy import select, func

from backend.database.connection import SessionLocal
from backend.models import Email, EmailAccount, EmailThread
from backend.services.gmail_client import build_gmail_client
from backend.services.gmail_sync import (
    list_gmail_messages,
    fetch_gmail_message,
)
from backend.services.email_parser import parse_gmail_message
from backend.services.email_ingestion import ingest_email


with SessionLocal() as db:

    account = db.scalar(
        select(EmailAccount).where(
            EmailAccount.email_address == "asadhamzazahid18@gmail.com"
        )
    )

    if account is None:
        raise ValueError("Connected Gmail account not found.")

    email_filter = Email.email_account_id == account.id

    emails_before = db.scalar(
        select(func.count()).select_from(Email).where(email_filter)
    )

    threads_before = db.scalar(
        select(func.count()).select_from(EmailThread).where(
            EmailThread.email_account_id == account.id
        )
    )

    gmail = build_gmail_client(
        db=db,
        account_id=account.id,
    )

    references = list_gmail_messages(
        gmail=gmail,
        max_messages=5,
    )

    for reference in references:
        raw_message = fetch_gmail_message(
            gmail=gmail,
            message_id=reference["id"],
        )

        parsed_email = parse_gmail_message(raw_message)

        ingest_email(
            db=db,
            account_id=account.id,
            parsed_email=parsed_email,
        )

    emails_after = db.scalar(
        select(func.count()).select_from(Email).where(email_filter)
    )

    threads_after = db.scalar(
        select(func.count()).select_from(EmailThread).where(
            EmailThread.email_account_id == account.id
        )
    )

    duplicate_groups = db.execute(
        select(Email.gmail_message_id)
        .where(email_filter)
        .group_by(Email.gmail_message_id)
        .having(func.count() > 1)
    ).all()

    print("\n--- IDEMPOTENCY VERIFICATION ---")
    print("Messages processed again:", len(references))
    print("Email records before:", emails_before)
    print("Email records after:", emails_after)
    print("Thread records before:", threads_before)
    print("Thread records after:", threads_after)
    print("Duplicate message ID groups:", len(duplicate_groups))
    print("Email count unchanged:", emails_before == emails_after)
    print("Thread count unchanged:", threads_before == threads_after)
    print("Duplicate protection:", "PASSED" if not duplicate_groups else "FAILED")
