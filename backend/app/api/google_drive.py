"""API Router tích hợp Google Drive Picker (`drive.file` — Non-sensitive scope, nhập hàng loạt nhiều tệp).

- GET  /api/integrations/google-drive/status : Trạng thái kích hoạt & khóa công khai cho Google Picker.
- POST /api/integrations/google-drive/config : ADMIN lưu nhanh Client ID & API Key ngay trên giao diện.
- POST /api/integrations/google-drive/import : NDJSON stream tải & lập chỉ mục hàng loạt tối đa 25 tệp cùng lúc.
"""

from __future__ import annotations

import json
import os
from typing import Any, AsyncIterator, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.ingestion.documents import DocumentTypeError
from app.ingestion.document_ocr import extract_document
from app.ingestion.google_drive import (
    clear_drive_config,
    download_picker_file,
    load_drive_config,
    save_drive_config,
)
from app.ingestion.ocr import IMAGE_EXTENSIONS, ocr_status
from app.ingestion.ocr_bounded import recognize_image as ocr_image, recognize_pdf as ocr_pdf
from app.ingestion.remote import RemoteImportError, is_remote_import_enabled
from app.retrieval.candidate_index import IndexingError


class DriveConfigBody(BaseModel):
    client_id: str = Field(default="", max_length=256)
    api_key: str = Field(default="", max_length=256)
    clear: bool = False


class PickerFileRef(BaseModel):
    id: str = Field(min_length=8, max_length=128)
    name: str = Field(default="", max_length=256)
    mime_type: str = Field(default="", max_length=160)


class DriveBatchImportBody(BaseModel):
    access_token: str = Field(min_length=12, max_length=4096)
    files: list[PickerFileRef] = Field(min_length=1, max_length=25)
    classification: str | None = Field(default=None, max_length=32)
    department_id: str | None = Field(default=None, max_length=128)


