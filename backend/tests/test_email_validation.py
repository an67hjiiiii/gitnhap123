"""Email lúc đăng ký/đăng nhập: chặn sai cú pháp và gõ nhầm miền phổ biến (gmaill.co), không chặn nhầm miền thật."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import reset_login_rate_limit, router
from app.auth.store import AuthStore
from app.storage.postgres.base import Base
from app.storage.postgres.runtime import PostgresAuthStore

TYPOS = {
    "a@gmaill.co": "a@gmail.com", "a@gmail.co": "a@gmail.com", "a@gmail.con": "a@gmail.com", "a@gmial.com": "a@gmail.com",
    "a@gamil.com": "a@gmail.com", "a@gnail.com": "a@gmail.com", "a@gmail.com.vn": "a@gmail.com", "a@yaho.com.vn": "a@yahoo.com.vn",
    "a@hotmial.com": "a@hotmail.com", "a@outlok.com": "a@outlook.com", "a@yahoo.co": "a@yahoo.com",
}
BAD_SYNTAX = ["a@", "@", "a@b", "a@@b.com", "a b@c.com", "a@b..com", "a@-b.com", "a@b.c", "a.@x.vn", "a..b@x.vn", "@gmail.com", "nguyễn@gmail.com", "a@gmail"]
GOOD = ["a@gmail.com", "A.B+c@Gmail.com", "nv@c27.local", "x@yahoo.com.vn", "x@yahoo.co.uk", "x@hotmail.fr", "x@mail.com", "x@ymail.com",
        "x@email.com", "x@grail.com", "sv@dtu.edu.vn", "x@mail.dtu.edu.vn", "x@example.test", "x@a-b.xn--p1ai"]


@pytest.fixture(params=["file", "sql"])
def client(request, tmp_path):
    reset_login_rate_limit()
    if request.param == "file":
        store = AuthStore(root=tmp_path)
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        event.listen(engine, "connect", lambda conn, _: conn.create_function("btrim", 1, lambda v: None if v is None else v.strip()))
        Base.metadata.create_all(engine)
        store = PostgresAuthStore(sessionmaker(engine, expire_on_commit=False))
    app = FastAPI()
    app.state.auth_store = store
    app.include_router(router)
    return TestClient(app)


def _register(client, email, **kw):
    return client.post("/api/auth/register", json={"email": email, "password": "matkhau-thu-1", **kw})


def test_register_refuses_typo_domain_and_suggests_fix(client):
    for email, fixed in TYPOS.items():
        r = _register(client, email)
        assert (r.status_code, fixed in r.json()["detail"]) == (400, True), email


def test_register_refuses_bad_syntax(client):
    for email in BAD_SYNTAX:
        assert _register(client, email).status_code == 400, email


def test_real_domains_register_and_login(client):
    for email in GOOD:
        assert _register(client, email).status_code == 201, email
        assert client.post("/api/auth/login", json={"identifier": email, "password": "matkhau-thu-1"}).status_code == 200, email


def test_login_and_forgot_password_point_out_typo_domain(client):
    r = client.post("/api/auth/login", json={"identifier": "a@gmaill.co", "password": "x"})
    assert r.status_code == 400 and "a@gmail.com" in r.json()["detail"]
    r = client.post("/api/auth/forgot-password", json={"identifier": "a@gmaill.co"})
    assert r.status_code == 400 and "a@gmail.com" in r.json()["detail"]


def test_old_account_with_typo_email_still_enters_by_username(client, monkeypatch):
    # tài khoản tạo trước khi có kiểm tra này không bị mất dữ liệu: vào bằng tên đăng nhập
    for module in ("app.auth.store", "app.storage.postgres.runtime"):
        monkeypatch.setattr(f"{module}.check_email", lambda _email: None)
    assert _register(client, "cu@gmaill.co", username="nguoicu").status_code == 201
    assert client.post("/api/auth/login", json={"identifier": "cu@gmaill.co", "password": "matkhau-thu-1"}).status_code == 400
    assert client.post("/api/auth/login", json={"identifier": "nguoicu", "password": "matkhau-thu-1"}).status_code == 200


def test_username_that_looks_like_a_domain_is_not_an_email(client):
    assert _register(client, None, username="gmail.co").status_code == 201
    assert client.post("/api/auth/login", json={"identifier": "gmail.co", "password": "matkhau-thu-1"}).status_code == 200
