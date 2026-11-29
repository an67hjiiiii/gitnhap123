"""Mở rộng studio_feedback.run_id lên 128 ký tự khớp runs.run_id và thêm bảng password_reset_tokens (US03).

Revision ID: 20261129_19
Revises: 20261128_18
Create Date: 2026-11-29
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261129_19"
down_revision = "20261128_18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "studio_feedback",
        "run_id",
        existing_type=sa.String(length=80),
        type_=sa.String(length=128),
        existing_nullable=False,
    )
    op.create_table(
        "password_reset_tokens",
        sa.Column("request_id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(128), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("issued_by", sa.String(64), sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING', 'ISSUED', 'USED', 'EXPIRED', 'CANCELLED')",
            name="ck_password_reset_status",
        ),
    )
    op.create_index(
        "ix_password_reset_user_status",
        "password_reset_tokens",
        ["user_id", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_password_reset_user_status", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
    op.alter_column(
        "studio_feedback",
        "run_id",
        existing_type=sa.String(length=128),
        type_=sa.String(length=80),
        existing_nullable=False,
    )
