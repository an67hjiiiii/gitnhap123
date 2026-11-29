"""Tệp gốc của tài liệu, để xem đúng trang và tải lại. Lưu trên đĩa cạnh chỉ mục vector; CSDL không đổi.

Quyền xem do nơi gọi kiểm tra (app.core.access). Mã tài liệu được kiểm tra dạng trước khi ghép đường dẫn.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from collections.abc import Iterable
from pathlib import Path

log = logging.getLogger(__name__)
_ID = re.compile(r"^src_[0-9a-f]{16}$")
ALLOWED = frozenset({".pdf", ".docx", ".xlsx", ".csv", ".md", ".markdown", ".txt", ".sql", ".png", ".jpg", ".jpeg", ".tif", ".tiff"})


def root() -> Path:
    explicit = os.getenv("SOURCE_FILES_DIR", "").strip()
    if explicit:
        return Path(explicit)
    index = os.getenv("VECTOR_INDEX_PATH", "").strip()
    if index and Path(index).is_absolute():
        return Path(index).parent / "files"
    return Path(os.getenv("APP_DATA_DIR") or Path(__file__).resolve().parents[2] / "data") / "files"


def _dir(source_id: str) -> Path:
    if not _ID.match(str(source_id)):
        raise ValueError("source_id is invalid")
    return root() / source_id[4:6] / source_id


def save(source_id: str, source_name: str, data: bytes) -> bool:
    """Ghi tệp gốc. Lỗi đĩa không làm hỏng việc nạp: tài liệu vẫn dùng được, chỉ không xem được trang."""
    suffix = Path(str(source_name)).suffix.lower()
    if suffix not in ALLOWED or not data:
        return False
    try:
        folder = _dir(source_id)
        folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        for old in folder.iterdir():
            if old.name != Path(tmp).name:
                old.unlink(missing_ok=True)  # bản cũ và ảnh bìa của nó
        os.replace(tmp, folder / f"original{suffix}")
        return True
    except (OSError, ValueError):
        log.warning("Không lưu được tệp gốc của %s", source_id, exc_info=True)
        return False


def find(source_id: str) -> Path | None:
    try:
        return next((p for p in _dir(source_id).glob("original.*") if p.suffix in ALLOWED), None)
    except (OSError, ValueError):
        return None


def cover_path(source_id: str) -> Path:
    return _dir(source_id) / "cover.png"


def view(source_id: str) -> Path | None:
    """Bản PDF để xem trang: chính tệp PDF, hoặc bản chuyển từ Word/Excel."""
    path = find(source_id)
    if path is None or path.suffix == ".pdf":
        return path
    made = path.parent / "view.pdf"
    return made if made.is_file() else None


def view_info(source_id: str) -> dict:
    """{"pages": n, "of": [...]} của bản chuyển; {"failed": ...} nếu đã thử và không chuyển được."""
    try:
        return json.loads((_dir(source_id) / "view.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def make_view(source_id: str, chunks: list[str]) -> None:
    """Chuyển Word/Excel thành PDF và ghi trang của từng đoạn. Không chuyển được thì ghi lại để khỏi thử mãi."""
    from app.ingestion import office_pdf
    path = find(source_id)
    if path is None or path.suffix not in office_pdf.OFFICE:
        return
    folder = path.parent
    stamp = path.stat().st_mtime_ns
    try:
        pdf = office_pdf.to_pdf(path.read_bytes(), path.suffix)
        pages = office_pdf.page_texts(pdf)
        if not pages:
            raise RuntimeError("no pages")
        info = {"pages": len(pages), "of": office_pdf.match_pages(chunks, pages)}
    except Exception as exc:
        log.warning("Không chuyển được %s thành trang: %s", source_id, exc)
        pdf, info = None, {"failed": type(exc).__name__}
    try:
        if not path.is_file() or path.stat().st_mtime_ns != stamp:  # bị xóa hoặc thay trong lúc chuyển
            return
        if pdf:
            _write(folder / "view.pdf", pdf)
        _write(folder / "view.json", json.dumps(info).encode())
    except OSError:
        log.warning("Không ghi được bản xem của %s", source_id, exc_info=True)


def remove(source_ids: Iterable[str]) -> None:
    for source_id in source_ids:
        try:
            folder = _dir(source_id)
            if folder.is_dir():
                for item in folder.iterdir():
                    item.unlink(missing_ok=True)
                folder.rmdir()
        except (OSError, ValueError):
            log.warning("Không xóa được tệp gốc của %s", source_id, exc_info=True)
