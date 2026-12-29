"""Add persistent provider cooldowns.

Revision ID: f42a8d91c6b3
Revises: c31a9f7d2e10
"""

from alembic import op
import sqlalchemy as sa


revision = "f42a8d91c6b3"
down_revision = "c31a9f7d2e10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_cooldowns",
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=False),
        sa.Column(
            "cooldown_until",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "provider",
            "model",
            name="pk_provider_cooldowns",
        ),
    )

    op.create_index(
        "ix_provider_cooldowns_until",
        "provider_cooldowns",
        ["cooldown_until"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_provider_cooldowns_until",
        table_name="provider_cooldowns",
    )
    op.drop_table("provider_cooldowns")
