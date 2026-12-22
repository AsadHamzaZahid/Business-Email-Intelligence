import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from groq import APIError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from backend.database.dependencies import get_db
from backend.models.email import Email
from backend.schemas import EmailAnalysisResponse, EmailRead
from backend.services.email_processing_service import (
    EmailNotFoundError as ProcessingEmailNotFoundError,
    process_email,
)
from backend.services.email_intelligence_persistence import (
    EmailNotFoundError as PersistenceEmailNotFoundError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/emails", tags=["Email Intelligence"])


@router.get("/", response_model=list[EmailRead])
def list_emails(
    account_id: UUID | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = select(Email).where(Email.is_deleted.is_(False))

    if account_id is not None:
        query = query.where(Email.email_account_id == account_id)

    query = (
        query.order_by(Email.received_at.desc())
        .offset(offset)
        .limit(limit)
    )

    return db.execute(query).scalars().all()


def get_analysis_response(
    db: Session,
    email_id: UUID,
) -> EmailAnalysisResponse:
    email = db.execute(
        select(Email)
        .options(
            selectinload(Email.intelligence),
            selectinload(Email.action_items),
        )
        .where(Email.id == email_id)
    ).scalar_one_or_none()

    if email is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email not found.",
        )

    if email.intelligence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email has not been analyzed.",
        )

    return EmailAnalysisResponse(
        email_id=email.id,
        intelligence=email.intelligence,
        action_items=email.action_items,
    )


@router.post(
    "/{email_id}/analyze",
    response_model=EmailAnalysisResponse,
)
def analyze_email_endpoint(
    email_id: UUID,
    db: Session = Depends(get_db),
):
    try:
        process_email(session=db, email_id=email_id)
        db.commit()
        return get_analysis_response(db=db, email_id=email_id)

    except HTTPException:
        raise

    except (
        ProcessingEmailNotFoundError,
        PersistenceEmailNotFoundError,
    ):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email not found.",
        ) from None

    except (APIError, ValidationError, RuntimeError):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Email intelligence analysis failed.",
        ) from None

    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save email intelligence.",
        ) from None

    except Exception as exc:
        db.rollback()
        logger.error(
            "Unexpected email intelligence failure "
            "(email_id=%s, exception_type=%s)",
            str(email_id),
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unexpected error while analyzing email.",
        ) from None


@router.get(
    "/{email_id}/intelligence",
    response_model=EmailAnalysisResponse,
)
def get_email_intelligence(
    email_id: UUID,
    db: Session = Depends(get_db),
):
    return get_analysis_response(db, email_id)
