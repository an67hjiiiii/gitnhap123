"""Bổ sung bảng user_memories, user_memory_settings (Mục 31 LTM) và run_checkpoints (Mục 33 Durable Checkpoint/Resume).
Chỉ thêm bảng mới, không sửa hay xóa bảng hiện có.

Revision ID: 20261128_18
Revises: 20261120_17
Create Date: 2026-11-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261128_18"
down_revision = "20261120_17"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_memories",
        sa.Column("memory_id", sa.String(64), primary_key=True),
        sa.Column("owner_user_id", sa.String(64), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("scope_type", sa.String(16), nullable=False, server_default="USER"),
        sa.Column("scope_id", sa.String(64), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False, server_default="preference"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sensitivity", sa.String(16), nullable=False, server_default="NORMAL"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("scope_type IN ('USER', 'SPACE')", name="ck_user_memories_scope_type"),
        sa.CheckConstraint("kind IN ('preference', 'project_context', 'decision', 'milestone')", name="ck_user_memories_kind"),
        sa.CheckConstraint("status IN ('ACTIVE', 'DISABLED', 'DELETED')", name="ck_user_memories_status"),
        sa.CheckConstraint("sensitivity IN ('NORMAL', 'RESTRICTED')", name="ck_user_memories_sensitivity"),
    )
    op.create_index("ix_user_memories_owner_scope", "user_memories", ["owner_user_id", "scope_type", "scope_id", "status"])

    op.create_table(
        "user_memory_settings",
        sa.Column("owner_user_id", sa.String(64), sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "run_checkpoints",
        sa.Column("checkpoint_id", sa.String(64), primary_key=True),
        sa.Column("run_id", sa.String(128), nullable=False),
        sa.Column("owner_user_id", sa.String(64), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("space_id", sa.String(64), nullable=True),
        sa.Column("conversation_id", sa.String(64), nullable=True),
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_run_checkpoints_run_attempt", "run_checkpoints", ["run_id", "attempt_no", "task_id"])
    op.create_index("ix_run_checkpoints_owner", "run_checkpoints", ["owner_user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_run_checkpoints_owner", table_name="run_checkpoints")
    op.drop_index("ix_run_checkpoints_run_attempt", table_name="run_checkpoints")
    op.drop_table("run_checkpoints")
    op.drop_table("user_memory_settings")
    op.drop_index("ix_user_memories_owner_scope", table_name="user_memories")
    op.drop_table("user_memories")
