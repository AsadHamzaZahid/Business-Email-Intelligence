import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base


class EmailAnalysisJob(Base):
    __tablename__ = "email_analysis_jobs"

    __table_args__ = (
        UniqueConstraint(
            "email_id",
            name="uq_email_analysis_jobs_email_id",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_email_analysis_jobs_status",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="ck_email_analysis_jobs_attempts",
        ),
        CheckConstraint(
            "max_attempts >= 1",
            name="ck_email_analysis_jobs_max_attempts",
        ),
        CheckConstraint(
            "attempts <= max_attempts",
            name="ck_email_analysis_jobs_attempt_limit",
        ),
        CheckConstraint(
            "priority >= 0",
            name="ck_email_analysis_jobs_priority",
        ),
        Index(
            "ix_email_analysis_jobs_claim",
            "status",
            "priority",
            "next_retry_at",
            "created_at",
        ),
        Index(
            "ix_email_analysis_jobs_locked_until",
            "status",
            "locked_until",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    email_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("emails.id", ondelete="CASCADE"),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    email: Mapped["Email"] = relationship(
        back_populates="analysis_job",
    )
