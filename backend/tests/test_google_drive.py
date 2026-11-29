"""Kiểm thử API tích hợp Google Drive Picker (quyền drive.file không nhạy cảm, nhập hàng loạt nhiều tệp)."""

from __future__ import annotations

import asyncio
import io
import json
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from app.api.google_drive import build_router
from app.ingestion.google_drive import (
    DriveDownloadedFile,
    download_picker_file,
    load_drive_config,
    save_drive_config,
    validate_drive_config,
)
from app.ingestion.remote import RemoteImportError


def _mini_docx_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
            ),
        )
    return buf.getvalue()


class _FakeSourceStore:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def import_text(self, source_name: str, text: str, provenance=None) -> dict:
        sid = f"src_{len(self.items) + 1:04d}"
        row = {"source_id": sid, "source_name": source_name, "chunks_added": 2, "text": text, "provenance": provenance}
        self.items.append(row)
        return row


def _make_app(tmp_path, *, role: str = "ADMIN", downloader=None) -> tuple[TestClient, _FakeSourceStore]:
    app = FastAPI()
    store = _FakeSourceStore()
    router = build_router(
        current_user=lambda request: {"user_id": "usr_1", "role": role},
        data_dir=str(tmp_path),
        owner_source_store=lambda user: store,
        prepare_space_upload=lambda u, sp, cls, dept: (cls or "DEPARTMENT", dept),
        attach_source_to_space=lambda u, sp, imp, cls, dept: {**imp, "space_id": sp, "classification": cls},
        index_imported_source=lambda u, st, imp: imp,
        watch_new_source=lambda u, st, imp: imp,
        import_ocr=lambda u, name, fn: store.import_text(name, fn()),
        downloader=downloader or download_picker_file,
    )
    app.include_router(router)
    return TestClient(app), store


def test_validate_and_save_drive_config(tmp_path) -> None:
    with pytest.raises(ValueError):
        validate_drive_config("invalid-id", "AIzaSy12345678901234567890")
    with pytest.raises(ValueError):
        validate_drive_config("12345.apps.googleusercontent.com", "short")

    saved = save_drive_config(
        tmp_path,
        client_id="12345-abc.apps.googleusercontent.com",
        api_key="AIzaSyA_valid_public_picker_key_2026",
        updated_by="usr_admin",
    )
    assert saved["configured"] is True
    loaded = load_drive_config(tmp_path)
    assert loaded["configured"] is True
    assert loaded["client_id"] == "12345-abc.apps.googleusercontent.com"
    assert loaded["source"] == "admin_ui"


def test_config_endpoint_requires_admin(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_DRIVE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_DRIVE_API_KEY", raising=False)

    user_client, _ = _make_app(tmp_path, role="USER")
    resp = user_client.post(
        "/api/integrations/google-drive/config",
        json={"client_id": "123.apps.googleusercontent.com", "api_key": "AIzaSyA_valid_public_picker_key_2026"},
    )
    assert resp.status_code == 403

    admin_client, _ = _make_app(tmp_path, role="ADMIN")
    ok = admin_client.post(
        "/api/integrations/google-drive/config",
        json={"client_id": "123.apps.googleusercontent.com", "api_key": "AIzaSyA_valid_public_picker_key_2026"},
    )
    assert ok.status_code == 200
    status = admin_client.get("/api/integrations/google-drive/status").json()
    assert status["configured"] is True
    assert status["can_configure"] is True


def test_download_picker_file_exports_google_docs_to_docx() -> None:
    docx_bytes = _mini_docx_bytes("Quy chế đào tạo năm học 2026.")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.googleapis.com"
        assert request.headers.get("authorization") == "Bearer ya29.test_access_token_12345"
        if request.url.path.endswith("/export"):
            return httpx.Response(200, content=docx_bytes)
        return httpx.Response(
            200,
            json={
                "id": "1DocId1234567890",
                "name": "Quy chế đào tạo 2026",
                "mimeType": "application/vnd.google-apps.document",
                "modifiedTime": "2026-11-27T10:00:00Z",
            },
        )

    res = asyncio.run(
        download_picker_file(
            "ya29.test_access_token_12345",
            "1DocId1234567890",
            transport=httpx.MockTransport(handler),
        )
    )
    assert res.source_name == "Quy chế đào tạo 2026.docx"
    assert res.data == docx_bytes
    assert res.provenance["origin"] == "google_drive"
    assert res.provenance["drive_file_id"] == "1DocId1234567890"


def test_batch_import_streams_progress_and_isolates_failed_file(tmp_path) -> None:
    docx_bytes = _mini_docx_bytes("Nội dung tệp Google Docs số 1.")

    async def fake_downloader(token: str, file_id: str, **kwargs) -> DriveDownloadedFile:
        if file_id == "1GoodDoc12345678":
            return DriveDownloadedFile(
                file_id=file_id,
                source_name="Ke_hoach_2026.docx",
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                data=docx_bytes,
                provenance={"origin": "google_drive", "drive_file_id": file_id},
            )
        if file_id == "1GoodTxt12345678":
            return DriveDownloadedFile(
                file_id=file_id,
                source_name="Ghi_chu.txt",
                content_type="text/plain",
                data="Ghi chú họp giao ban tháng 11 năm 2026.".encode("utf-8"),
                provenance={"origin": "google_drive", "drive_file_id": file_id},
            )
        raise RemoteImportError("DRIVE_FILE_FORBIDDEN", "Không có quyền đọc tệp này.", 422)

    client, store = _make_app(tmp_path, role="USER", downloader=fake_downloader)
    resp = client.post(
        "/api/integrations/google-drive/import",
        json={
            "access_token": "ya29.valid_token_for_batch_test",
            "files": [
                {"id": "1GoodDoc12345678", "name": "Ke_hoach_2026", "mime_type": "application/vnd.google-apps.document"},
                {"id": "1BadFile12345678", "name": "Bi_khoa.pdf", "mime_type": "application/pdf"},
                {"id": "1GoodTxt12345678", "name": "Ghi_chu.txt", "mime_type": "text/plain"},
            ],
        },
    )
    assert resp.status_code == 200
    events = [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]
    assert events[0] == {"type": "batch_start", "total": 3}
    assert events[-1]["type"] == "batch_done"
    assert events[-1]["imported_count"] == 2
    assert events[-1]["failed_count"] == 1
    assert len(store.items) == 2
    assert {x["source_name"] for x in store.items} == {"Ke_hoach_2026.docx", "Ghi_chu.txt"}


def test_drive_endpoints_respect_airgap_mode(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOW_REMOTE_IMPORT", "false")
    client, _ = _make_app(tmp_path, role="ADMIN")
    st = client.get("/api/integrations/google-drive/status").json()
    assert st["enabled"] is False
    assert st["configured"] is False

    imp = client.post(
        "/api/integrations/google-drive/import",
        json={"access_token": "ya29.valid_token_123456", "files": [{"id": "1DocId1234567890"}]},
    )
    assert imp.status_code == 403
