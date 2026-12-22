from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import EmailAccount, OAuthCredential
from backend.services.token_encryption import encrypt_token


def save_google_credentials(
    db: Session,
    email_address: str,
    credentials,
) -> EmailAccount:
    if not credentials.token:
        raise ValueError("Google did not return an access token.")

    try:
        # Find an existing Gmail account.
        statement = select(EmailAccount).where(
            EmailAccount.provider == "gmail",
            EmailAccount.email_address == email_address,
        )

        account = db.scalar(statement)

        # Create the account if it doesn't exist.
        if account is None:
            account = EmailAccount(
                email_address=email_address,
                provider="gmail",
            )
            db.add(account)
            db.flush()

        account.connection_status = "connected"

        # Find existing OAuth credentials.
        credential_statement = select(OAuthCredential).where(
            OAuthCredential.email_account_id == account.id
        )

        oauth_credential = db.scalar(credential_statement)

        encrypted_access = encrypt_token(credentials.token)

        # Encrypt a refresh token only when Google provides one.
        encrypted_refresh = (
            encrypt_token(credentials.refresh_token)
            if credentials.refresh_token
            else None
        )

        if oauth_credential is None:
            oauth_credential = OAuthCredential(
                email_account_id=account.id,
                encrypted_access_token=encrypted_access,
                encrypted_refresh_token=encrypted_refresh,
                token_expiry=credentials.expiry,
                scopes=list(credentials.scopes or []),
            )

            db.add(oauth_credential)

        else:
            oauth_credential.encrypted_access_token = encrypted_access

            # Preserve the existing refresh token if Google
            # doesn't provide a replacement.
            if encrypted_refresh is not None:
                oauth_credential.encrypted_refresh_token = (
                    encrypted_refresh
                )

            oauth_credential.token_expiry = credentials.expiry
            oauth_credential.scopes = list(
                credentials.scopes or []
            )

        db.commit()
        db.refresh(account)

        return account

    except Exception:
        db.rollback()
        raise
