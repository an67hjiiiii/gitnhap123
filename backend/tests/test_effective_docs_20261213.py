"""Hai bản của cùng một quy chế: trả lời theo bản đang áp dụng (13/12: 7% áp dụng từ 01/12, 8% từ 12/12)."""
from datetime import date

from app.core.types import SourceChunk
from app.research.effective_docs import add_version_note, current_versions
from app.research.version_answer import pick_pair

BODY = ("QUY CHẾ CHIẾT KHẤU VÀ THẨM QUYỀN PHÊ DUYỆT\nThông tin kiểm soát | Nội dung\nMã văn bản / phiên bản | OQ_07 / 3.0\n"
        "Ngày lập / kỳ áp dụng | {made} | {start}–31/12/2026\nĐơn vị phụ trách | Ban giám đốc\nĐiều 2. Căn cứ tính hạn mức\n"
        "Giá trị xét hạn mức là tổng tiền hàng trước chiết khấu, thuế và phí vận chuyển.\nTừ 5.000.000 đến dưới 20.000.000 đồng | {rate}")
TODAY = date(2026, 12, 13)
ASK = "Khách xin giảm giá cho đơn 5.180.000 đồng, theo quy chế được giảm tối đa bao nhiêu?"


def doc(sid, name, text):
    return SourceChunk(f"src_{sid}_c0000", f"src_{sid}", name, text, 0)


OLD = doc("aa", "OQ_07_Quy_che_chiet_khau_va_tham_quyen.docx", BODY.format(made="11/12/2026", start="01/12/2026", rate="7%"))
NEW = doc("bb", "OQ_11_Quy_che_chiet_khau_va_tham_quyen.docx", BODY.format(made="12/12/2026", start="12/12/2026", rate="8%"))
PRICE = doc("cc", "OQ_02_Bang_gia.docx", "BẢNG GIÁ BÁN\nMã văn bản / phiên bản | OQ_02 / 3.0\nNgày lập / kỳ áp dụng | 11/12/2026 | 01/12/2026–31/12/2026\nG01 | Giấy A4 | Ram | 69.000")


def dropped(query, docs=(OLD, NEW, PRICE), today=TODAY):
    return current_versions(query, list(docs), today)["dropped"]


def test_latest_version_in_force_is_used_and_shown():
    v = current_versions(ASK, [OLD, NEW, PRICE], TODAY)
    assert v["dropped"] == ["src_aa"]
    note = add_version_note("Tối đa 8%.\n\nNguồn: [src_bb_c0000]", v, {"src_bb"})
    assert "áp dụng từ 12/12/2026 (OQ_11_" in note and "bản cũ: OQ_07_" in note and note.endswith("Nguồn: [src_bb_c0000]")
    assert add_version_note("Giá 69.000 đ.", v, {"src_cc"}) == "Giá 69.000 đ."  # câu trả lời không dùng quy chế thì không ghi


def test_version_follows_the_day_asked_and_the_future_one_waits():
    assert dropped("Đơn ngày 05/12/2026 được giảm tối đa bao nhiêu?") == ["src_bb"]
    assert dropped(ASK, today=date(2026, 12, 10)) == ["src_bb"]  # bản 12/12 chưa tới ngày áp dụng
    assert current_versions(ASK, [OLD, NEW], date(2026, 12, 10))["notes"][0]["pending"][0]["start"] == "12/12/2026"


def test_both_versions_stay_when_the_user_wants_them():
    assert dropped("So sánh quy chế chiết khấu bản cũ và bản mới") == []
    assert dropped("Trong tệp OQ_07_Quy_che_chiet_khau_va_tham_quyen, mức tối đa là bao nhiêu?") == []
    assert dropped(ASK, [OLD, PRICE]) == []  # không được xem bản mới thì không đoán
    docs = [(c.source_id, c.source_name, c.text) for c in (NEW, OLD, PRICE)]
    assert [d[0] for d in pick_pair(docs, "Quy chế mới thay đổi gì so với bản cũ?")] == ["src_aa", "src_bb"]


def test_same_template_contracts_are_not_versions():
    text = "HỢP ĐỒNG LAO ĐỘNG\nThời gian áp dụng | {d}\nNgười lao động và người sử dụng lao động thỏa thuận các điều khoản sau"
    a, b = doc("dd", "HD_A.docx", text.format(d="01/01/2026")), doc("ee", "HD_B.docx", text.format(d="01/06/2026"))
    assert dropped("Lương của A là bao nhiêu?", [a, b]) == []


def test_numbered_law_replaced_by_a_newer_one():
    a = doc("ff", "74-2024-ND-CP.pdf", "NGHỊ ĐỊNH\nSố: 74/2024/NĐ-CP\nNghị định này có hiệu lực từ ngày 01/07/2024. Vùng I 4.960.000")
    b = doc("99", "293-2025-ND-CP.pdf", "NGHỊ ĐỊNH\nSố: 293/2025/NĐ-CP\nCó hiệu lực từ ngày 01/01/2026, thay thế Nghị định số 74/2024/NĐ-CP. Vùng I 5.310.000")
    assert dropped("Lương tối thiểu vùng I là bao nhiêu?", [a, b]) == ["src_ff"]
    assert dropped("Lương tối thiểu vùng I năm 2025 là bao nhiêu?", [a, b]) == []
    assert dropped("Nghị định 74/2024/NĐ-CP quy định vùng I bao nhiêu?", [a, b]) == []


def test_version_compare_shows_the_changed_line():
    from app.research.version_answer import answer
    docs = [(c.source_id, c.source_name, c.text) for c in (OLD, NEW)]
    text, _ = answer(docs[0], docs[1], {"src_aa": [OLD], "src_bb": [NEW]})
    assert "| 7%” → “" in text and "| 8%”" in text
