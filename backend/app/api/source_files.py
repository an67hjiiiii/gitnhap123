"""Xem trang và tải tệp gốc. Quyền: đúng phạm vi đọc của kho (cá nhân hoặc tổ chức), không thấy thì như không tồn tại."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from app.ingestion.page_render import PageNotFound, RenderError, cover_png, page_png
from app.storage import source_files

_IMAGE = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def build_router(*, current_principal: Callable, owner_source_store: Callable, log_access: Callable[[str, list[str]], None]) -> APIRouter:
    router = APIRouter(prefix="/api/sources", tags=["source-files"])

    def locate(source_id: str, request: Request) -> tuple[dict, dict, Path]:
        user = current_principal(request)
        describe = getattr(owner_source_store(user), "describe", None)
        item = describe(source_id) if callable(describe) else None
        if not item:
            raise HTTPException(404, "source not found")
        path = source_files.find(source_id)
        if path is None:
            raise HTTPException(404, "ORIGINAL_NOT_STORED")
        return user, item, path

    def headers(item: dict) -> dict[str, str]:
        # tài liệu tổ chức: quyền có thể bị thu hồi bất cứ lúc nào nên trình duyệt không được giữ lại
        return {"Cache-Control": "private, max-age=3600" if item["space_id"] is None else "private, no-store",
                "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"}

    @router.get("/{source_id}/pages/{page}")
    def page_image(source_id: str, page: int, request: Request, size: Literal["cover", "page"] = "page"):
        user, item, path = locate(source_id, request)
        if path.suffix in _IMAGE:
            if page != 1:
                raise HTTPException(404, "page not found")
            data, media = path.read_bytes(), _IMAGE[path.suffix]
        elif path.suffix in {'.tif', '.tiff'}:
            from app.ingestion.ocr_review import page_png as tiff_page
            try:
                data, media = tiff_page(path.read_bytes(), page), 'image/png'
            except (ValueError, OSError) as exc:
                raise HTTPException(404, 'page not found') from exc
        elif (path := source_files.view(source_id)) is not None:
            try:
                data = cover_png(path, source_files.cover_path(source_id)) if size == "cover" else page_png(path, page)
            except PageNotFound as exc:
                raise HTTPException(404, "page not found") from exc
            except RenderError as exc:
                raise HTTPException(422, "PAGE_RENDER_FAILED") from exc
            media = "image/png"
        else:
            raise HTTPException(404, "PAGE_VIEW_UNSUPPORTED")
        log_access(str(user["user_id"]), [source_id])
        return Response(data, media_type=media, headers=headers(item))

    @router.get("/{source_id}/file")
    def original(source_id: str, request: Request):
        user, item, path = locate(source_id, request)
        if item["classification"] == "SECRET":
            raise HTTPException(403, "Tài liệu Mật chỉ xem trong hệ thống, không tải bản gốc.")
        log_access(str(user["user_id"]), [source_id])
        # luôn tải về, không mở trong trình duyệt: tệp do người dùng đưa lên không được chạy ở tên miền của hệ thống
        return FileResponse(path, media_type="application/octet-stream", filename=item["source_name"], headers=headers(item))

    return router
