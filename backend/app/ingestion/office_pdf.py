"""Word, Excel → PDF bằng LibreOffice để xem đúng trang (30/11). Máy không có LibreOffice thì bỏ qua: vẫn đọc chữ như trước.

Tệp người dùng là dữ liệu lạ. Trước khi chuyển: bỏ liên kết ra ngoài (ảnh, mẫu, OLE từ mạng), macro, công thức và trường tự động;
tiến trình chạy ở hồ sơ tạm riêng, không có biến môi trường của ứng dụng (không lộ mật khẩu CSDL), chặn mạng qua proxy, có giới hạn giờ.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path
from threading import Lock, Thread

from app.ingestion.documents import MAX_OFFICE_UNZIPPED_BYTES, MAX_OFFICE_ZIP_ENTRIES

log = logging.getLogger(__name__)
TIMEOUT = 90
OFFICE = frozenset({".docx", ".xlsx"})
_WINDOWS = (Path(r"C:\Program Files\LibreOffice\program\soffice.exe"), Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"))
_one_at_a_time = Lock()
_queued: set[str] = set()
_queue_lock = Lock()

_EXTERNAL = re.compile(rb"<Relationship\b(?=[^>]*\bTargetMode\s*=\s*[\"']External[\"'])(?![^>]*/hyperlink[\"'])[^>]*/>", re.I)
_FORMULA = re.compile(rb"<f\b[^>]*/>|<f\b[^>]*>.*?</f>", re.S)
_FIELD = re.compile(rb"\b(DDEAUTO|DDE|INCLUDEPICTURE|INCLUDETEXT|IMPORT|LINK)\b")
_DROP = re.compile(r"vbaProject|vbaData|/activeX/|/embeddings/|/externalLinks/|/ctrlProps/|connections\.xml$|/queryTables/", re.I)


def soffice() -> str | None:
    explicit = os.getenv("SOFFICE_CMD", "").strip()
    if explicit:
        return explicit if Path(explicit).is_file() else None
    return shutil.which("soffice") or next((str(p) for p in _WINDOWS if p.is_file()), None)


def clean_office(data: bytes) -> bytes:
    """Bản sao an toàn của tệp .docx/.xlsx: chỉ còn nội dung hiển thị."""
    out = BytesIO()
    total = 0
    with zipfile.ZipFile(BytesIO(data)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        entries = src.infolist()
        if len(entries) > MAX_OFFICE_ZIP_ENTRIES:
            raise ValueError("too many entries")
        for info in entries:
            name = info.filename
            if info.is_dir() or _DROP.search(name) or name.startswith("/") or ".." in Path(name).parts:
                continue
            with src.open(info) as stream:
                body = stream.read(MAX_OFFICE_UNZIPPED_BYTES - total + 1)
            total += len(body)
            if total > MAX_OFFICE_UNZIPPED_BYTES:
                raise ValueError("unzipped size limit")
            low = name.lower()
            if low.endswith(".rels"):
                body = _EXTERNAL.sub(b"", body)
            elif re.match(r"xl/worksheets/[^/]+\.xml$", low):
                body = _FORMULA.sub(b"", body)  # giữ giá trị đã tính, bỏ công thức (WEBSERVICE, DDE…)
            elif re.match(r"word/[^/]+\.xml$", low):
                body = re.sub(rb"(<w:instrText\b[^>]*>)(.*?)(</w:instrText>)", lambda m: m[1] + _FIELD.sub(b"", m[2]) + m[3], body, flags=re.S)
                body = re.sub(rb"(w:instr\s*=\s*\")([^\"]*)(\")", lambda m: m[1] + _FIELD.sub(b"", m[2]) + m[3], body)
            dst.writestr(name, body)
    return out.getvalue()


def _env(home: str) -> dict[str, str]:
    keep = ("PATH", "SYSTEMROOT", "WINDIR", "PROGRAMFILES", "COMSPEC", "PATHEXT", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    blocked = "http://127.0.0.1:9"
    return {**env, "HOME": home, "USERPROFILE": home, "APPDATA": home, "LOCALAPPDATA": home, "TEMP": home, "TMP": home, "TMPDIR": home,
            "http_proxy": blocked, "https_proxy": blocked, "HTTP_PROXY": blocked, "HTTPS_PROXY": blocked, "SAL_USE_VCLPLUGIN": "svp"}


def to_pdf(data: bytes, suffix: str) -> bytes:
    cmd = soffice()
    if not cmd or suffix not in OFFICE:
        raise RuntimeError("OFFICE_VIEW_UNAVAILABLE")
    safe = clean_office(data)
    # mỗi trang tính là một trang, khỏi bị cắt ngang cột
    target = "pdf:writer_pdf_Export" if suffix == ".docx" else 'pdf:calc_pdf_Export:{"SinglePageSheets":{"type":"boolean","value":"true"}}'
    with _one_at_a_time, tempfile.TemporaryDirectory(prefix="oq-office-", ignore_cleanup_errors=True) as tmp:
        src = Path(tmp) / f"in{suffix}"
        src.write_bytes(safe)
        profile = (Path(tmp) / "profile").as_uri()
        proc = subprocess.Popen([cmd, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--nolockcheck", "--nodefault", "--nofirststartwizard",
                                 "--convert-to", target, "--outdir", tmp, str(src)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                env=_env(tmp), cwd=tmp, start_new_session=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            proc.wait(TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            _kill(proc)
            raise RuntimeError("OFFICE_VIEW_TIMEOUT") from exc
        out = Path(tmp) / "in.pdf"
        if proc.returncode != 0 or not out.is_file():
            raise RuntimeError(f"OFFICE_VIEW_FAILED ({proc.returncode})")
        return out.read_bytes()


def _kill(proc: subprocess.Popen) -> None:
    """soffice là tiến trình cha mỏng: phải tắt cả nhóm tiến trình."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=15)
        else:
            os.killpg(proc.pid, 9)
    except (OSError, subprocess.TimeoutExpired):
        proc.kill()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        log.warning("Không tắt được LibreOffice (pid %s)", proc.pid)


def page_texts(pdf: bytes) -> list[str]:
    from pypdf import PdfReader
    return [page.extract_text() or "" for page in PdfReader(BytesIO(pdf), strict=False).pages]


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).casefold()


def match_pages(chunks: list[str], pages: list[str]) -> list[int]:
    """Trang chứa phần đầu của từng đoạn. Không thấy thì theo trang của đoạn trước (đoạn luôn đi theo thứ tự văn bản)."""
    flat = [_letters(p) for p in pages]
    out: list[int] = []
    for text in chunks:
        last = out[-1] if out else 1
        key = _letters(text)
        found = None
        for start in (0, len(key) // 4, len(key) // 2):
            probe = key[start:start + 36]
            if len(probe) < 12:
                continue
            found = next((n for n in range(last, len(flat) + 1) if probe in flat[n - 1]), None) or next((n for n in range(1, last) if probe in flat[n - 1]), None)
            if found:
                break
        out.append(found or last)
    return out


def schedule(source_id: str, work) -> None:
    """Chạy ở luồng nền, mỗi tài liệu một lần: tải tệp lên không phải chờ chuyển trang."""
    with _queue_lock:
        if source_id in _queued:
            return
        _queued.add(source_id)

    def run() -> None:
        try:
            work()
        except Exception:
            log.warning("Không chuyển được %s thành trang", source_id, exc_info=True)
        finally:
            with _queue_lock:
                _queued.discard(source_id)

    Thread(target=run, name=f"office-{source_id}", daemon=True).start()
