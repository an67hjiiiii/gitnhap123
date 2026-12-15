"""Bài đang soạn trong tổ chức: studio_reports có thêm không gian (NULL = cá nhân, như mọi bản ghi cũ). Chỉ thêm, không đổi dữ liệu cũ.

Revision ID: 20261215_21
Revises: 20261130_20
Create Date: 2026-12-15
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261215_21"
down_revision = "20261130_20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("studio_reports", sa.Column("space_id", sa.String(length=64), sa.ForeignKey("org_spaces.space_id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_studio_reports_space", "studio_reports", ["space_id", "owner_user_id"])


def downgrade() -> None:
    # bài soạn trong tổ chức không được rơi về phạm vi cá nhân khi bỏ cột
    op.execute("DELETE FROM studio_reports WHERE space_id IS NOT NULL")
    op.drop_index("ix_studio_reports_space", table_name="studio_reports")
    op.drop_column("studio_reports", "space_id")
