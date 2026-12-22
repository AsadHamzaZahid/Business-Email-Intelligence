from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.email_intelligence import (
    Deadline,
    ExtractedEntity,
)


class EmailIntelligenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email_id: UUID

    category: str
    sender_type: str
    department: str

    summary: str
    key_points: list[str]

    urgency: str
    business_impact: str
    priority_reason: str
    priority_score: int | None

    deadlines: list[Deadline]
    entities: list[ExtractedEntity]

    confidence: float

    created_at: datetime
    updated_at: datetime


class EmailActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email_id: UUID

    description: str
    original_description: str

    owner_role: str | None
    deadline: str | None

    approval_status: str
    reviewed_at: datetime | None
    review_note: str | None

    created_at: datetime
    updated_at: datetime


class EmailAnalysisResponse(BaseModel):
    email_id: UUID
    intelligence: EmailIntelligenceRead
    action_items: list[EmailActionRead]


class ActionReviewRequest(BaseModel):
    review_note: str | None = Field(
        default=None,
        max_length=5000,
    )


class ActionEditRequest(BaseModel):
    description: str = Field(
        min_length=1,
        max_length=10000,
    )
