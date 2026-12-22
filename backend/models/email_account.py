import uuid
from datetime import datetime, timezone

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.models.oauth_credential import OAuthCredential

from sqlalchemy import (
    DateTime,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base


class EmailAccount(Base):
    __tablename__ = "email_accounts"

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "email_address",
            name="uq_email_account_provider_address",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    email_address: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="gmail",
    )

    connection_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="disconnected",
    )

    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    history_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    oauth_credentials: Mapped["OAuthCredential | None"] = relationship(
        back_populates="email_account",
        cascade="all, delete-orphan",
        uselist=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    threads: Mapped[list["EmailThread"]] = relationship(
        back_populates="email_account",
        cascade="all, delete-orphan",
    )
