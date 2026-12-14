"""Kênh báo tức thì: đúng người liên quan nhận tín hiệu khi có thay đổi ở tổ chức; người ngoài và lượt hoàn tác thì không."""
import asyncio

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import events
from app.storage.postgres.models import OrgSourceShareRecord, UserRecord
from tests.test_org_api import _setup_company, _upload, env  # noqa: F401  (fixture)


@pytest.fixture()
def heard(env, monkeypatch):
    factory, u = env
    events.install(factory)
    got: list[set[str]] = []
    monkeypatch.setattr(type(events.hub), "active", property(lambda self: True))
    monkeypatch.setattr(events.hub, "publish", lambda ids: got.append(set(ids)))

    def during(fn):
        got.clear()
        res = fn()
        assert res is None or res.status_code == 200, res.text
        return set().union(*got)
    return factory, u, during


def test_moi_nguoi_moi_nhan_ngay(heard):
    factory, u, during = heard
    sp, kd, *_ = _setup_company(factory, u)
    body = {"kind": "USER", "email": "em@x.vn", "level": "STAFF", "department_id": kd}
    out = during(lambda: u["binh"].post(f"/api/org/spaces/{sp}/invites", json=body))
    assert {"em", "binh"} <= out and "dung" not in out
    inv = u["em"].get("/api/org/invites").json()[0]["invite_id"]
    assert {"binh", "an", "em"} <= during(lambda: u["em"].post(f"/api/org/invites/{inv}/accept"))


def test_doi_cap_bac_chia_se_thu_hoi_go_nguoi(heard):
    factory, u, during = heard
    sp, kd, *_ = _setup_company(factory, u)
    src = _upload(factory, "binh", "a.txt")
    assert "chi" in during(lambda: u["binh"].post(f"/api/org/spaces/{sp}/sources/{src}/publish",
                                                  json={"classification": "COMPANY", "department_id": kd}))
    assert "chi" in during(lambda: u["an"].patch(f"/api/org/spaces/{sp}/sources/{src}", json={"classification": "SECRET"}))
    assert {"an", "binh", "chi"} <= during(lambda: u["an"].patch(
        f"/api/org/spaces/{sp}/members/chi", json={"level": "MANAGER", "department_id": kd, "is_owner": False}))
    assert "chi" in during(lambda: u["an"].post(f"/api/org/spaces/{sp}/sources/{src}/shares", json={"user_id": "chi"}))
    with factory() as db:
        share = db.query(OrgSourceShareRecord).one().share_id
    assert "chi" in during(lambda: u["an"].delete(f"/api/org/spaces/{sp}/shares/{share}"))
    assert "chi" in during(lambda: u["an"].patch(f"/api/org/spaces/{sp}/sources/{src}", json={"classification": "COMPANY"}))
    assert {"chi", "an", "binh"} <= during(lambda: u["an"].delete(f"/api/org/spaces/{sp}/members/chi"))


def test_danh_dau_da_doc_va_hoan_tac_khong_bao(heard):
    factory, u, during = heard
    _setup_company(factory, u)
    assert during(lambda: u["an"].post("/api/org/notifications/read", json={"all": True})) == set()

    def rolled_back():
        with factory() as db:
            db.get(UserRecord, "an")
            events.touch(db, ["an"])
            db.rollback()
            db.commit()
    assert during(rolled_back) == set()


def test_dong_su_kien_va_don_nguoi_nghe(monkeypatch):
    monkeypatch.setattr(events, "PING_S", 0.02)

    async def run():
        stream = events.signals("an", lambda: False)
        assert await anext(stream) == ": ok\n\n"
        events.hub.publish(["binh"])
        events.hub.publish(["an"]); events.hub.publish(["an"])
        assert "event: change" in await anext(stream)
        rest = [x async for x in stream]  # phiên hết hạn: tự đóng sau 4 nhịp
        assert rest == [": ping\n\n"] * 3 and not events.hub.active
    asyncio.run(run())


def test_can_dang_nhap_va_cong_tac_tat(monkeypatch):
    def user(request):
        if "x-user" not in request.headers:
            raise HTTPException(401)
        return {"user_id": request.headers["x-user"]}
    app = FastAPI(); app.include_router(events.build_router(current_user=user))
    client = TestClient(app)
    assert client.get("/api/events").status_code == 401
    monkeypatch.setenv("REALTIME_EVENTS", "0")
    assert client.get("/api/events", headers={"x-user": "an"}).status_code == 204
