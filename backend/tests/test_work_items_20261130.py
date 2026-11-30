"""Việc cần xem xét tính từ tình trạng thật: xóa tài liệu là hết việc, đánh dấu rồi thì chuyển sang đã xử lý, đổi nội dung thì hiện lại."""
import re
from datetime import date
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from app.analysis.domain_tools import document_validity
from app.analysis import work_items as wi
from app.analysis.work_items import split_handled, work_items
from app.api.analysis import ReportKind, ReportMeta, WorkStateBody
from app.core.types import SourceChunk
from app.storage.postgres.models import Base

OLD = "Số: 12/2024/QĐ-MA\nQuyết định có hiệu lực từ ngày 01/01/2024.\nNhân viên phải gửi đơn nghỉ phép trước 3 ngày làm việc."
NEW = "Số: 15/2026/QĐ-MA\nQuyết định có hiệu lực từ ngày 01/01/2026 và thay thế Quyết định số 12/2024/QĐ-MA.\nNhân viên phải gửi đơn nghỉ phép trước 5 ngày làm việc."
A, B, C = "src_aaaaaaaaaaaaaaaa", "src_bbbbbbbbbbbbbbbb", "src_cccccccccccccccc"


def build(texts, quality=None):
    wi._cache.clear()
    by = {sid: [SourceChunk(f"{sid}_c0000", sid, f"{sid}.md", t, 0)] for sid, t in texts.items()}
    names = {sid: f"{sid}.md" for sid in texts}
    validity = document_validity([(s, names[s], t) for s, t in texts.items()], date(2026, 11, 30))["documents"]
    return work_items(quality or {"docs": [], "duplicates": []}, by, names, validity)


def test_thay_the_neu_dung_hai_tep_va_khong_bao_mau_thuan():
    items = build({A: OLD, B: NEW})
    assert [(i["kind"], i["source_ids"]) for i in items] == [("replace", [A, B])]


def test_xoa_tai_lieu_thi_het_viec():
    assert build({B: NEW}) == [] and build({}) == []


def test_mau_thuan_gom_theo_hai_tai_lieu():
    items = build({A: "Nhân viên phải gửi đơn nghỉ phép trước 3 ngày làm việc.", C: "Nhân viên phải gửi đơn nghỉ phép trước 7 ngày làm việc."})
    assert [(i["kind"], i["count"]) for i in items] == [("conflict", 1)]


def test_danh_dau_roi_thi_sang_da_xu_ly_con_viec_khac_van_mo():
    items = build({A: OLD, B: NEW}, {"docs": [{"source_id": C, "issues": [{"level": "high", "code": "garbled", "message": "Chữ bị vỡ."}]}], "duplicates": []})
    r = split_handled(items, {items[0]["key"]: "ignored", "conflict:khong:con": "done"})
    assert [i["kind"] for i in r["open"]] == ["quality"] and [i["state"] for i in r["handled"]] == ["ignored"]


def test_tai_lieu_doi_noi_dung_thi_viec_hien_lai():
    before = build({A: OLD, B: NEW})[0]["key"]
    assert build({C: OLD, B: NEW})[0]["key"] != before


def test_loi_nhe_va_ban_sao_khac_so_lieu_khong_thanh_viec():
    q = {"docs": [{"source_id": A, "issues": [{"level": "low", "code": "short", "message": "Ngắn."}]}],
         "duplicates": [{"a_id": A, "b_id": C, "score": 0.97, "numbers_differ": True}]}
    assert build({A: "Không có gì."}, q) == []


@pytest.mark.parametrize("key", ["x:1", "replace:", "conflict:a b", "quality:" + "a" * 300, "replace:a;DROP"])
def test_khoa_la_bi_chan(key):
    with pytest.raises(ValidationError):
        WorkStateBody(key=key, state="done")


def test_khoa_that_duoc_nhan():
    for i in build({A: OLD, B: NEW}):
        WorkStateBody(key=i["key"], state="ignored")


def test_doi_ten_khong_duoc_trong():
    with pytest.raises(ValidationError):
        ReportMeta(title="   ")
    assert ReportMeta(pinned=True).title is None


def test_bang_va_loai_ket_qua():
    assert "studio_work_item_states" in Base.metadata.tables and {"pinned", "source_ids"} <= set(Base.metadata.tables["studio_reports"].c.keys())
    assert "skill" in get_args(ReportKind)


def test_ban_cap_nhat_csdl_chi_them():
    text = (Path(__file__).resolve().parents[1] / "migrations/versions/20261130_20_work_items_and_reports.py").read_text(encoding="utf-8")
    up = text[text.index("def upgrade"):text.index("def downgrade")]
    assert not re.search(r"drop_|alter_column|DELETE", up)
