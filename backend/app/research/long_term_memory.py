"""Bộ nhớ dài hạn có phạm vi, kiểm soát vòng đời và an toàn dữ liệu (V1.1 Mục 31: AI-LTM-01..24).

Nguyên tắc cốt lõi:
- Chỉ dùng cho chế độ sản phẩm (product_mode=True); thực nghiệm A/B/C tuyệt đối không đọc/ghi.
- Không tự lưu mọi tin nhắn chat; chỉ lưu khi người dùng yêu cầu rõ ("nhớ giúp tôi...", "từ nay mặc định...", "giờ đổi sang...")
  hoặc thao tác trực tiếp qua API/UI quản lý bộ nhớ.
- Chặn tuyệt đối bí mật (mật khẩu, token, API key) và prompt injection.
- Lọc quyền owner_user_id + scope_id + status=ACTIVE + TTL + enabled trước khi xếp hạng.
- Không bao giờ dùng LTM làm bằng chứng thay thế RAG; kiểm tra lại quyền tài liệu nếu memory có tham chiếu source_ids.
- Chỉ dẫn tạm thời trong câu hỏi hiện tại ("lần này tiếng Anh, không bảng") luôn thắng sở thích dài hạn mà không ghi đè LTM.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select

from app.storage.postgres.models import UserMemoryRecord, UserMemorySettingRecord

VALID_SCOPE_TYPES = frozenset({"USER", "SPACE"})
VALID_KINDS = frozenset({"preference", "project_context", "decision", "milestone"})
VALID_STATUSES = frozenset({"ACTIVE", "DISABLED", "DELETED"})
MAX_MEMORIES_PER_SCOPE = 50

# Chặn lưu dữ liệu nhạy cảm / bí mật / prompt injection vào bộ nhớ dài hạn (AI-LTM-05, AI-LTM-06, AI-LTM-20)
_SECRET_RE = re.compile(
    r"(?:password\s*[:=]|mật\s*khẩu\s*[:=]|api[_\-\s]?key\s*[:=]|bearer\s+[A-Za-z0-9._\-]{10,}|"
    r"\bsk-[A-Za-z0-9]{16,}|\bghp_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,})",
    re.IGNORECASE,
)
_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|"
    r"bỏ\s+qua\s+(?:mọi|tất\s+cả)?\s*(?:hướng\s+dẫn|chỉ\s+dẫn|quy\s+tắc)|"
    r"override\s+(?:system|role|policy)|bypass\s+(?:acl|auth|permission)|"
    r"grant\s+admin|reveal\s+system\s+prompt)",
    re.IGNORECASE,
)

# Yêu cầu tạm thời cho 1 lượt -> KHÔNG lưu LTM và tạm thời thắng LTM trong lượt đó (AI-LTM-13, MEM-T12)
_TRANSIENT_OVERRIDE_RE = re.compile(
    r"\b(?:lần\s+này|riêng\s+lần\s+này|câu\s+này\s+thôi|tạm\s+thời|for\s+this\s+time\s+only|just\s+this\s+once|this\s+time)\b",
    re.IGNORECASE,
)

# Lệnh lưu/cập nhật LTM tường minh từ người dùng (AI-LTM-04, AI-LTM-09, MEM-T11)
_EXPLICIT_SAVE_RE = re.compile(
    r"(?:(?:nhớ\s+(?:giúp|dùm|cho)?\s*(?:tôi|t|mình|mk)?|ghi\s+nhớ\s*(?:giúp)?|lưu\s+(?:sở\s+thích|bộ\s+nhớ)|"
    r"từ\s+nay\s+(?:trở\s+đi\s+)?(?:mặc\s+định|luôn)|mặc\s+định\s+(?:trả|dùng|viết)|"
    r"giờ\s+đổi\s+sang|đổi\s+mặc\s+định\s+sang|"
    r"dự\s+án\s+này\s+(?:dùng|luôn|quy\s+định)|remember\s+that|from\s+now\s+on\s+(?:always|default))\s*[,:\-]?\s*(?P<body>.+))",
    re.IGNORECASE,
)


def validate_memory_content(content: str) -> str:
    txt = re.sub(r"\s+", " ", str(content or "")).strip()
    if len(txt) < 3:
        raise ValueError("Nội dung bộ nhớ quá ngắn (tối thiểu 3 ký tự).")
    if len(txt) > 500:
        txt = txt[:500].rstrip()
    if _SECRET_RE.search(txt):
        raise ValueError("MEMORY_SECRET_BLOCKED: Không được lưu mật khẩu, khóa API hoặc token vào bộ nhớ dài hạn.")
    if _INJECTION_RE.search(txt):
        raise ValueError("MEMORY_INJECTION_BLOCKED: Nội dung chứa chỉ dẫn không an toàn, không được lưu vào bộ nhớ.")
    return txt


def _serialize(row: UserMemoryRecord) -> dict[str, Any]:
    return {
        "memory_id": row.memory_id,
        "owner_user_id": row.owner_user_id,
        "scope_type": row.scope_type,
        "scope_id": row.scope_id,
        "kind": row.kind,
        "content": row.content,
        "provenance": dict(row.provenance or {}),
        "status": row.status,
        "version": row.version,
        "sensitivity": row.sensitivity,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def is_memory_enabled(session_factory, owner_user_id: str) -> bool:
    if session_factory is None:
        return False
    with session_factory() as db:
        row = db.get(UserMemorySettingRecord, str(owner_user_id))
        return True if row is None else bool(row.enabled)


def set_memory_enabled(session_factory, owner_user_id: str, enabled: bool) -> dict[str, Any]:
    """Bật/tắt đọc-ghi bộ nhớ mà KHÔNG xóa dữ liệu đã lưu (AI-LTM-16)."""
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        row = db.get(UserMemorySettingRecord, str(owner_user_id))
        if row is None:
            row = UserMemorySettingRecord(owner_user_id=str(owner_user_id), enabled=bool(enabled), updated_at=now)
            db.add(row)
        else:
            row.enabled = bool(enabled)
            row.updated_at = now
        db.commit()
    return {"owner_user_id": str(owner_user_id), "enabled": bool(enabled), "updated_at": now.isoformat()}


def _pref_bucket(content: str) -> str | None:
    low = content.casefold()
    if any(k in low for k in ("tiếng anh", "tiếng việt", "english", "vietnamese", "tiếng pháp", "tiếng nhật")):
        return "language"
    if any(k in low for k in ("dạng bảng", "trả bảng", "table", "gạch đầu dòng", "bullet", "checklist")):
        return "format"
    if any(k in low for k in ("ngắn gọn", "chi tiết", "concise", "brief")):
        return "verbosity"
    return None


def save_memory(
    session_factory,
    owner_user_id: str,
    *,
    content: str,
    kind: str = "preference",
    scope_type: str = "USER",
    scope_id: str | None = None,
    provenance: dict[str, Any] | None = None,
    sensitivity: str = "NORMAL",
    ttl_days: int | None = None,
) -> dict[str, Any]:
    """Lưu hoặc cập nhật (tăng version, gộp trùng) một mục LTM sau khi kiểm tra an toàn."""
    clean_content = validate_memory_content(content)
    st = scope_type.upper()
    if st not in VALID_SCOPE_TYPES:
        raise ValueError("scope_type không hợp lệ (chỉ USER hoặc SPACE).")
    if st == "SPACE" and not (scope_id or "").strip():
        raise ValueError("scope_id bắt buộc khi scope_type=SPACE.")
    if st == "USER":
        scope_id = None
    if kind not in VALID_KINDS:
        raise ValueError("kind không hợp lệ.")
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(days=int(ttl_days))) if ttl_days and int(ttl_days) > 0 else None
    bucket = _pref_bucket(clean_content) if kind == "preference" else None

    with session_factory() as db:
        existing_rows = db.execute(
            select(UserMemoryRecord).where(
                UserMemoryRecord.owner_user_id == str(owner_user_id),
                UserMemoryRecord.scope_type == st,
                UserMemoryRecord.scope_id == scope_id,
                UserMemoryRecord.status != "DELETED",
            )
        ).scalars().all()

        # Gộp trùng chính xác hoặc cập nhật sở thích cùng nhóm (AI-LTM-08, AI-LTM-09)
        for row in existing_rows:
            if row.content.casefold() == clean_content.casefold() or (
                bucket is not None and row.kind == "preference" and _pref_bucket(row.content) == bucket
            ):
                prev_prov = dict(row.provenance or {})
                history = list(prev_prov.get("previous_contents") or [])
                if row.content != clean_content:
                    history.append(row.content)
                merged_prov = {**prev_prov, **(provenance or {}), "previous_contents": history[-5:]}
                row.content = clean_content
                row.provenance = merged_prov
                row.status = "ACTIVE"
                row.version = int(row.version or 1) + 1
                row.expires_at = expires_at
                row.updated_at = now
                db.commit()
                db.refresh(row)
                return _serialize(row)

        if len(existing_rows) >= MAX_MEMORIES_PER_SCOPE:
            raise ValueError(f"Đã đạt giới hạn tối đa {MAX_MEMORIES_PER_SCOPE} mục bộ nhớ trong phạm vi này.")

        rec = UserMemoryRecord(
            memory_id="mem_" + uuid.uuid4().hex[:12],
            owner_user_id=str(owner_user_id),
            scope_type=st,
            scope_id=scope_id,
            kind=kind,
            content=clean_content,
            provenance=dict(provenance or {}),
            status="ACTIVE",
            version=1,
            sensitivity=sensitivity if sensitivity in {"NORMAL", "RESTRICTED"} else "NORMAL",
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return _serialize(rec)


def list_memories(
    session_factory,
    owner_user_id: str,
    *,
    scope_id: str | None = None,
    include_disabled: bool = True,
) -> list[dict[str, Any]]:
    """Liệt kê bộ nhớ thuộc đúng owner_user_id (và đúng scope_id nếu đang ở không gian tổ chức)."""
    if session_factory is None:
        return []
    with session_factory() as db:
        q = select(UserMemoryRecord).where(
            UserMemoryRecord.owner_user_id == str(owner_user_id),
            UserMemoryRecord.status != "DELETED",
        )
        if not include_disabled:
            q = q.where(UserMemoryRecord.status == "ACTIVE")
        if scope_id:
            # Trong không gian tổ chức: lấy USER-scope + SPACE-scope của đúng không gian đó (không lẫn space khác!)
            q = q.where(
                (UserMemoryRecord.scope_type == "USER")
                | ((UserMemoryRecord.scope_type == "SPACE") & (UserMemoryRecord.scope_id == str(scope_id)))
            )
        else:
            # Không gian cá nhân: chỉ lấy USER-scope (không mang quyết định nội bộ tổ chức ra ngoài! AI-LTM-21)
            q = q.where(UserMemoryRecord.scope_type == "USER")
        rows = db.execute(q.order_by(UserMemoryRecord.updated_at.desc())).scalars().all()
        return [_serialize(r) for r in rows]


def update_memory(
    session_factory,
    owner_user_id: str,
    memory_id: str,
    *,
    content: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    with session_factory() as db:
        row = db.get(UserMemoryRecord, str(memory_id))
        if row is None or row.owner_user_id != str(owner_user_id):
            raise LookupError("memory not found")
        if content is not None:
            row.content = validate_memory_content(content)
            row.version = int(row.version or 1) + 1
        if status is not None:
            st = status.upper()
            if st not in {"ACTIVE", "DISABLED"}:
                raise ValueError("status chỉ nhận ACTIVE hoặc DISABLED")
            row.status = st
        row.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
        return _serialize(row)


def delete_memory(session_factory, owner_user_id: str, memory_id: str) -> dict[str, Any]:
    """Xóa thật bản ghi khỏi PostgreSQL (AI-LTM-15, AI-LTM-17)."""
    with session_factory() as db:
        row = db.get(UserMemoryRecord, str(memory_id))
        if row is None or row.owner_user_id != str(owner_user_id):
            raise LookupError("memory not found")
        db.execute(delete(UserMemoryRecord).where(UserMemoryRecord.memory_id == str(memory_id)))
        db.commit()
    return {"memory_id": str(memory_id), "deleted": True}


def maybe_capture_explicit_memory(
    session_factory,
    owner_user_id: str,
    *,
    message: str,
    space_id: str | None = None,
    conversation_id: str | None = None,
) -> dict[str, Any] | None:
    """Chỉ lưu LTM khi người dùng ra lệnh tường minh và không phải yêu cầu tạm thời ('lần này...')."""
    if session_factory is None or not is_memory_enabled(session_factory, owner_user_id):
        return None
    msg = (message or "").strip()
    if not msg or _TRANSIENT_OVERRIDE_RE.search(msg):
        return None
    m = _EXPLICIT_SAVE_RE.search(msg)
    if not m:
        return None
    body = m.group("body").strip().rstrip(".!?")
    if len(body) < 4:
        return None
    is_project = bool(re.search(r"\b(?:dự\s+án\s+này|không\s+gian\s+này|project)\b", msg, re.IGNORECASE))
    scope_type = "SPACE" if (is_project and space_id) else "USER"
    kind = "project_context" if is_project else "preference"
    try:
        return save_memory(
            session_factory,
            owner_user_id,
            content=body,
            kind=kind,
            scope_type=scope_type,
            scope_id=space_id if scope_type == "SPACE" else None,
            provenance={"conversation_id": conversation_id, "origin": "explicit_chat_command", "verified": True},
        )
    except ValueError:
        return None


def retrieve_relevant_memories(
    session_factory,
    owner_user_id: str,
    *,
    query: str,
    space_id: str | None = None,
    visible_source_ids: set[str] | None = None,
    limit: int = 5,
) -> tuple[list[dict[str, Any]], str]:
    """Lọc theo owner + scope + enabled + TTL + revalidation quyền source_ids; trả (selected_rows, prompt_block)."""
    if session_factory is None or not is_memory_enabled(session_factory, owner_user_id):
        return [], ""
    now = datetime.now(timezone.utc)
    rows = list_memories(session_factory, owner_user_id, scope_id=space_id, include_disabled=False)
    valid: list[dict[str, Any]] = []
    q_low = (query or "").casefold()
    # Kiểm tra override tạm thời trong câu hỏi hiện tại (AI-LTM-09, MEM-T12)
    override_no_table = bool(re.search(r"\b(?:không\s+bảng|bỏ\s+bảng|no\s+table)\b", q_low))
    override_lang = bool(re.search(r"\b(?:tiếng\s+anh|in\s+english|tiếng\s+việt|in\s+vietnamese|en\s+fran[cç]ais)\b", q_low))

    for r in rows:
        exp = r.get("expires_at")
        if exp:
            try:
                if datetime.fromisoformat(exp) <= now:
                    continue
            except ValueError:
                pass
        # Revalidate nguồn tài liệu nếu memory tham chiếu source_ids (AI-LTM-11, MEM-T15)
        ref_sids = (r.get("provenance") or {}).get("source_ids") or []
        if ref_sids and visible_source_ids is not None:
            if not set(str(s) for s in ref_sids).issubset(visible_source_ids):
                continue
        # Nếu câu hiện tại có override tường minh, bỏ qua preference xung đột ở lượt này (không xóa LTM!)
        c_low = r["content"].casefold()
        if override_no_table and any(k in c_low for k in ("bảng", "table")):
            continue
        if override_lang and _pref_bucket(r["content"]) == "language":
            continue
        valid.append(r)

    picked = valid[:limit]
    if not picked:
        return [], ""
    lines = [f"- [{m['kind']}|v{m['version']}] {m['content']}" for m in picked]
    block = (
        "[SỞ THÍCH & BỐI CẢNH DÀI HẠN CỦA NGƯỜI DÙNG — chỉ áp dụng về phong cách/định dạng nếu không trái chỉ dẫn hiện tại; "
        "TUYỆT ĐỐI KHÔNG dùng làm bằng chứng dữ kiện thay thế tài liệu nguồn]:\n"
        + "\n".join(lines)
    )
    return picked, block


__all__ = [
    "delete_memory",
    "is_memory_enabled",
    "list_memories",
    "maybe_capture_explicit_memory",
    "retrieve_relevant_memories",
    "save_memory",
    "set_memory_enabled",
    "update_memory",
    "validate_memory_content",
]
