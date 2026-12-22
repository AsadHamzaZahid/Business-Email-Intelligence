from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EmailAccountCreate(BaseModel):
    email_address: str = Field(min_length=5, max_length=320)
    provider: Literal["gmail"] = "gmail"


class EmailAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email_address: str
    provider: str
    connection_status: str
    last_synced_at: datetime | None
    created_at: datetime


class EmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    thread_id: UUID
    sender: str
    subject: str | None
    body_text: str | None
    received_at: datetime


class EmailThreadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    subject: str | None
    snippet: str | None
    last_message_at: datetime | None
