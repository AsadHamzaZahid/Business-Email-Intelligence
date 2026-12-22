from sqlalchemy import select

from backend.database.connection import SessionLocal
from backend.models.email_account import EmailAccount
from backend.models.oauth_credential import OAuthCredential


with SessionLocal() as db:
    accounts = db.scalars(
        select(EmailAccount).where(
            EmailAccount.provider == "gmail"
        )
    ).all()

    if not accounts:
        print("No Gmail accounts found.")
    else:
        for account in accounts:
            credential = db.scalar(
                select(OAuthCredential).where(
                    OAuthCredential.email_account_id == account.id
                )
            )

            print("\n--- Gmail Account ---")
            email = account.email_address
            email_parts = email.split('@', 1)
            masked_email = email_parts[0][:2] + '***@' + email_parts[1]
            print('Email:', masked_email)
            print("Provider:", account.provider)
            print("Connection:", account.connection_status)
            print("Credentials exist:", credential is not None)

            if credential:
                print(
                    "Access token stored:",
                    bool(credential.encrypted_access_token),
                )
                print(
                    "Refresh token stored:",
                    bool(credential.encrypted_refresh_token),
                )
                print("Token expiry:", credential.token_expiry)
                print("Granted scopes:", credential.scopes)
