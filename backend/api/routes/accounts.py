from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from googleapiclient.errors import HttpError
from sqlalchemy.orm import Session

from backend.database.dependencies import get_db
from backend.models.email_account import EmailAccount
from backend.schemas import EmailAccountCreate, EmailAccountRead
from backend.services.email_account import (
    DuplicateEmailAccountError,
    create_email_account,
    get_all_email_accounts,
)
from backend.services.gmail_sync import sync_gmail_account

router = APIRouter(prefix="/accounts", tags=["Email Accounts"])


@router.get("/", response_model=list[EmailAccountRead])
def list_email_accounts(db: Session = Depends(get_db)):
    return get_all_email_accounts(db)


@router.post(
    "/",
    response_model=EmailAccountRead,
    status_code=status.HTTP_201_CREATED,
)
def register_email_account(
    account_data: EmailAccountCreate,
    db: Session = Depends(get_db),
):
    try:
        return create_email_account(
            db=db,
            email_address=account_data.email_address,
            provider=account_data.provider,
        )
    except DuplicateEmailAccountError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email account is already registered.",
        ) from None


@router.post("/{account_id}/sync")
def sync_email_account(
    account_id: UUID,
    db: Session = Depends(get_db),
):
    account = db.get(EmailAccount, account_id)

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email account not found.",
        )

    try:
        return sync_gmail_account(
            db=db,
            account_id=account_id,
        )

    except ValueError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not synchronize this email account.",
        ) from None

    except HttpError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gmail synchronization failed.",
        ) from None

    except Exception as exc:
        db.rollback()
        import logging
        logging.getLogger(__name__).error(
            "Gmail synchronization failed "
            "(account_id=%s, exception_type=%s)",
            str(account_id),
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unexpected error while synchronizing email account.",
        ) from None
