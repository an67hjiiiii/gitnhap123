"""Giới hạn tần suất trong bộ nhớ, có trần số khóa (29/11, WEB-AUTH-15 / WEB-SEC-04).

Dùng cho một tiến trình backend (cách triển khai hiện tại). Nhiều tiến trình hoặc nhiều máy cần kho dùng chung (Redis…).
shortcut: bộ nhớ một tiến trình, khởi động lại là đếm lại từ 0; nâng cấp khi chạy nhiều worker.
"""
from __future__ import annotations

import threading
import time
from fastapi import HTTPException


class SlidingLimiter:
    def __init__(self, limit: int, window_s: int, *, max_keys: int = 10_000, message: str = "Bạn thao tác quá nhanh. Vui lòng thử lại sau."):
        self.limit, self.window_s, self.max_keys, self.message = limit, window_s, max_keys, message
        self._hits: dict[object, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: object, now: float) -> list[float]:
        return [t for t in self._hits.get(key, []) if now - t < self.window_s]

    def _prune(self, now: float) -> None:
        # trần bộ nhớ: bỏ khóa đã hết hạn, còn quá trần thì bỏ khóa cũ nhất (đổi tên đăng nhập liên tục không làm phình bộ nhớ)
        for k in [k for k, v in self._hits.items() if not v or now - v[-1] >= self.window_s]:
            del self._hits[k]
        if len(self._hits) > self.max_keys:
            for k, _ in sorted(self._hits.items(), key=lambda kv: kv[1][-1])[: len(self._hits) - self.max_keys]:
                del self._hits[k]

    def check(self, key: object) -> None:
        """Ném 429 nếu khóa đã chạm giới hạn trong cửa sổ thời gian."""
        now = time.monotonic()
        with self._lock:
            recent = self._recent(key, now)
            if recent:
                self._hits[key] = recent
            else:
                self._hits.pop(key, None)
            if self.limit and len(recent) >= self.limit:  # 0 = tắt
                retry = max(1, int(self.window_s - (now - recent[0])))
                raise HTTPException(429, self.message, headers={"Retry-After": str(retry)})

    def hit(self, key: object) -> None:
        now = time.monotonic()
        with self._lock:
            recent = self._recent(key, now)
            recent.append(now)
            self._hits[key] = recent
            if len(self._hits) > self.max_keys:
                self._prune(now)

    def take(self, key: object) -> None:
        """check + hit: dùng cho thao tác bị giới hạn mỗi lần gọi (đăng ký, nhập mã)."""
        self.check(key)
        self.hit(key)

    def clear(self, key: object | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

    def __len__(self) -> int:
        return len(self._hits)
