"""Việc cần xem xét: nhớ "đã xử lý / bỏ qua". Kết quả đã lưu: ghim, nguồn đã dùng. Chỉ thêm, không đổi dữ liệu cũ.

Revision ID: 20261130_20
Revises: 20261129_19
Create Date: 2026-11-30
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261130_20"
down_revision = "20261129_19"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "studio_work_item_states",
        sa.Column("owner_user_id", sa.String(length=64), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_key", sa.String(length=200), nullable=False),
        sa.Column("state", sa.String(length=8), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("state IN ('done', 'ignored')", name="ck_work_item_state"),
        sa.PrimaryKeyConstraint("owner_user_id", "item_key"),
    )
    op.add_column("studio_reports", sa.Column("pinned", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("studio_reports", sa.Column("source_ids", postgresql.JSONB(), server_default="[]", nullable=False))
    # bản lưu cũ: lấy mã tài liệu nằm trong nội dung, để báo được "nguồn đã đổi"
    op.execute("""UPDATE studio_reports r SET source_ids = COALESCE(
        (SELECT jsonb_agg(DISTINCT m[1]) FROM regexp_matches(r.payload::text, '(src_[0-9a-f]{16})', 'g') AS m), '[]'::jsonb)""")


def downgrade() -> None:
    op.drop_column("studio_reports", "source_ids")
    op.drop_column("studio_reports", "pinned")
    op.drop_table("studio_work_item_states")
