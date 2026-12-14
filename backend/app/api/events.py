"""Kênh báo tức thì (14/12): có thay đổi liên quan tới người dùng nào thì báo cho các cửa sổ đang mở của người đó.

Tín hiệu chỉ là "có thay đổi", không kèm tên hay nội dung: giao diện tự tải lại qua các API đã kiểm quyền,
nên kênh này không quyết định ai được xem gì. Nghe ngay ở tầng phiên CSDL để không route nào quên báo.
shortcut: danh sách người nghe nằm trong một tiến trình; chạy nhiều worker thì chuyển sang LISTEN/NOTIFY của PostgreSQL.
"""
from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import Callable, Iterable

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import event, select

from app.storage.postgres.models import (
    KnowledgeSourceRecord,
    NotificationRecord,
    OrgDepartmentRecord,
    OrgInviteRecord,
    OrgMemberRecord,
    OrgRequestRecord,
    OrgSourceShareRecord,
    OrgSpaceRecord,
)

PING_S = 15.0
_KEY = "changed_users"
_SPACE_ROWS = (OrgSpaceRecord, OrgDepartmentRecord, OrgMemberRecord, OrgInviteRecord, OrgRequestRecord, KnowledgeSourceRecord)


class ChangeHub:
    def __init__(self) -> None:
        self._subs: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = {}
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return bool(self._subs)

    def subscribe(self, user_id: str) -> tuple[asyncio.Event, Callable[[], None]]:
        item = (asyncio.get_running_loop(), asyncio.Event())
        with self._lock:
            self._subs.setdefault(user_id, set()).add(item)

        def close() -> None:
            with self._lock:
                left = self._subs.get(user_id, set())
                left.discard(item)
                if not left:
                    self._subs.pop(user_id, None)
        return item[1], close

    def publish(self, user_ids: Iterable[str]) -> None:
        """Gọi được từ mọi luồng; nhiều thay đổi dồn dập gộp thành một tín hiệu."""
        with self._lock:
            items = [item for uid in set(user_ids) for item in self._subs.get(uid, ())]
        for loop, flag in items:
            try:
                loop.call_soon_threadsafe(flag.set)
            except RuntimeError:  # vòng lặp đã đóng (đang tắt máy chủ)
                pass


hub = ChangeHub()


def touch(db, user_ids: Iterable[str] = (), space_id: str | None = None) -> None:
    """Đánh dấu người cần báo khi db commit. Chỉ cần gọi tay sau câu DELETE/UPDATE chạy thẳng; đối tượng ORM được nghe tự động."""
    if not hub.active:
        return
    changed = db.info.setdefault(_KEY, set())
    changed.update(uid for uid in user_ids if uid)
    if space_id:
        changed.update(db.connection().execute(select(OrgMemberRecord.user_id).where(
            OrgMemberRecord.space_id == space_id, OrgMemberRecord.status == "ACTIVE")).scalars())


def _after_flush(db, _context) -> None:
    if not hub.active:
        return
    users, spaces, shared = set(), set(), set()
    for row in [*db.new, *db.deleted, *(r for r in db.dirty if db.is_modified(r))]:
        if isinstance(row, NotificationRecord):
            if row in db.new:  # đánh dấu đã đọc thì không báo lại
                users.add(row.user_id)
        elif isinstance(row, OrgSourceShareRecord):
            shared.add(row.source_id)
        elif isinstance(row, _SPACE_ROWS):
            spaces.add(row.space_id)
            # người vừa bị gỡ, vừa xin vào, được mời, hoặc chủ của tài liệu cá nhân không nằm trong danh sách thành viên
            users.update(getattr(row, name, None) for name in ("user_id", "invitee_user_id", "owner_user_id"))
    if shared:
        spaces.update(db.connection().execute(select(KnowledgeSourceRecord.space_id).where(
            KnowledgeSourceRecord.source_id.in_(shared))).scalars())
    touch(db, users)
    for space_id in spaces - {None}:
        touch(db, space_id=space_id)


def _after_commit(db) -> None:
    changed = db.info.pop(_KEY, None)
    if changed:
        hub.publish(changed)


def install(session_factory) -> None:
    event.listen(session_factory, "after_flush", _after_flush)
    event.listen(session_factory, "after_commit", _after_commit)
    event.listen(session_factory, "after_rollback", lambda db: db.info.pop(_KEY, None))


async def signals(user_id: str, still_valid: Callable[[], bool]):
    """Dòng sự kiện của một cửa sổ. Không giữ kết nối CSDL; cứ 4 nhịp (~1 phút) kiểm lại phiên đăng nhập."""
    flag, close = hub.subscribe(user_id)
    try:
        yield ": ok\n\n"
        idle = 0
        while True:
            try:
                await asyncio.wait_for(flag.wait(), timeout=PING_S)
            except asyncio.TimeoutError:
                idle += 1
                if idle % 4 == 0 and not await run_in_threadpool(still_valid):
                    return
                yield ": ping\n\n"
                continue
            flag.clear()
            yield "event: change\ndata: 1\n\n"
    finally:
        close()


def build_router(*, current_user: Callable[[Request], dict]) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["events"])

    @router.get("/events")
    async def events(request: Request) -> Response:
        user_id = str((await run_in_threadpool(current_user, request))["user_id"])
        if os.getenv("REALTIME_EVENTS", "1").strip() == "0":
            return Response(status_code=204)  # công tắc tắt: giao diện quay về hỏi lại theo giờ

        def still_valid() -> bool:
            try:
                return str(current_user(request)["user_id"]) == user_id
            except HTTPException:
                return False
        return StreamingResponse(signals(user_id, still_valid), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return router
