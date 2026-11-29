"""Bộ kiểm thử hồi quy xác minh toàn bộ các lỗ hổng P0/P1 đã vá (2026-11-29).

Bao gồm:
1. Checkpoint & Resume RBAC/IDOR + Org-Privacy + thu hồi nguồn khi snap_sources is None.
2. Thứ tự xóa PG commit trước -> Qdrant delete sau (_delete_source & delete_space).
3. OIDC chặn auto-link ADMIN, kiểm tra iss Microsoft Entra bằng regex chuẩn, URL-encode sso_error.
4. Audit Log bao phủ login/register/oidc/stream/drive-config/avatar/cancel/resume/forgot/reset và bỏ GET dead rule.
5. Rate limit PUT /api/studio/rating/join & org/join SlidingLimiter + CSRF guard + ZIP bomb streaming cap + SourceTextRequest limit.
6. ORM 7 bảng Studio + PasswordResetTokenRecord + studio_feedback.run_id=128 + luồng US03 Quên mật khẩu thật.
"""
from __future__ import annotations

import asyncio
import copy
import io
import logging
import os
import zipfile
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import analysis as analysis_api
from app.api import auth as auth_api
from app.api import oidc as oidc_api
from app.api import org as org_api
from app.api import studio as studio_api
from app.api import users as users_api
from app.auth.store import InvalidCredentialsError
from app.ingestion.documents import DocumentTypeError, extract_document
from app.research.checkpoint import load_run_checkpoints, save_run_snapshot
from app.storage.postgres.base import Base
from app.storage.postgres.models import (
    KnowledgeChunkRecord,
    KnowledgeSourceRecord,
    OrgMemberRecord,
    OrgSpaceRecord,
    RunCheckpointRecord,
    StudioFeedbackRecord,
    UserRecord,
)
from app.storage.postgres.runtime import PostgresAuthStore


def _sqlite_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()
        dbapi_conn.create_function("btrim", 1, lambda s: s.strip() if isinstance(s, str) else s)

    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


# ==================== 1. ORM Schema & Migration Parity ====================


def test_orm_contains_all_studio_tables_and_run_id_128():
    expected = {
        "studio_workspaces",
        "studio_workspace_items",
        "studio_reports",
        "studio_feedback",
        "studio_activity",
        "studio_rating_studies",
        "studio_ratings",
        "password_reset_tokens",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))
    assert StudioFeedbackRecord.__table__.c.run_id.type.length == 128


# ==================== 2. Checkpoint / Resume RBAC & Admin Privacy ====================


def test_checkpoint_blocks_former_org_member_and_admin_privacy():
    sf = _sqlite_session_factory()
    with sf.begin() as db:
        db.add(UserRecord(user_id="u_mem", email="mem@org.vn", display_name="Mem", role="USER", status="ACTIVE", password_hash="x"))
        db.add(UserRecord(user_id="u_adm", email="adm@org.vn", display_name="Adm", role="ADMIN", status="ACTIVE", password_hash="x"))
        db.flush()
        db.add(OrgSpaceRecord(space_id="sp_1", name="Cong ty A", created_by="u_mem"))
    save_run_snapshot(
        sf,
        run_id="run_org_1",
        owner_user_id="u_mem",
        space_id="sp_1",
        conversation_id=None,
        attempt_no=1,
        snapshot={"query": "Bí mật nội bộ công ty", "source_ids": ["src_1"]},
    )

    # Cựu thành viên gọi không có ?space_id (expected_space_id=None) -> PHẢI bị chặn!
    with pytest.raises(PermissionError):
        load_run_checkpoints(sf, "run_org_1", "u_mem", expected_space_id=None, is_admin=False)

    # ADMIN hệ thống gọi vào org checkpoint của người khác -> PHẢI bị chặn!
    with pytest.raises(PermissionError):
        load_run_checkpoints(sf, "run_org_1", "u_adm", expected_space_id="sp_1", is_admin=True)

    # Chủ sở hữu trong đúng space_id -> thành công
    cp = load_run_checkpoints(sf, "run_org_1", "u_mem", expected_space_id="sp_1", is_admin=False)
    assert cp["space_id"] == "sp_1"

    # Run cá nhân (space_id=None) vẫn cho phép ADMIN xem khi cần điều tra
    save_run_snapshot(
        sf,
        run_id="run_priv_1",
        owner_user_id="u_mem",
        space_id=None,
        conversation_id=None,
        attempt_no=1,
        snapshot={"query": "Câu hỏi cá nhân", "source_ids": None},
    )
    priv = load_run_checkpoints(sf, "run_priv_1", "u_adm", expected_space_id=None, is_admin=True)
    assert priv["run_id"] == "run_priv_1"


