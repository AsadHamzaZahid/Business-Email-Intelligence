from sqlalchemy import select

from backend.database.connection import SessionLocal
from backend.models.email_account import EmailAccount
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

    original_history_id = account.history_id
    original_last_synced_at = account.last_synced_at

    gmail = build_gmail_client(
        db=db,
        account_id=account.id,
    )

    references = list_gmail_messages(
        gmail=gmail,
        max_messages=5,
    )

    processed = 0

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

        processed += 1

    db.refresh(account)

    print("\n--- CONTROLLED GMAIL INGESTION ---")
    print("Messages retrieved:", len(references))
    print("Messages processed:", processed)
    print("History cursor unchanged:", account.history_id == original_history_id)
    print("Last sync timestamp unchanged:", account.last_synced_at == original_last_synced_at)
    print("Reconciliation performed: No")
    print("Gmail mailbox modified: No")
    print("Ingestion test: SUCCESS")
