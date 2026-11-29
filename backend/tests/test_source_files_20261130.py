"""Xem trang thật và tệp gốc: quyền, xóa, tệp độc, số trang của từng đoạn."""
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.api.source_files import build_router
from app.ingestion import page_render
from app.storage import source_files
from app.storage.postgres import runtime

SID = "src_0123456789abcdef"


def pdf(pages=2):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(200, 100)
    buf = BytesIO()
    w.write(buf)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_FILES_DIR", str(tmp_path / "files"))
    page_render._page.cache_clear()
    return tmp_path / "files"


def client(item, log=None):
    def principal(request):
        if request.headers.get("x-user") is None:
            raise HTTPException(401, "Authentication is required")
        return {"user_id": request.headers["x-user"]}
    store = lambda user: SimpleNamespace(describe=lambda sid: item if user["user_id"] == "chu" and sid == SID else None)
    app = FastAPI()
    app.include_router(build_router(current_principal=principal, owner_source_store=store, log_access=lambda u, ids: (log if log is not None else []).append((u, ids))))
    return TestClient(app)


ITEM = {"source_id": SID, "source_name": "Bài 1.pdf", "space_id": None, "classification": "PRIVATE"}
ME = {"x-user": "chu"}


def test_luu_tim_xoa_va_thay_tep():
    assert source_files.save(SID, "a.PDF", b"1") and source_files.find(SID).read_bytes() == b"1"
    source_files.cover_path(SID).write_bytes(b"cu")
    assert source_files.save(SID, "a.docx", b"22") and source_files.find(SID).suffix == ".docx"
    assert not source_files.cover_path(SID).exists(), "ảnh bìa của tệp cũ phải bị bỏ"
    source_files.remove([SID, "src_ffffffffffffffff", "../../x"])
    assert source_files.find(SID) is None


@pytest.mark.parametrize("sid", ["../../etc", "src_0123", "src_0123456789ABCDEF", "src_0123456789abcdef/..", "", "src_0123456789abcdeg"])
def test_ma_la_khong_cham_duoc_o_dia(sid, folder):
    assert source_files.save(sid, "a.pdf", b"1") is False and source_files.find(sid) is None
    assert not folder.exists() or not list(folder.rglob("*.*"))


def test_duoi_la_va_rong_khong_luu():
    assert not source_files.save(SID, "a.exe", b"MZ") and not source_files.save(SID, "a.html", b"<script>") and not source_files.save(SID, "a.pdf", b"")


def test_dung_trang_that_va_gioi_han():
    source_files.save(SID, "a.pdf", pdf(2))
    c = client(ITEM)
    r = c.get(f"/api/sources/{SID}/pages/2", headers=ME)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert int.from_bytes(r.content[16:20], "big") == 1400 and int.from_bytes(r.content[20:24], "big") == 700
    cover = c.get(f"/api/sources/{SID}/pages/1?size=cover", headers=ME)
    assert int.from_bytes(cover.content[16:20], "big") == 480 and source_files.cover_path(SID).read_bytes() == cover.content
    assert [c.get(f"/api/sources/{SID}/pages/{n}", headers=ME).status_code for n in (0, -1, 3, 99999)] == [404] * 4
    assert c.get(f"/api/sources/{SID}/pages/1?size=huge", headers=ME).status_code == 422


def test_quyen_xem():
    source_files.save(SID, "a.pdf", pdf())
    log = []
    c = client(ITEM, log)
    for url in (f"/api/sources/{SID}/pages/1", f"/api/sources/{SID}/file"):
        assert c.get(url).status_code == 401
        assert c.get(url, headers={"x-user": "nguoi-khac"}).status_code == 404
    assert log == []
    assert c.get(f"/api/sources/{SID}/pages/1", headers=ME).status_code == 200 and log == [("chu", [SID])]


def test_tai_ban_goc_luon_la_tai_ve_va_tep_mat_thi_chan():
    source_files.save(SID, "a.pdf", b"%PDF-noi dung")
    r = client(ITEM).get(f"/api/sources/{SID}/file", headers=ME)
    assert r.content == b"%PDF-noi dung" and r.headers["content-disposition"].startswith("attachment")
    assert r.headers["content-type"] == "application/octet-stream" and r.headers["x-content-type-options"] == "nosniff"
    secret = client({**ITEM, "space_id": "sp_1", "classification": "SECRET"})
    assert secret.get(f"/api/sources/{SID}/file", headers=ME).status_code == 403


def test_tai_lieu_to_chuc_khong_luu_trong_trinh_duyet():
    source_files.save(SID, "a.pdf", pdf())
    assert "no-store" in client({**ITEM, "space_id": "sp_1", "classification": "COMPANY"}).get(f"/api/sources/{SID}/pages/1", headers=ME).headers["cache-control"]
    assert "no-store" not in client(ITEM).get(f"/api/sources/{SID}/pages/1", headers=ME).headers["cache-control"]


@pytest.mark.parametrize("data", [b"%PDF-1.7 hong", b"MZ" * 500, b"%PDF-1.4\n" + b"\x00" * 4000])
def test_pdf_hong_bao_loi_gon_khong_sap(data):
    source_files.save(SID, "a.pdf", data)
    r = client(ITEM).get(f"/api/sources/{SID}/pages/1", headers=ME)
    assert r.status_code == 422 and r.json()["detail"] == "PAGE_RENDER_FAILED"


def test_treo_thi_bi_ngat(monkeypatch, tmp_path):
    slow = tmp_path / "slow.py"
    slow.write_text("import time; time.sleep(30)")
    monkeypatch.setattr(page_render, "_WORKER", slow)
    monkeypatch.setattr(page_render, "TIMEOUT", 1)
    with pytest.raises(page_render.RenderError):
        page_render._run("x", 1, 100)


def test_anh_va_word():
    source_files.save(SID, "a.png", b"\x89PNG anh")
    c = client(ITEM)
    assert c.get(f"/api/sources/{SID}/pages/1", headers=ME).content == b"\x89PNG anh"
    assert c.get(f"/api/sources/{SID}/pages/2", headers=ME).status_code == 404
    source_files.save(SID, "a.docx", b"PK")
    assert c.get(f"/api/sources/{SID}/pages/1", headers=ME).json()["detail"] == "PAGE_VIEW_UNSUPPORTED"
    source_files.remove([SID])
    assert c.get(f"/api/sources/{SID}/pages/1", headers=ME).json()["detail"] == "ORIGINAL_NOT_STORED"


def test_so_trang_cua_tung_doan():
    rows = [("a", "[Slide 1]\nBìa"), ("a", "[Slide 2]\nNội dung"), ("a", "đoạn tiếp không mốc"), ("a", "[Slide 12]\nx"), ("b", "không mốc trang"), ("b", "[Page 3]\ny")]
    db = SimpleNamespace(execute=lambda _q: rows)
    assert runtime.chunk_pages(db, ["a", "b"]) == {"a": [1, 2, 2, 12], "b": [1, 3]}
    assert runtime.chunk_pages(db, []) == {}