# ==================== 3. Delete Order PG First -> Qdrant After ====================


def test_delete_source_pg_first_and_logs_qdrant_error(caplog):
    sf = _sqlite_session_factory()
    with sf.begin() as db:
        db.add(UserRecord(user_id="u1", email="u1@test.vn", display_name="U1", role="USER", status="ACTIVE", password_hash="x"))
        db.flush()
        db.add(KnowledgeSourceRecord(
            source_id="src_1", owner_user_id="u1", space_id=None,
            source_name="doc.txt", status="READY"
        ))
        db.flush()
        db.add(KnowledgeChunkRecord(
            chunk_id="src_1_c0", source_id="src_1", chunk_index=0, content="noi dung", indexing_version="v1"
        ))

    call_log: list[str] = []

    class _MockStore:
        def delete(self, ids):
            # Khi Qdrant được gọi, dữ liệu PostgreSQL PHẢI đã bị xóa xong!
            with sf() as check_db:
                row = check_db.get(KnowledgeSourceRecord, "src_1")
                assert row is None, "Qdrant.delete được gọi TRƯỚC khi PostgreSQL xóa bản ghi!"
            call_log.append("qdrant_delete")
            raise RuntimeError("qdrant unavailable")

    fake_source_store = SimpleNamespace(
        source=lambda sid: {"source_id": sid, "chunks": [{"chunk_id": "src_1_c0"}]} if sid == "src_1" else None
    )
    router = studio_api.build_router(
        current_user=lambda _req: {"user_id": "u1", "role": "USER"},
        owner_source_store=lambda _u: fake_source_store,
        owner_pipeline=lambda _u: None,
        session_factory=lambda: sf,
        vector_store=lambda: _MockStore(),
    )
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    with caplog.at_level(logging.WARNING):
        res = client.delete("/api/studio/sources/src_1")
    assert res.status_code == 200
    assert call_log == ["qdrant_delete"]
    assert any("Qdrant vector cleanup failed" in rec.message for rec in caplog.records)


# ==================== 4. OIDC Auto-Link ADMIN & iss Regex & Error Encode ====================


def test_oidc_blocks_admin_autolink_checks_entra_iss_and_encodes_error():
    sf = _sqlite_session_factory()
    store = PostgresAuthStore(sf)
    store.register(email="boss@corp.vn", display_name="Boss", password="Password123!", role="ADMIN", trusted_role=True)
    store.register(email="staff@corp.vn", display_name="Staff", password="Password123!", role="USER", trusted_role=True)

    with pytest.raises(PermissionError):
        store.find_or_create_sso_user(email="boss@corp.vn")

    user = store.find_or_create_sso_user(email="staff@corp.vn")
    assert user["email"] == "staff@corp.vn"

    # Kiểm tra check_claims chống substring spoofing của login.microsoftonline.com
    with pytest.raises(ValueError, match="iss"):
        oidc_api.check_claims(
            {
                "iss": "https://evil.com/login.microsoftonline.com/11111111-1111-1111-1111-111111111111/v2.0",
                "aud": "cid",
                "exp": 9999999999,
                "nonce": "n1",
                "email": "u@corp.vn",
                "email_verified": True,
            },
            issuer="https://login.microsoftonline.com/organizations/v2.0",
            client_id="cid",
            nonce="n1",
            now=1000,
        )

    ok_email = oidc_api.check_claims(
        {
            "iss": "https://login.microsoftonline.com/11111111-2222-3333-4444-555555555555/v2.0",
            "aud": "cid",
            "exp": 9999999999,
            "nonce": "n1",
            "email": "u@corp.vn",
        },
        issuer="https://login.microsoftonline.com/organizations/v2.0",
        client_id="cid",
        nonce="n1",
        now=1000,
        allowed_domains=["corp.vn"],
    )
    assert ok_email == "u@corp.vn"

    # Kiểm tra callback URL-encode sso_error
    app = FastAPI()
    app.include_router(
        oidc_api.build_router(
            env={
                "OIDC_PROVIDERS": "google",
                "OIDC_GOOGLE_CLIENT_ID": "cid",
                "OIDC_GOOGLE_CLIENT_SECRET": "sec",
            }
        )
    )
    client = TestClient(app)
    resp = client.get("/api/auth/oidc/google/callback?error=access_denied%26admin%3D1", follow_redirects=False)
    assert resp.status_code == 302
    loc = resp.headers["location"]
    assert "sso_error=access_denied%26admin%3D1" in loc


