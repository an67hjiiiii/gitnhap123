"""Phòng đối chứng: đọc kết quả đo đã ghi; chưa đo thì measured=false (không dựng số mặc định)."""
import json

import app.api.studio as studio
from tests.test_studio_api import client


def test_unmeasured_returns_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "DOI_CHUNG_DIR", tmp_path)
    r = client().get("/api/studio/doi-chung/summary")
    assert r.status_code == 200 and r.json() == {"measured": False}


def test_reads_summary_and_rejects_other_names(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "DOI_CHUNG_DIR", tmp_path)
    (tmp_path / "summary.json").write_text(json.dumps({"n_cases": 30}), encoding="utf-8")
    assert client().get("/api/studio/doi-chung/summary").json() == {"measured": True, "n_cases": 30}
    assert client().get("/api/studio/doi-chung/harness_user").status_code == 422  # không đọc tệp tùy ý
    assert client(logged_in=False).get("/api/studio/doi-chung/summary").status_code == 401
