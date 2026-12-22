from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database.dependencies import get_db
from backend.schemas import EmailAccountCreate, EmailAccountRead
from backend.services.email_account import (
    DuplicateEmailAccountError,
    create_email_account,
    get_all_email_accounts,
)


router = APIRouter(
    prefix="/accounts",
    tags=["Email Accounts"],
)


@router.get(
    "/",
    response_model=list[EmailAccountRead],
)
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
        )