# ==================== 5. Rate Limit PUT rating/join & org/join ====================


def test_rating_join_put_rate_limited():
    sf = _sqlite_session_factory()
    with sf.begin() as db:
        db.add(UserRecord(user_id="rater_1", email="r@test.vn", display_name="R", role="USER", status="ACTIVE", password_hash="x"))

    app = FastAPI()
    router = analysis_api.build_router(
        current_user=lambda _req: {"user_id": "rater_1", "role": "USER"},
        owner_pipeline=lambda _u: None,
        session_factory=lambda: sf,
    )
    app.include_router(router)
    client = TestClient(app)

    statuses = [
        client.put(
            "/api/studio/rating/join/WRONGCODE/item1",
            json={"correct": 3, "complete": 3, "grounded": 3, "useful": 3},
        ).status_code
        for _ in range(21)
    ]
    assert statuses[:20] == [404] * 20
    assert statuses[20] == 429


def test_org_join_uses_sliding_limiter():
    sf = _sqlite_session_factory()
    with sf.begin() as db:
        db.add(UserRecord(user_id="u_join", email="j@test.vn", display_name="J", role="USER", status="ACTIVE", password_hash="x"))

    app = FastAPI()
    app.include_router(org_api.build_router(current_user=lambda _req: {"user_id": "u_join", "role": "USER"}, session_factory=lambda: sf))
    client = TestClient(app)

    statuses = [client.post("/api/org/join", json={"token": "INVALID-CODE"}).status_code for _ in range(11)]
    assert statuses[:10] == [404] * 10
    assert statuses[10] == 429


# ==================== 6. ZIP Bomb Streaming Cap ====================


def test_zip_bomb_forged_header_blocked_by_streaming_cap(monkeypatch):
    # Tạo DOCX thật với document.xml ~120KB, nhưng giả lập ngân sách giải nén nhỏ 50KB
    xml_body = ("<w:p><w:r><w:t>" + ("A" * 5000) + "</w:t></w:r></w:p>") * 24
    xml_bytes = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{xml_body}</w:body></w:document>"
    ).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", xml_bytes)
    raw_zip = buf.getvalue()

    # Giả mạo header file_size thành giá trị nhỏ (10 byte) trên bản sao infolist() để đánh lừa bước kiểm tra tổng header
    # mà vẫn giữ nguyên thông tin gốc trong getinfo()/archive.open() để kiểm tra _read_zip_member
    orig_infolist = zipfile.ZipFile.infolist

    def _forged_infolist(self):
        out = []
        for inf in orig_infolist(self):
            c = copy.copy(inf)
            c.file_size = 10
            out.append(c)
        return out

    monkeypatch.setattr(zipfile.ZipFile, "infolist", _forged_infolist)
    monkeypatch.setattr("app.ingestion.documents.MAX_OFFICE_UNZIPPED_BYTES", 50_000)

    with pytest.raises(DocumentTypeError, match="too large after decompression"):
        extract_document(raw_zip, "forged.docx")


# ==================== 7. US03 Forgot & Reset Password Full Flow ====================


