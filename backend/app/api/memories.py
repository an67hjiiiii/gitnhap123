"""API quản lý Bộ nhớ dài hạn (V1.1 Mục 31: AI-LTM-01..24): xem, thêm, sửa, bật/tắt, xóa thật."""
from __future__ import annotations

from typing import Callable, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.research.long_term_memory import (
    delete_memory,
    is_memory_enabled,
    list_memories,
    save_memory,
    set_memory_enabled,
    update_memory,
    resolve_memory_scope,
)


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=3, max_length=500)
    kind: Literal["preference", "project_context", "decision", "milestone"] = "preference"
    scope_type: Literal["USER", "SPACE"] = "USER"
    ttl_days: int | None = Field(default=None, ge=1, le=3650)
    source_ids: list[str] | None = None


class MemoryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str | None = Field(default=None, min_length=3, max_length=500)
    status: Literal["ACTIVE", "DISABLED"] | None = None


class MemorySettingsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


def build_router(*, current_user: Callable, session_factory: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/memories", tags=["memories"])

    def _factory():
        f = session_factory()
        if f is None:
            raise HTTPException(503, "Bộ nhớ dài hạn yêu cầu APP_STORAGE_BACKEND=postgres.")
        return f

    def _scope(request, user, f):
        try:
            return resolve_memory_scope(f, str(user["user_id"]), space_id=user.get("space_id"),
                                        workspace_id=request.query_params.get("workspace_id"))
        except LookupError as exc:
            raise HTTPException(404, "Không tìm thấy dự án.") from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    def _visible(request, user, f, memory_id):
        scope_id, _ = _scope(request, user, f)
        if not any(item["memory_id"] == memory_id for item in list_memories(f, str(user["user_id"]), scope_id=scope_id)):
            raise HTTPException(404, "Không tìm thấy ghi nhớ trong phạm vi này.")

    @router.get("")
    def api_list_memories(request: Request):
        user = current_user(request)
        f = _factory()
        uid = str(user["user_id"])
        space_id, scope_name = _scope(request, user, f)
        return {
            "enabled": is_memory_enabled(f, uid),
            "scope_id": space_id,
            "scope_name": scope_name,
            "items": list_memories(f, uid, scope_id=space_id, include_disabled=True),
        }

    @router.post("")
    def api_create_memory(body: MemoryCreate, request: Request):
        user = current_user(request)
        f = _factory()
        uid = str(user["user_id"])
        space_id, _ = _scope(request, user, f)
        if body.kind != "preference" and body.scope_type != "SPACE":
            raise HTTPException(400, "Bối cảnh, quyết định và mốc công việc cần lưu trong dự án hiện tại.")
        if body.scope_type == "SPACE" and not space_id:
            raise HTTPException(400, "Hãy mở dự án hoặc không gian tổ chức cần ghi nhớ.")
        prov = {"origin": "user_manual", "verified": True}
        if body.source_ids:
            prov["source_ids"] = list(body.source_ids)
        try:
            return save_memory(
                f,
                uid,
                content=body.content,
                kind=body.kind,
                scope_type=body.scope_type,
                scope_id=space_id if body.scope_type == "SPACE" else None,
                provenance=prov,
                ttl_days=body.ttl_days,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.patch("/{memory_id}")
    def api_patch_memory(memory_id: str, body: MemoryPatch, request: Request):
        user = current_user(request)
        f = _factory()
        _visible(request, user, f, memory_id)
        try:
            return update_memory(f, str(user["user_id"]), memory_id, content=body.content, status=body.status)
        except LookupError as exc:
            raise HTTPException(404, "memory not found") from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.delete("/{memory_id}")
    def api_delete_memory(memory_id: str, request: Request):
        user = current_user(request)
        f = _factory()
        _visible(request, user, f, memory_id)
        try:
            return delete_memory(f, str(user["user_id"]), memory_id)
        except LookupError as exc:
            raise HTTPException(404, "memory not found") from exc

    @router.get("/settings")
    def api_get_settings(request: Request):
        user = current_user(request)
        f = _factory()
        return {"enabled": is_memory_enabled(f, str(user["user_id"]))}

    @router.put("/settings")
    def api_put_settings(body: MemorySettingsBody, request: Request):
        user = current_user(request)
        f = _factory()
        return set_memory_enabled(f, str(user["user_id"]), body.enabled)

    return router
