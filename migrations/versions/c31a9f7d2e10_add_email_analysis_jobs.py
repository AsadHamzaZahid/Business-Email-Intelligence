"""Add email analysis jobs.

Revision ID: c31a9f7d2e10
Revises: ea44b21cbec8
"""

from alembic import op
import sqlalchemy as sa


revision = "c31a9f7d2e10"
down_revision = "ea44b21cbec8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_analysis_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            server_default="3",
            nullable=False,
        ),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_email_analysis_jobs_status",
        ),
        sa.CheckConstraint(
            "attempts >= 0",
            name="ck_email_analysis_jobs_attempts",
        ),
        sa.CheckConstraint(
            "max_attempts >= 1",
            name="ck_email_analysis_jobs_max_attempts",
        ),
        sa.CheckConstraint(
            "attempts <= max_attempts",
            name="ck_email_analysis_jobs_attempt_limit",
        ),
        sa.CheckConstraint(
            "priority >= 0",
            name="ck_email_analysis_jobs_priority",
        ),
        sa.ForeignKeyConstraint(
            ["email_id"],
            ["emails.id"],
            name="fk_email_analysis_jobs_email_id_emails",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "email_id",
            name="uq_email_analysis_jobs_email_id",
        ),
    )

    op.create_index(
        "ix_email_analysis_jobs_claim",
        "email_analysis_jobs",
        ["status", "priority", "next_retry_at", "created_at"],
        unique=False,
    )

    op.create_index(
        "ix_email_analysis_jobs_locked_until",
        "email_analysis_jobs",
        ["status", "locked_until"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_email_analysis_jobs_locked_until",
        table_name="email_analysis_jobs",
    )
    op.drop_index(
        "ix_email_analysis_jobs_claim",
        table_name="email_analysis_jobs",
    )
    op.drop_table("email_analysis_jobs")
