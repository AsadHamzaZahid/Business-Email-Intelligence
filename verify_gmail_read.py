from sqlalchemy import select

from backend.database.connection import SessionLocal
from backend.models.email_account import EmailAccount
from backend.services.gmail_client import build_gmail_client


with SessionLocal() as db:
    account = db.scalar(
        select(EmailAccount).where(
            EmailAccount.email_address == "asadhamzazahid18@gmail.com"
        )
    )

    if account is None:
        raise ValueError("Connected Gmail account not found.")

    gmail = build_gmail_client(
        db=db,
        account_id=account.id,
    )

    profile = gmail.users().getProfile(
        userId="me"
    ).execute()

    response = gmail.users().messages().list(
        userId="me",
        maxResults=5,
    ).execute()

    messages = response.get("messages", [])

    print("Gmail API connection: SUCCESS")
    print("Authenticated account:", profile.get("emailAddress"))
    print("Message references retrieved:", len(messages))
    print("More messages available:", bool(response.get("nextPageToken")))
