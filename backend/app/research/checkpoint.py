"""Trạng thái tác vụ bền vững, Checkpoint từng task và Resume sau gián đoạn (V1.1 Mục 33: AI-JOB-01..22).

Kiến trúc tối giản dùng trực tiếp PostgreSQL (bảng run_checkpoints), không thêm Celery/Redis:
- Lưu snapshot bất biến tại thời điểm bắt đầu (query, source_ids, source_snapshot_id, mode, condition, plan tasks, budgets).
- Commit checkpoint ngay khi từng task con hoàn tất hợp lệ (AI-JOB-03, AI-JOB-04).
- Khi khởi động lại backend: tự động đánh dấu các lượt đang PENDING/RUNNING là INTERRUPTED, không bao giờ treo RUNNING vĩnh viễn (AI-JOB-07).
- Khi gọi POST /api/runs/{run_id}/resume: kiểm tra lại chủ sở hữu, xác thực lại quyền mọi source_ids (AI-JOB-09, LONG-T10),
  khấu trừ ngân sách calls/tokens đã dùng qua các attempt (AI-JOB-10), bỏ qua các task đã verified (AI-JOB-08) và chạy tiếp phần còn lại.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select

from app.core.access import referenced_source_ids, visible_source_ids
from app.research.planning_retrieval import planning_source_ids
from app.storage.postgres.models import RunCheckpointRecord, RunRecord

SNAPSHOT_TASK_ID = "__SNAPSHOT__"


def save_run_snapshot(
    session_factory,
    *,
    run_id: str,
    owner_user_id: str | None,
    space_id: str | None,
    conversation_id: str | None,
    attempt_no: int,
    snapshot: dict[str, Any],
) -> None:
    if session_factory is None or not owner_user_id:
        return
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        row = RunCheckpointRecord(
            checkpoint_id="cp_" + uuid.uuid4().hex[:12],
            run_id=str(run_id),
            owner_user_id=str(owner_user_id),
            space_id=space_id,
            conversation_id=conversation_id,
            attempt_no=int(attempt_no),
            task_id=SNAPSHOT_TASK_ID,
            status="SNAPSHOT",
            payload=dict(snapshot),
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.commit()


def commit_task_checkpoint(
    session_factory,
    *,
    run_id: str,
    owner_user_id: str | None,
    space_id: str | None,
    conversation_id: str | None,
    attempt_no: int,
    task_id: str,
    status: str,
    result_dict: dict[str, Any],
    evidence_ids: list[str],
    llm_calls_used: int,
    tokens_used: int,
) -> None:
    """Chỉ commit checkpoint sau khi task output hợp lệ đã hoàn tất (AI-JOB-04)."""
    if session_factory is None or not owner_user_id:
        return
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        row = RunCheckpointRecord(
            checkpoint_id="cp_" + uuid.uuid4().hex[:12],
            run_id=str(run_id),
            owner_user_id=str(owner_user_id),
            space_id=space_id,
            conversation_id=conversation_id,
            attempt_no=int(attempt_no),
            task_id=str(task_id),
            status=str(status),
            payload={
                "result": dict(result_dict),
                "evidence_ids": list(evidence_ids),
                "llm_calls_used": int(llm_calls_used),
                "tokens_used": int(tokens_used),
                "checkpoint_at": now.isoformat(),
            },
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.commit()


def load_run_checkpoints(
    session_factory,
    run_id: str,
    owner_user_id: str,
    *,
    expected_space_id: str | None = None,
    is_admin: bool = False,
) -> dict[str, Any]:
    """Đọc toàn bộ snapshot & các task đã verified cho một run_id, kiểm tra quyền sở hữu và phạm vi không gian."""
    if session_factory is None:
        raise LookupError("checkpoints require PostgreSQL")
    with session_factory() as db:
        rows = db.execute(
            select(RunCheckpointRecord)
            .where(RunCheckpointRecord.run_id == str(run_id))
            .order_by(RunCheckpointRecord.created_at.asc())
        ).scalars().all()
        if not rows:
            raise LookupError("checkpoint not found")
        row_space_id = rows[0].space_id
        if row_space_id != expected_space_id:
            raise PermissionError("forbidden")
        # Trong không gian tổ chức (row_space_id is not None), ADMIN hệ thống không được đọc vượt quyền nội dung tổ chức.
        if row_space_id is not None:
            if str(rows[0].owner_user_id) != str(owner_user_id):
                raise PermissionError("forbidden")
        elif not is_admin and str(rows[0].owner_user_id) != str(owner_user_id):
            raise PermissionError("forbidden")
        # mốc lưu chứa câu trả lời từng việc: mất quyền với tài liệu gốc thì ẩn như lượt chạy (PostgresRunStore.get)
        if row_space_id is not None and not (
            referenced_source_ids([r.payload for r in rows]) - planning_source_ids()
            <= visible_source_ids(db, str(owner_user_id), row_space_id)
        ):
            raise PermissionError("source access revoked")
        snapshot = None
        verified_tasks: dict[str, dict[str, Any]] = {}
        max_attempt = 1
        prior_calls = 0
        prior_tokens = 0
        history = []
        for r in rows:
            max_attempt = max(max_attempt, int(r.attempt_no or 1))
            history.append({
                "checkpoint_id": r.checkpoint_id,
                "attempt_no": r.attempt_no,
                "task_id": r.task_id,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })
            if r.task_id == SNAPSHOT_TASK_ID:
                snapshot = dict(r.payload or {})
            else:
                p = dict(r.payload or {})
                prior_calls = max(prior_calls, int(p.get("llm_calls_used") or 0))
                prior_tokens = max(prior_tokens, int(p.get("tokens_used") or 0))
                if r.status in {"COMPLETE", "PARTIAL", "NO_EVIDENCE"} and isinstance(p.get("result"), dict):
                    verified_tasks[r.task_id] = p
        return {
            "run_id": str(run_id),
            "owner_user_id": rows[0].owner_user_id,
            "space_id": rows[0].space_id,
            "conversation_id": rows[0].conversation_id,
            "snapshot": snapshot,
            "verified_tasks": verified_tasks,
            "last_attempt": max_attempt,
            "prior_llm_calls": prior_calls,
            "prior_tokens": prior_tokens,
            "checkpoints": history,
        }


def mark_interrupted_runs(session_factory) -> int:
    """Chạy khi backend khởi động: đánh dấu mọi run đang PENDING/RUNNING bị ngắt thành INTERRUPTED (AI-JOB-07)."""
    if session_factory is None:
        return 0
    with session_factory() as db:
        # lượt đang chạy lưu status rỗng, trạng thái thật nằm ở extra_data.lifecycle_status (PostgresRunStore.save)
        running = ("PENDING", "RUNNING")
        rows = db.scalars(select(RunRecord).where(or_(
            RunRecord.status.in_(running), RunRecord.extra_data["lifecycle_status"].as_string().in_(running)))).all()
        for row in rows:
            row.status = "INTERRUPTED"
            row.extra_data = {**(row.extra_data or {}), "status": "INTERRUPTED", "lifecycle_status": "INTERRUPTED"}
        db.commit()
        return len(rows)


__all__ = [
    "SNAPSHOT_TASK_ID",
    "commit_task_checkpoint",
    "load_run_checkpoints",
    "mark_interrupted_runs",
    "save_run_snapshot",
]