def test_us03_forgot_and_reset_password_full_flow():
    sf = _sqlite_session_factory()
    store = PostgresAuthStore(sf)
    admin_u = store.register(email="admin@c27.vn", display_name="Admin", password="AdminPassword1!", role="ADMIN", trusted_role=True)
    staff_u = store.register(email="user1@c27.vn", display_name="User 1", password="OldPassword1!", role="USER", trusted_role=True)
    old_tok, _ = store.create_session(staff_u["user_id"])

    app = FastAPI()
    app.state.auth_store = store
    app.include_router(auth_api.router)

    def _current_user(req: Request):
        tok = auth_api.get_session_token(req)
        return store.resolve(tok)

    app.include_router(users_api.build_router(current_user=_current_user))
    auth_api.reset_login_rate_limit()
    client = TestClient(app)

    # 1. Yêu cầu quên mật khẩu cho email tồn tại và không tồn tại đều trả 200 như nhau
    r1 = client.post("/api/auth/forgot-password", json={"identifier": "user1@c27.vn"})
    r2 = client.post("/api/auth/forgot-password", json={"identifier": "nobody@c27.vn"})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["message"] == r2.json()["message"]

    # 2. Admin xem danh sách và cấp mã khôi phục 1 lần
    adm_tok, _ = store.create_session(admin_u["user_id"])
    adm_headers = {"Authorization": f"Bearer {adm_tok}"}
    reqs = client.get("/api/admin/users/reset-requests", headers=adm_headers)
    assert reqs.status_code == 200
    items = reqs.json()["requests"]
    assert len(items) == 1
    req_id = items[0]["request_id"]

    issued = client.post(f"/api/admin/users/reset-requests/{req_id}/issue", headers=adm_headers)
    assert issued.status_code == 200
    code = issued.json()["reset_code"]
    assert len(code) >= 8

    # 3. Nhập sai mã bị từ chối
    bad = client.post(
        "/api/auth/reset-password",
        json={"identifier": "user1@c27.vn", "reset_code": "WRONG-12345", "new_password": "NewPassword1!"},
    )
    assert bad.status_code == 400

    # 4. Nhập đúng mã -> đổi mật khẩu thành công và thu hồi phiên cũ
    ok = client.post(
        "/api/auth/reset-password",
        json={"identifier": "user1@c27.vn", "reset_code": code, "new_password": "NewPassword1!"},
    )
    assert ok.status_code == 200
    assert client.get("/api/auth/session", headers={"Authorization": f"Bearer {old_tok}"}).status_code == 401

    # 5. Dùng lại mã cũ thất bại 400
    reuse = client.post(
        "/api/auth/reset-password",
        json={"identifier": "user1@c27.vn", "reset_code": code, "new_password": "AnotherPassword1!"},
    )
    assert reuse.status_code == 400

    # 6. Đăng nhập mật khẩu mới thành công
    login_ok = client.post("/api/auth/login", json={"identifier": "user1@c27.vn", "password": "NewPassword1!"})
    assert login_ok.status_code == 200
    assert login_ok.json()["authenticated"] is True


# ==================== 8. Main App Audit Log, CSRF Guard & SourceTextRequest ====================


