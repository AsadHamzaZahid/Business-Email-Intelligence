from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database.dependencies import get_db
from backend.models.email_action import EmailAction
from backend.schemas.email_api import (
    ActionEditRequest,
    ActionReviewRequest,
    EmailActionRead,
)
from backend.services.email_action_service import (
    EmailActionNotFoundError,
    InvalidActionTransitionError,
    approve_action,
    edit_action,
    reject_action,
)

router = APIRouter(
    prefix="/actions",
    tags=["Email Action Approval"],
)


@router.get("/", response_model=list[EmailActionRead])
def list_email_actions(
    approval_status: Literal["pending", "approved", "rejected"] | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = select(EmailAction)

    if approval_status is not None:
        query = query.where(
            EmailAction.approval_status == approval_status
        )

    query = (
        query.order_by(EmailAction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    return db.execute(query).scalars().all()


@router.post(
    "/{action_id}/approve",
    response_model=EmailActionRead,
)
def approve_email_action(
    action_id: UUID,
    request: ActionReviewRequest,
    db: Session = Depends(get_db),
):
    try:
        action = approve_action(
            session=db,
            action_id=action_id,
            review_note=request.review_note,
        )
        db.commit()
        db.refresh(action)
        return action

    except EmailActionNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email action not found.",
        ) from None

    except InvalidActionTransitionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not approve email action.",
        ) from None


@router.post(
    "/{action_id}/reject",
    response_model=EmailActionRead,
)
def reject_email_action(
    action_id: UUID,
    request: ActionReviewRequest,
    db: Session = Depends(get_db),
):
    try:
        action = reject_action(
            session=db,
            action_id=action_id,
            review_note=request.review_note,
        )
        db.commit()
        db.refresh(action)
        return action

    except EmailActionNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email action not found.",
        ) from None

    except InvalidActionTransitionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not reject email action.",
        ) from None


@router.patch(
    "/{action_id}/edit",
    response_model=EmailActionRead,
)
def edit_email_action(
    action_id: UUID,
    request: ActionEditRequest,
    db: Session = Depends(get_db),
):
    try:
        action = edit_action(
            session=db,
            action_id=action_id,
            new_description=request.description,
        )
        db.commit()
        db.refresh(action)
        return action

    except EmailActionNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email action not found.",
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
            detail="Could not edit email action.",
        ) from None
