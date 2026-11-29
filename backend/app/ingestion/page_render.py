"""Ảnh của một trang PDF. Mỗi lần dựng là một tiến trình riêng có giới hạn giờ, tối đa hai tiến trình cùng lúc."""
from __future__ import annotations

import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

COVER_WIDTH = 480
PAGE_WIDTH = 1400
TIMEOUT = 25
_WORKER = Path(__file__).with_name("page_render_worker.py")
_slots = BoundedSemaphore(2)
# tiến trình dựng trang không cần và không được thấy mật khẩu CSDL, khóa của ứng dụng
_ENV = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL") if k in os.environ}


class RenderError(RuntimeError):
    pass


class PageNotFound(RenderError):
    pass


def _run(path: str, page: int, width: int) -> bytes:
    with _slots:
        try:
            # -I: không đọc biến môi trường PYTHON*, không thêm thư mục hiện tại vào đường dẫn nạp mã
            out = subprocess.run([sys.executable, "-I", str(_WORKER), path, str(page), str(width)], capture_output=True, timeout=TIMEOUT, env=_ENV,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RenderError(type(exc).__name__) from exc
    if out.returncode == 3:
        raise PageNotFound("page")
    if out.returncode != 0 or not out.stdout.startswith(b"\x89PNG"):
        raise RenderError(f"exit {out.returncode}")
    return out.stdout


@lru_cache(maxsize=24)
def _page(path: str, _stamp: int, page: int) -> bytes:
    return _run(path, page, PAGE_WIDTH)


def page_png(path: Path, page: int) -> bytes:
    return _page(str(path), path.stat().st_mtime_ns, page)


def cover_png(path: Path, cache: Path) -> bytes:
    """Ảnh bìa nhỏ, giữ trên đĩa cạnh tệp gốc (bị xóa cùng tài liệu)."""
    if cache.is_file():
        return cache.read_bytes()
    data = _run(str(path), 1, COVER_WIDTH)
    tmp = cache.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, cache)
    except OSError:
        tmp.unlink(missing_ok=True)
    return data