def _ndjson(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")


def build_router(
    *,
    current_user: Callable[[Request], dict],
    data_dir: str,
    keep_original: Callable[[dict, str, bytes | None], dict] = lambda imported, _name, _data: imported,
    owner_source_store: Callable[[dict], Any],
    prepare_space_upload: Callable[[dict, str, str | None, str | None], tuple[str, str | None]],
    attach_source_to_space: Callable[[dict, str, dict, str, str | None], dict],
    index_imported_source: Callable[[dict, Any, dict], dict],
    watch_new_source: Callable[[dict, Any, dict], dict],
    import_ocr: Callable[[dict, str, Callable[[], str]], dict],
    downloader: Callable[..., Any] = download_picker_file,
) -> APIRouter:
    router = APIRouter(prefix="/api/integrations/google-drive", tags=["google-drive"])

    @router.get("/status")
    def drive_status(request: Request) -> dict[str, Any]:
        user = current_user(request)
        enabled = is_remote_import_enabled()
        cfg = load_drive_config(data_dir) if enabled else {"configured": False, "client_id": "", "api_key": "", "source": "disabled"}
        is_admin = str(user.get("role") or "").upper() == "ADMIN"
        return {
            "enabled": enabled,
            "configured": bool(enabled and cfg.get("configured")),
            "client_id": cfg.get("client_id", "") if enabled else "",
            "api_key": cfg.get("api_key", "") if enabled else "",
            "source": cfg.get("source", "none"),
            "can_configure": is_admin,
        }

    @router.post("/config")
    def update_drive_config(body: DriveConfigBody, request: Request) -> dict[str, Any]:
        if not is_remote_import_enabled():
            raise HTTPException(403, "REMOTE_IMPORT_DISABLED: Chế độ mạng kín đang tắt kết nối ngoài.")
        user = current_user(request)
        if str(user.get("role") or "").upper() != "ADMIN":
            raise HTTPException(403, "Chỉ tài khoản Quản trị viên (ADMIN) mới được cấu hình khóa Google Drive.")
        if body.clear:
            clear_drive_config(data_dir)
            return {"ok": True, "configured": False}
        try:
            saved = save_drive_config(
                data_dir,
                client_id=body.client_id,
                api_key=body.api_key,
                updated_by=str(user.get("user_id") or ""),
            )
            return {"ok": True, **saved}
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.post("/import")
    async def import_drive_batch(body: DriveBatchImportBody, request: Request) -> StreamingResponse:
        if not is_remote_import_enabled():
            raise HTTPException(
                403,
                "REMOTE_IMPORT_DISABLED: Quản trị viên đã tắt tính năng nạp tài liệu từ Internet (chế độ mạng kín).",
            )
        user = current_user(request)
        space_id = (request.query_params.get("space_id") or "").strip() or None
        space_spec: tuple[str, str | None] | None = None
        if space_id:
            cls_val = body.classification or request.query_params.get("classification")
            dept_val = body.department_id or request.query_params.get("department_id")
            space_spec = prepare_space_upload(user, space_id, cls_val, dept_val)

        # Khử trùng lặp file_id trong cùng 1 đợt chọn
        unique_files: list[PickerFileRef] = []
        seen_ids: set[str] = set()
        for f in body.files:
            if f.id not in seen_ids:
                seen_ids.add(f.id)
                unique_files.append(f)

        async def stream() -> AsyncIterator[bytes]:
            yield _ndjson({"type": "batch_start", "total": len(unique_files)})
            imported_items: list[dict[str, Any]] = []
            failed_items: list[dict[str, Any]] = []
            store = owner_source_store(user)

            for idx, item in enumerate(unique_files, start=1):
                if await request.is_disconnected():
                    break
                display_name = item.name or f"Tệp #{idx}"
                yield _ndjson({
                    "type": "file_start",
                    "index": idx,
                    "total": len(unique_files),
                    "file_id": item.id,
                    "name": display_name,
                })
                try:
                    downloaded = await downloader(
                        body.access_token,
                        item.id,
                        fallback_name=item.name,
                        fallback_mime=item.mime_type,
                    )
                    source_name = downloaded.source_name
                    suffix = os.path.splitext(source_name)[1].lower()
                    provenance = dict(downloaded.provenance)

                    if suffix in IMAGE_EXTENSIONS:
                        imported = keep_original(import_ocr(user, source_name, lambda d=downloaded.data, s=suffix: ocr_image(d, s)), source_name, downloaded.data)
                        if space_id and space_spec:
                            imported = attach_source_to_space(user, space_id, imported, *space_spec)
                    else:
                        try:
                            document = extract_document(
                                downloaded.data,
                                source_name,
                                origin="google_drive",
                                content_type=downloaded.content_type,
                            )
                            final_text = document.text
                            provenance = {**document.provenance, **provenance}
                        except DocumentTypeError as exc:
                            if "no extractable text" in str(exc) and ocr_status()["available"]:
                                imported = keep_original(import_ocr(user, source_name, lambda d=downloaded.data: ocr_pdf(d)), source_name, downloaded.data)
                                if space_id and space_spec:
                                    imported = attach_source_to_space(user, space_id, imported, *space_spec)
                                imported_items.append({
                                    "file_id": item.id,
                                    "source_id": imported.get("source_id"),
                                    "source_name": source_name,
                                    "chunks_added": imported.get("chunks_added", 0),
                                })
                                yield _ndjson({
                                    "type": "file_done",
                                    "index": idx,
                                    "total": len(unique_files),
                                    "file_id": item.id,
                                    "source_id": imported.get("source_id"),
                                    "source_name": source_name,
                                    "chunks_added": imported.get("chunks_added", 0),
                                })
                                continue
                            raise RemoteImportError(
                                "UNSUPPORTED_DOCUMENT_TYPE",
                                f"Không đọc được nội dung tệp '{source_name}' (có thể PDF scan chưa có OCR hoặc định dạng chưa hỗ trợ).",
                                422,
                            ) from exc
                        except RuntimeError as exc:
                            raise RemoteImportError('OCR_FAILED', f"Không đọc được đầy đủ tài liệu '{source_name}'. Hãy tải tệp qua Thư viện để kiểm tra OCR.", 422) from exc
                        except UnicodeError as exc:
                            raise RemoteImportError("UTF8_TEXT_REQUIRED", f"Tệp văn bản '{source_name}' cần mã hóa UTF-8.", 415) from exc
                        except ValueError as exc:
                            raise RemoteImportError("DOCUMENT_EXTRACTION_FAILED", f"Tệp '{source_name}' trống hoặc không đọc được.", 422) from exc

                        imported = keep_original(store.import_text(source_name, final_text, provenance=provenance), source_name, downloaded.data)
                        if space_id and space_spec:
                            imported = attach_source_to_space(user, space_id, imported, *space_spec)
                            org_store = owner_source_store({**user, "space_id": space_id})
                            indexed = index_imported_source(user, org_store, imported)
                            imported = watch_new_source(user, org_store, indexed)
                        else:
                            indexed = index_imported_source(user, store, imported)
                            imported = watch_new_source(user, store, indexed)

                    info = {
                        "file_id": item.id,
                        "source_id": imported.get("source_id"),
                        "source_name": source_name,
                        "chunks_added": imported.get("chunks_added", 0),
                    }
                    imported_items.append(info)
                    yield _ndjson({
                        "type": "file_done",
                        "index": idx,
                        "total": len(unique_files),
                        **info,
                    })
                except RemoteImportError as exc:
                    err_info = {"file_id": item.id, "name": display_name, "code": exc.code, "error": exc.message}
                    failed_items.append(err_info)
                    yield _ndjson({"type": "file_error", "index": idx, "total": len(unique_files), **err_info})
                except IndexingError:
                    err_info = {"file_id": item.id, "name": display_name, "code": "DERIVED_INDEX_FAILED", "error": "Không lập được chỉ mục tìm kiếm (kiểm tra Ollama đang chạy)."}
                    failed_items.append(err_info)
                    yield _ndjson({"type": "file_error", "index": idx, "total": len(unique_files), **err_info})
                except HTTPException as exc:
                    err_info = {"file_id": item.id, "name": display_name, "code": "HTTP_ERROR", "error": str(exc.detail)}
                    failed_items.append(err_info)
                    yield _ndjson({"type": "file_error", "index": idx, "total": len(unique_files), **err_info})
                except Exception as exc:
                    err_info = {"file_id": item.id, "name": display_name, "code": "UNEXPECTED", "error": f"Lỗi khi nhập tệp ({type(exc).__name__})."}
                    failed_items.append(err_info)
                    yield _ndjson({"type": "file_error", "index": idx, "total": len(unique_files), **err_info})

            yield _ndjson({
                "type": "batch_done",
                "imported": imported_items,
                "failed": failed_items,
                "imported_count": len(imported_items),
                "failed_count": len(failed_items),
            })

        return StreamingResponse(
            stream(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
