import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base


class EmailThread(Base):
    __tablename__ = "email_threads"

    __table_args__ = (
        UniqueConstraint(
            "email_account_id",
            "gmail_thread_id",
            name="uq_thread_account_gmail_id",
        ),
        UniqueConstraint(
            "email_account_id",
            "id",
            name="uq_thread_account_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    email_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("email_accounts.id"),
        nullable=False,
        index=True,
    )

    gmail_thread_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    subject: Mapped[str | None] = mapped_column(
        String(998),
        nullable=True,
    )

    snippet: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    email_account: Mapped["EmailAccount"] = relationship(
        back_populates="threads",
    )

    emails: Mapped[list["Email"]] = relationship(
        back_populates="thread",
        cascade="all, delete-orphan",
        foreign_keys="Email.thread_id",
    )
