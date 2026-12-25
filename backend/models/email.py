import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, JSON

from sqlalchemy import (
    DateTime,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base


class Email(Base):
    __tablename__ = "emails"

    __table_args__ = (
        UniqueConstraint(
            "email_account_id",
            "gmail_message_id",
            name="uq_email_account_gmail_id",
        ),
        ForeignKeyConstraint(
            ["email_account_id", "thread_id"],
            ["email_threads.email_account_id", "email_threads.id"],
            name="fk_email_account_thread",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    email_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        nullable=False,
    )

    thread_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        nullable=False,
        index=True,
    )

    gmail_message_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    sender: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
    )

    subject: Mapped[str | None] = mapped_column(
        String(998),
        nullable=True,
    )

    body_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    body_html: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    gmail_labels: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    thread: Mapped["EmailThread"] = relationship(
        back_populates="emails",
        foreign_keys=[thread_id],
    )

    action_items: Mapped[list["EmailAction"]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )

    intelligence: Mapped["EmailIntelligence | None"] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
        uselist=False,
    )

    analysis_job: Mapped["EmailAnalysisJob | None"] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
        uselist=False,
    )
