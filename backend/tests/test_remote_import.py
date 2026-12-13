"""Kiểm thử toàn diện cho module nạp tài liệu từ Đường dẫn Web (URL) & Google Drive."""

from __future__ import annotations

import asyncio
import io
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ingestion.remote import (
    RemoteImportError,
    extract_html_document,
    fetch_remote_document,
    parse_content_disposition_filename,
    resolve_google_drive_url,
    validate_public_url,
)


def _mini_docx_bytes(paragraph: str) -> bytes:
    """Tạo tệp .docx hợp lệ tối thiểu trong bộ nhớ để kiểm thử luồng Google Docs -> .docx."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f"<w:body><w:p><w:r><w:t>{paragraph}</w:t></w:r></w:p></w:body></w:document>"
            ),
        )
    return buf.getvalue()


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8000/api/health",
        "http://localhost/admin",
        "http://sub.localhost/test",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/secret",
        "http://172.16.0.2/db",
        "http://[::1]:8000/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "file:///etc/passwd",
        "ftp://example.com/file.pdf",
        "https://user:pass@example.com/doc.pdf",
        "",
    ],
)
def test_validate_public_url_blocks_ssrf_and_invalid_schemes(bad_url: str) -> None:
    with pytest.raises(RemoteImportError) as exc_info:
        validate_public_url(bad_url, resolve_dns=False)
    assert exc_info.value.status_code == 400


def test_validate_public_url_blocks_dns_pointing_to_private_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.ingestion.remote.socket.getaddrinfo",
        lambda host, port, type=0: [(2, 1, 6, "", ("127.0.0.1", port))],
    )
    with pytest.raises(RemoteImportError) as exc_info:
        validate_public_url("https://evil.example.com/report.pdf", resolve_dns=True)
    assert exc_info.value.code == "SSRF_BLOCKED"


def test_redirect_to_internal_ip_is_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "public.example.com":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1:8000/api/health"})
        return httpx.Response(200, text="should never reach")

    transport = httpx.MockTransport(handler)
    with pytest.raises(RemoteImportError) as exc_info:
        asyncio.run(
            fetch_remote_document(
                "https://public.example.com/start",
                resolve_dns=False,
                transport=transport,
            )
        )
    assert exc_info.value.code == "SSRF_BLOCKED"


def test_resolve_google_drive_all_four_url_kinds() -> None:
    doc = resolve_google_drive_url("https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrSt/edit?usp=sharing")
    assert doc is not None and doc.kind == "google_docs" and doc.default_ext == ".docx"
    assert doc.download_url.endswith("/export?format=docx")

    sheet = resolve_google_drive_url("https://docs.google.com/spreadsheets/d/1XyZ1234567890abcd/edit#gid=0")
    assert sheet is not None and sheet.kind == "google_sheets" and sheet.default_ext == ".xlsx"
    assert sheet.download_url.endswith("/export?format=xlsx")

    slide = resolve_google_drive_url("https://docs.google.com/presentation/d/1SlideId1234567890/edit")
    assert slide is not None and slide.kind == "google_slides" and slide.default_ext == ".pdf"
    assert slide.download_url.endswith("/export/pdf")

    f1 = resolve_google_drive_url("https://drive.google.com/file/d/1FileId1234567890ab/view?usp=drive_link")
    f2 = resolve_google_drive_url("https://drive.google.com/open?id=1FileId1234567890ab")
    assert f1 is not None and f2 is not None
    assert f1.kind == "google_drive_file" and f1.download_url == f2.download_url
    assert resolve_google_drive_url("https://example.com/article") is None


def test_parse_content_disposition_vietnamese_filename() -> None:
    header = "attachment; filename=\"fallback.docx\"; filename*=UTF-8''Quy%20ch%E1%BA%BF%20%C4%91%C3%A0o%20t%E1%BA%A1o%202026.docx"
    assert parse_content_disposition_filename(header) == "Quy chế đào tạo 2026.docx"


def test_extract_html_document_strips_noise_and_keeps_headings_and_table() -> None:
    html = """
    <html>
      <head>
        <title>Quy chế học vụ 2026</title>
        <style>.hide { display: none; }</style>
        <script>alert('xss');</script>
      </head>
      <body>
        <nav>Trang chủ | Đăng nhập</nav>
        <main>
          <h1>Quy chế tín chỉ</h1>
          <p>Sinh viên cần hoàn thành tối thiểu 120 tín chỉ.</p>
          <table>
            <tr><th>Hạng mục</th><th>Mức quy định</th></tr>
            <tr><td>Điểm GPA tối thiểu</td><td>2.0</td></tr>
          </table>
        </main>
        <footer>Bản quyền 2026</footer>
      </body>
    </html>
    """.encode("utf-8")
    name, md = extract_html_document(html, url="https://uni.example.edu/quy-che")
    assert name == "Quy chế học vụ 2026.md"
    assert "alert('xss')" not in md
    assert "Trang chủ | Đăng nhập" not in md
    assert "Bản quyền 2026" not in md
    assert "# Quy chế tín chỉ" in md
    assert "| Hạng mục | Mức quy định |" in md
    assert "| Điểm GPA tối thiểu | 2.0 |" in md


def test_fetch_google_docs_and_access_denied_detection() -> None:
    docx_payload = _mini_docx_bytes("Chính sách nghỉ phép năm 14 ngày cho nhân viên.")

    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert "export?format=docx" in str(request.url)
        return httpx.Response(
            200,
            content=docx_payload,
            headers={
                "Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "Content-Disposition": "attachment; filename*=UTF-8''Ch%C3%ADnh%20s%C3%A1ch%20HR.docx",
            },
        )

    res = asyncio.run(
        fetch_remote_document(
            "https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrSt/edit",
            resolve_dns=False,
            transport=httpx.MockTransport(ok_handler),
        )
    )
    assert res.kind == "binary"
    assert res.origin == "google_drive"
    assert res.source_name == "Chính sách HR.docx"
    assert res.data == docx_payload

    def login_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text="<html><head><title>Sign in - Google Accounts</title></head><body>You need access</body></html>",
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    with pytest.raises(RemoteImportError) as exc_info:
        asyncio.run(
            fetch_remote_document(
                "https://docs.google.com/document/d/1PrivateDoc123456789/edit",
                resolve_dns=False,
                transport=httpx.MockTransport(login_handler),
            )
        )
    assert exc_info.value.code == "DRIVE_ACCESS_DENIED"
    assert "Bất kỳ ai có đường liên kết" in exc_info.value.message


def test_fetch_google_drive_confirm_form_for_large_file() -> None:
    calls: list[str] = []

    def confirm_handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "confirm=t" not in str(request.url):
            html = (
                '<html><body><form id="download-form" action="https://drive.usercontent.google.com/download" method="get">'
                '<input type="hidden" name="id" value="1BigFile1234567890">'
                '<input type="hidden" name="export" value="download">'
                '<input type="hidden" name="confirm" value="t">'
                "</form></body></html>"
            )
            return httpx.Response(200, text=html, headers={"Content-Type": "text/html"})
        return httpx.Response(
            200,
            content=b"Noi dung bao cao tong hop quy 4 nam 2026.",
            headers={"Content-Type": "text/plain", "Content-Disposition": 'attachment; filename="bao_cao.txt"'},
        )

    res = asyncio.run(
        fetch_remote_document(
            "https://drive.google.com/file/d/1BigFile1234567890/view",
            resolve_dns=False,
            transport=httpx.MockTransport(confirm_handler),
        )
    )
    assert len(calls) == 2
    assert res.source_name == "bao_cao.txt"
    assert b"Noi dung bao cao" in res.data


def test_remote_endpoint_respects_airgap_flag(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("APP_STORAGE_BACKEND", "file")
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("ALLOW_REMOTE_IMPORT", "false")
    from app import main as app_main

    client = TestClient(app_main.app)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["remote_import_enabled"] is False
    # khách chưa đăng nhập không thấy mã build/cấu hình
    assert not {"build", "config_hash", "allowed_conditions"} & health.json().keys()

    resp = client.post("/api/sources/remote", json={"url": "https://example.com/doc"})
    assert resp.status_code == 403
    assert "REMOTE_IMPORT_DISABLED" in resp.text
