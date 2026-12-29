from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.database.base import Base


class ProviderCooldown(Base):
    __tablename__ = "provider_cooldowns"

    __table_args__ = (
        Index(
            "ix_provider_cooldowns_until",
            "cooldown_until",
        ),
    )

    provider: Mapped[str] = mapped_column(
        String(40),
        primary_key=True,
    )

    model: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    cooldown_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
