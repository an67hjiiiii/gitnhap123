"""Đợt 3 checklist Non-AI (29/11): giới hạn tần suất, OIDC, độ dài chat, đọc tệp có giới hạn, SSRF ghim IP."""
import asyncio
import io

import pytest
from fastapi import HTTPException, UploadFile

from app.api.oidc import check_claims
from app.core.rate_limit import SlidingLimiter
from app.ingestion.remote import RemoteImportError, _pinned


def test_limiter_blocks_after_limit_and_caps_memory():
    lim = SlidingLimiter(2, 60, max_keys=5)
    lim.take("a")
    lim.take("a")
    with pytest.raises(HTTPException) as e:
        lim.take("a")
    assert e.value.status_code == 429 and "Retry-After" in e.value.headers
    for i in range(50):  # đổi khóa liên tục không làm phình bộ nhớ
        lim.hit(f"k{i}")
    assert len(lim) <= 5


def _claims(**extra):
    return {"iss": "https://idp.vn", "aud": "cid", "exp": 9e12, "nonce": "n", "email": "a@congty.vn", **extra}


def test_oidc_requires_verified_email_unless_domain_restricted():
    assert check_claims(_claims(email_verified=True), issuer="https://idp.vn", client_id="cid", nonce="n") == "a@congty.vn"
    with pytest.raises(ValueError):
        check_claims(_claims(), issuer="https://idp.vn", client_id="cid", nonce="n")  # thiếu claim: không tin
    with pytest.raises(ValueError):
        check_claims(_claims(email_verified="false"), issuer="https://idp.vn", client_id="cid", nonce="n")
    assert check_claims(_claims(), issuer="https://idp.vn", client_id="cid", nonce="n", allowed_domains=["congty.vn"]) == "a@congty.vn"


def test_upload_is_read_with_a_limit():
    from app.core.uploads import read_limited as _read_limited
    ok = UploadFile(io.BytesIO(b"x" * 1000), filename="a.txt")
    assert len(asyncio.run(_read_limited(ok, 2000, "quá lớn"))) == 1000
    big = UploadFile(io.BytesIO(b"x" * 3_000_000), filename="b.txt")
    with pytest.raises(HTTPException) as e:
        asyncio.run(_read_limited(big, 2_000_000, "quá lớn"))
    assert e.value.status_code == 413


def test_pinned_connection_blocks_private_targets():
    with pytest.raises(RemoteImportError):
        _pinned("http://localhost:8000/")
    assert _pinned("http://8.8.8.8/x") == ("http://8.8.8.8/x", {}, {})


def test_ip_limits_are_off_by_default_because_users_share_one_ip():
    from app.api.auth import _login_by_ip, _register_by_ip
    for lim in (_login_by_ip, _register_by_ip):
        for _ in range(200):
            lim.take("172.19.0.1")
        lim.clear()
