"""Lỗi tìm thấy khi rà bản vá 29/11."""
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.storage.postgres.base import Base
from app.storage.postgres.models import UserRecord
from app.storage.postgres.runtime import PostgresAuthStore


def test_nginx_giu_cong_trong_host_de_lop_csrf_so_duoc_origin():
    conf = (Path(__file__).parents[2] / "frontend/nginx.conf").read_text(encoding="utf-8")
    assert "proxy_set_header Host $http_host;" in conf


def test_yeu_cau_quen_mat_khau_lap_lai_khong_huy_ma_da_cap():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    event.listen(engine, "connect", lambda c, _: c.create_function("btrim", 1, lambda v: None if v is None else v.strip()))
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory.begin() as s:
        s.add_all([UserRecord(user_id=u, email=f"{u}@x.vn", display_name=u, password_hash="x") for u in ("an", "qt")])
    store = PostgresAuthStore(factory)
    req = store.request_password_reset("an@x.vn")
    _, code = store.admin_issue_reset_code(req["request_id"], actor_id="qt")
    assert store.request_password_reset("an@x.vn")["request_id"] == req["request_id"]
    assert store.complete_password_reset(identifier="an@x.vn", reset_code=code, new_password="MatKhauMoi1!")["user_id"] == "an"