def test_main_audit_rules_csrf_guard_and_source_text_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_STORAGE_BACKEND", "file")
    monkeypatch.setenv("VECTOR_BACKEND", "disabled")
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("APP_ENV", "production")

    import importlib
    import app.main as main_mod
    importlib.reload(main_mod)

    # Kiểm tra SourceTextRequest giới hạn độ dài
    with pytest.raises(Exception):
        main_mod.SourceTextRequest(source_name="a.txt", text="x" * 2_000_001)
    assert main_mod.SourceTextRequest(source_name="a.txt", text="hop le").text == "hop le"

    # Kiểm tra danh sách _AUDITED đã bổ sung route cần thiết & loại bỏ rule chết GET library-quality
    patterns = [(m, p.pattern) for m, p, _ in main_mod._AUDITED]
    assert ("GET", r"^/api/studio/library-quality$") not in patterns
    assert any(m == "POST" and p.match("/api/chat/stream") for m, p, _ in main_mod._AUDITED)
    assert any(m == "POST" and p.match("/api/auth/login") for m, p, _ in main_mod._AUDITED)
    assert any(m == "POST" and p.match("/api/auth/register") for m, p, _ in main_mod._AUDITED)
    assert any(m == "GET" and p.match("/api/auth/oidc/google/callback") for m, p, _ in main_mod._AUDITED)
    assert any(m == "POST" and p.match("/api/runs/r1/cancel") for m, p, _ in main_mod._AUDITED)
    assert any(m == "POST" and p.match("/api/runs/r1/resume") for m, p, _ in main_mod._AUDITED)
    assert any(m == "POST" and p.match("/api/integrations/google-drive/config") for m, p, _ in main_mod._AUDITED)
    assert any(m == "PUT" and p.match("/api/auth/avatar") for m, p, _ in main_mod._AUDITED)

    # Kiểm tra CSRF Guard trên app.main
    client = TestClient(main_mod.app)
    r_cross_site = client.post(
        "/api/auth/logout",
        cookies={"session_token": "tok_dummy"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert r_cross_site.status_code == 403

    r_bad_origin = client.post(
        "/api/auth/logout",
        cookies={"session_token": "tok_dummy"},
        headers={"Origin": "https://evil.example.com"},
    )
    assert r_bad_origin.status_code == 403

    r_null_origin = client.post(
        "/api/auth/logout",
        cookies={"session_token": "tok_dummy"},
        headers={"Origin": "null"},
    )
    assert r_null_origin.status_code == 403

    # Bearer token không bị CSRF guard chặn
    r_bearer = client.post(
        "/api/auth/logout",
        headers={"Authorization": "Bearer tok_dummy", "Origin": "https://evil.example.com"},
    )
    assert r_bearer.status_code == 200


def test_resume_blocks_revoked_evidence_when_snap_sources_is_none_and_audit_log_writes_db(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_STORAGE_BACKEND", "file")
    monkeypatch.setenv("VECTOR_BACKEND", "disabled")
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))

    import importlib
    from app.research.checkpoint import commit_task_checkpoint
    from app.storage.postgres.models import StudioActivityRecord
    import app.main as main_mod
    importlib.reload(main_mod)

    sf = _sqlite_session_factory()
    store = PostgresAuthStore(sf)
    main_mod.app.state.session_factory = sf
    main_mod.app.state.auth_store = store
    auth_api.reset_login_rate_limit()

    client = TestClient(main_mod.app)
    # Đăng ký -> đăng nhập sai -> đăng nhập đúng -> xác nhận studio_activity ghi nhận đủ!
    reg = client.post("/api/auth/register", json={"email": "audit@c27.vn", "display_name": "Audit", "password": "Password123!"})
    assert reg.status_code == 201
    bad_login = client.post("/api/auth/login", json={"identifier": "audit@c27.vn", "password": "WrongPassword!"})
    assert bad_login.status_code == 401
    ok_login = client.post("/api/auth/login", json={"identifier": "audit@c27.vn", "password": "Password123!"})
    assert ok_login.status_code == 200
    uid = ok_login.json()["user"]["user_id"]
    tok = ok_login.json()["access_token"]

    with sf() as db:
        acts = db.query(StudioActivityRecord).filter(StudioActivityRecord.owner_user_id == uid).all()
    assert any(a.action == "Đăng ký tài khoản" and a.status == 201 for a in acts)
    assert any(a.action == "Đăng nhập" and a.status == 401 and a.target == "login_failed" for a in acts)
    assert any(a.action == "Đăng nhập" and a.status == 200 for a in acts)

    # Kiểm tra resume_run khi snap_sources is None nhưng verified_tasks từng dùng src_revoked đã bị thu hồi
    save_run_snapshot(
        sf,
        run_id="run_snap_none",
        owner_user_id=uid,
        space_id=None,
        conversation_id=None,
        attempt_no=1,
        snapshot={"query": "Tóm tắt nội dung", "source_ids": None},
    )
    commit_task_checkpoint(
        sf,
        run_id="run_snap_none",
        owner_user_id=uid,
        space_id=None,
        conversation_id=None,
        attempt_no=1,
        task_id="T1",
        status="COMPLETE",
        result_dict={"answer": "ok"},
        evidence_ids=["src_revoked_c0"],
        llm_calls_used=1,
        tokens_used=50,
    )
    monkeypatch.setattr(main_mod, "owner_source_store", lambda _u: SimpleNamespace(list_sources=lambda: []))
    res = client.post("/api/runs/run_snap_none/resume", headers={"Authorization": f"Bearer {tok}"})
    assert res.status_code == 403
    assert "SOURCE_ACCESS_REVOKED_ON_RESUME" in res.text
