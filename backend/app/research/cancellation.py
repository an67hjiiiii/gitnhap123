"""Cơ chế hủy lượt chạy an toàn, có kiểm tra quyền sở hữu và phân biệt cancel_requested vs cancel_confirmed (AI-REL-03, AI-JOB-15..16)."""
from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timezone


class RunCancelledError(RuntimeError):
    """Ném ra khi người dùng yêu cầu hủy lượt chạy đang thực thi."""


class CancelToken:
    def __init__(self, run_id: str, owner_user_id: str | None = None):
        self.run_id = run_id
        self.owner_user_id = owner_user_id
        self.requested = False
        self.confirmed = False
        self.requested_at: str | None = None
        self._event = asyncio.Event()

    def request(self) -> None:
        if not self.requested:
            self.requested = True
            self.requested_at = datetime.now(timezone.utc).isoformat()
            self._event.set()

    def confirm(self) -> None:
        self.confirmed = True

    @property
    def is_cancelled(self) -> bool:
        return self.requested

    def check(self) -> None:
        if self.requested:
            raise RunCancelledError(f"Run {self.run_id} cancelled by user")


_LOCK = threading.Lock()
_ACTIVE: dict[str, CancelToken] = {}


def register_run(run_id: str, owner_user_id: str | None = None) -> CancelToken:
    token = CancelToken(run_id=run_id, owner_user_id=owner_user_id)
    with _LOCK:
        _ACTIVE[run_id] = token
    return token


def unregister_run(run_id: str) -> None:
    with _LOCK:
        _ACTIVE.pop(run_id, None)


def get_active_token(run_id: str) -> CancelToken | None:
    with _LOCK:
        return _ACTIVE.get(run_id)


def request_cancel(run_id: str, owner_user_id: str | None, *, is_admin: bool = False) -> dict:
    """Đánh dấu yêu cầu hủy cho run đang chạy; kiểm tra quyền sở hữu và an toàn khi gọi đồng thời."""
    with _LOCK:
        token = _ACTIVE.get(run_id)
        if token is None:
            raise LookupError("run not active")
        if not is_admin and token.owner_user_id is not None and str(token.owner_user_id) != str(owner_user_id or ""):
            raise PermissionError("forbidden")
        token.request()
        return {
            "run_id": run_id,
            "cancel_requested": True,
            "cancel_confirmed": token.confirmed,
            "requested_at": token.requested_at,
            "status": "CANCELLED" if token.confirmed else "CANCEL_REQUESTED",
        }


__all__ = [
    "CancelToken",
    "RunCancelledError",
    "get_active_token",
    "register_run",
    "request_cancel",
    "unregister_run",
]
