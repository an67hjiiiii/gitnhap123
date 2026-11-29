"""Dịch vụ tích hợp Google Drive chính chủ qua Google Picker API + quyền không nhạy cảm `drive.file`.

Lợi ích kiến trúc:
- Chỉ cần OAuth Client ID + API Key công khai (KHÔNG cần Client Secret, KHÔNG cần thêm Gmail từng người dùng
  khi Publish ứng dụng vì `https://www.googleapis.com/auth/drive.file` là Non-sensitive scope).
- Ứng dụng chỉ tải đúng những tệp người dùng tự tay chọn trong cửa sổ Google Picker.
- Chỉ gọi duy nhất máy chủ chính thức `https://www.googleapis.com/drive/v3/files/...`, chống SSRF 100%.
- Tự chuyển đổi Google Docs -> .docx, Google Sheets -> .xlsx, Google Slides -> .pdf và giữ nguyên PDF/Office/ảnh.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

import httpx

from app.ingestion.documents import (
    DOCUMENT_INGESTION_VERSION,
    MAX_DOCUMENT_BYTES,
    SUPPORTED_DOCUMENT_EXTENSIONS,
)
from app.ingestion.remote import RemoteImportError, _sanitize_filename

_FILE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9._-]+\.apps\.googleusercontent\.com$")

GOOGLE_WORKSPACE_EXPORTS: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
    "application/vnd.google-apps.presentation": (
        "application/pdf",
        ".pdf",
    ),
}

_MIME_TO_EXT: dict[str, str] = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "text/csv": ".csv",
    "text/markdown": ".md",
    "text/plain": ".txt",
    "application/sql": ".sql",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
}


@dataclass(frozen=True)
class DriveDownloadedFile:
    file_id: str
    source_name: str
    content_type: str
    data: bytes
    provenance: dict[str, Any]


def _config_file_path(data_dir: str | Path) -> Path:
    return Path(data_dir) / "google_drive_config.json"


def load_drive_config(data_dir: str | Path) -> dict[str, Any]:
    """Đọc cấu hình Google Picker: ưu tiên biến môi trường, dự phòng tệp cấu hình do ADMIN lưu."""
    env_cid = (os.getenv("GOOGLE_DRIVE_CLIENT_ID") or "").strip()
    env_key = (os.getenv("GOOGLE_DRIVE_API_KEY") or "").strip()
    if env_cid and env_key:
        return {
            "configured": True,
            "client_id": env_cid,
            "api_key": env_key,
            "source": "env",
        }
    cfg_path = _config_file_path(data_dir)
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            cid = str(raw.get("client_id") or "").strip()
            key = str(raw.get("api_key") or "").strip()
            if cid and key:
                return {
                    "configured": True,
                    "client_id": cid,
                    "api_key": key,
                    "source": "admin_ui",
                    "updated_at": raw.get("updated_at"),
                }
        except Exception:
            pass
    return {"configured": False, "client_id": "", "api_key": "", "source": "none"}


def validate_drive_config(client_id: str, api_key: str) -> tuple[str, str]:
    cid = (client_id or "").strip()
    key = (api_key or "").strip()
    if not cid or not _CLIENT_ID_RE.match(cid):
        raise ValueError("Google Client ID không hợp lệ (phải có dạng '...apps.googleusercontent.com').")
    if not key or len(key) < 20 or any(ch.isspace() for ch in key):
        raise ValueError("Google API Key không hợp lệ (tối thiểu 20 ký tự, không chứa khoảng trắng).")
    return cid, key


def save_drive_config(data_dir: str | Path, *, client_id: str, api_key: str, updated_by: str) -> dict[str, Any]:
    cid, key = validate_drive_config(client_id, api_key)
    cfg_path = _config_file_path(data_dir)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "client_id": cid,
        "api_key": key,
        "updated_by": updated_by,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    cfg_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"configured": True, "client_id": cid, "api_key": key, "source": "admin_ui", "updated_at": payload["updated_at"]}


def clear_drive_config(data_dir: str | Path) -> None:
    cfg_path = _config_file_path(data_dir)
    if cfg_path.exists():
        cfg_path.unlink(missing_ok=True)


def _normalize_drive_filename(name: str, ext: str) -> str:
    safe = _sanitize_filename(name or "tai-lieu-drive")
    if ext:
        cur_ext = Path(safe).suffix.lower()
        if cur_ext != ext.lower():
            safe = f"{safe}{ext}"
    return safe


async def download_picker_file(
    access_token: str,
    file_id: str,
    *,
    fallback_name: str = "",
    fallback_mime: str = "",
    transport: httpx.AsyncBaseTransport | None = None,
) -> DriveDownloadedFile:
    """Tải 1 tệp người dùng vừa chọn từ Google Drive Picker bằng access_token ngắn hạn."""
    token = (access_token or "").strip()
    fid = (file_id or "").strip()
    if not token or len(token) < 12:
        raise RemoteImportError("DRIVE_TOKEN_INVALID", "Phiên kết nối Google Drive không hợp lệ. Vui lòng chọn lại.", 401)
    if not _FILE_ID_RE.match(fid):
        raise RemoteImportError("DRIVE_FILE_ID_INVALID", "Mã tệp Google Drive không hợp lệ.", 400)

    timeout = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)
    headers = {"Authorization": f"Bearer {token}"}

    async with httpx.AsyncClient(timeout=timeout, headers=headers, transport=transport) as client:
        # 1. Lấy metadata chính thức của tệp (tên, loại MIME, dung lượng, thời gian sửa)
        meta_url = f"https://www.googleapis.com/drive/v3/files/{fid}"
        try:
            meta_resp = await client.get(
                meta_url,
                params={"fields": "id,name,mimeType,size,modifiedTime", "supportsAllDrives": "true"},
            )
        except httpx.TimeoutException as exc:
            raise RemoteImportError("DRIVE_TIMEOUT", "Hết thời gian chờ khi kết nối Google Drive.", 504) from exc
        except httpx.HTTPError as exc:
            raise RemoteImportError("DRIVE_NETWORK_ERROR", f"Lỗi mạng khi kết nối Google Drive ({type(exc).__name__}).", 502) from exc

        if meta_resp.status_code == 401:
            raise RemoteImportError(
                "DRIVE_TOKEN_EXPIRED",
                "Phiên Google Drive đã hết hạn. Vui lòng bấm 'Mở Google Drive' để chọn lại tệp.",
                401,
            )
        if meta_resp.status_code in {403, 404}:
            raise RemoteImportError(
                "DRIVE_FILE_FORBIDDEN",
                "Không có quyền đọc tệp này trên Google Drive hoặc tệp không tồn tại.",
                422,
            )
        if meta_resp.status_code >= 400:
            raise RemoteImportError(
                "DRIVE_API_ERROR",
                f"Google Drive trả về lỗi HTTP {meta_resp.status_code}.",
                502,
            )

        meta = meta_resp.json() if meta_resp.content else {}
        mime = str(meta.get("mimeType") or fallback_mime or "").strip()
        raw_name = str(meta.get("name") or fallback_name or f"drive-{fid[:8]}").strip()
        modified_time = str(meta.get("modifiedTime") or "").strip()
        size_raw = meta.get("size")
        if size_raw is not None and str(size_raw).isdigit() and int(size_raw) > MAX_DOCUMENT_BYTES:
            raise RemoteImportError("FILE_TOO_LARGE", f"Tệp '{raw_name}' vượt quá giới hạn tối đa 20 MB.", 413)

        if mime == "application/vnd.google-apps.folder":
            raise RemoteImportError("DRIVE_FOLDER_UNSUPPORTED", f"'{raw_name}' là thư mục — hãy mở thư mục và chọn các tệp bên trong.", 400)

        # 2. Xác định endpoint tải (Export cho Docs/Sheets/Slides, alt=media cho tệp nhị phân/văn bản)
        export_spec = GOOGLE_WORKSPACE_EXPORTS.get(mime)
        if export_spec is not None:
            export_mime, ext = export_spec
            download_url = f"https://www.googleapis.com/drive/v3/files/{fid}/export"
            download_params = {"mimeType": export_mime}
            target_mime = export_mime
            source_name = _normalize_drive_filename(raw_name, ext)
        elif mime.startswith("application/vnd.google-apps."):
            raise RemoteImportError(
                "UNSUPPORTED_DOCUMENT_TYPE",
                f"Định dạng Google ({mime.split('.')[-1]}) của tệp '{raw_name}' chưa được hỗ trợ.",
                415,
            )
        else:
            ext = _MIME_TO_EXT.get(mime) or Path(raw_name).suffix.lower()
            if ext and ext not in SUPPORTED_DOCUMENT_EXTENSIONS and ext not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
                raise RemoteImportError(
                    "UNSUPPORTED_DOCUMENT_TYPE",
                    f"Định dạng '{ext}' của tệp '{raw_name}' chưa hỗ trợ. Dùng Docs, Sheets, Slides, PDF, Word, Excel, CSV, Markdown, TXT hoặc ảnh.",
                    415,
                )
            download_url = f"https://www.googleapis.com/drive/v3/files/{fid}"
            download_params = {"alt": "media", "supportsAllDrives": "true"}
            target_mime = mime or "application/octet-stream"
            source_name = _normalize_drive_filename(raw_name, ext)

        # 3. Tải luồng giới hạn cứng 20 MB
        chunks: list[bytes] = []
        total = 0
        try:
            async with client.stream("GET", download_url, params=download_params) as dl:
                if dl.status_code == 401:
                    raise RemoteImportError("DRIVE_TOKEN_EXPIRED", "Phiên Google Drive đã hết hạn.", 401)
                if dl.status_code >= 400:
                    raise RemoteImportError("DRIVE_DOWNLOAD_FAILED", f"Không tải được tệp '{raw_name}' (HTTP {dl.status_code}).", 502)
                async for part in dl.aiter_bytes(chunk_size=65536):
                    total += len(part)
                    if total > MAX_DOCUMENT_BYTES:
                        raise RemoteImportError("FILE_TOO_LARGE", f"Tệp '{raw_name}' vượt quá giới hạn tối đa 20 MB.", 413)
                    chunks.append(part)
        except RemoteImportError:
            raise
        except httpx.TimeoutException as exc:
            raise RemoteImportError("DRIVE_TIMEOUT", f"Hết thời gian chờ khi tải '{raw_name}'.", 504) from exc
        except httpx.HTTPError as exc:
            raise RemoteImportError("DRIVE_NETWORK_ERROR", f"Lỗi tải tệp '{raw_name}': {type(exc).__name__}.", 502) from exc

    data = b"".join(chunks)
    if not data:
        raise RemoteImportError("DRIVE_EMPTY_FILE", f"Tệp '{raw_name}' không có nội dung.", 422)

    return DriveDownloadedFile(
        file_id=fid,
        source_name=source_name,
        content_type=target_mime,
        data=data,
        provenance={
            "ingestion_version": DOCUMENT_INGESTION_VERSION,
            "origin": "google_drive",
            "drive_file_id": fid,
            "drive_mime_type": mime,
            "drive_modified_time": modified_time,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        },
    )


__all__ = [
    "DriveDownloadedFile",
    "GOOGLE_WORKSPACE_EXPORTS",
    "clear_drive_config",
    "download_picker_file",
    "load_drive_config",
    "save_drive_config",
    "validate_drive_config",
]
