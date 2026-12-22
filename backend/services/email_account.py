from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import EmailAccount


class DuplicateEmailAccountError(Exception):
    pass


def get_all_email_accounts(db: Session) -> list[EmailAccount]:
    statement = select(EmailAccount).order_by(
        EmailAccount.created_at.desc()
    )

    return list(db.scalars(statement).all())


def create_email_account(
    db: Session,
    email_address: str,
    provider: str = "gmail",
) -> EmailAccount:

    account = EmailAccount(
        email_address=email_address,
        provider=provider,
    )

    db.add(account)

    try:
        db.commit()

    except IntegrityError:
        db.rollback()
        raise DuplicateEmailAccountError from None

    except Exception:
        db.rollback()
        raise

    db.refresh(account)

    return account
