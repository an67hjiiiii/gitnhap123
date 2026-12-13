"""Sửa lỗi sau đợt dùng thử 28/11: câu so sánh hai bản, số liệu Nhà nước, cảnh báo "Điều 4.1", rà soát hợp đồng."""
from pathlib import Path

from app.analysis.domain_tools import clean_note, contract_detail_gap, rule_risks
from app.core.answer_checks import unsupported_numbers
from app.core.types import SourceChunk
from app.research.knowledge_source import is_volatile_figure_question
from app.research.product_intents import is_simple_project_question
from app.research.version_answer import answer, is_version_compare_question, pick_pair

SAMPLES = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples" / "mau"


def _doc(sid: str, name: str) -> tuple[str, str, str]:
    return sid, name, (SAMPLES / name).read_text(encoding="utf-8")


def test_version_question_answered_by_code():
    q = "Quy chế 2026 thay đổi những gì so với 2024?"
    assert is_version_compare_question(q)
    assert not is_version_compare_question("Nhân viên được nghỉ phép năm bao nhiêu ngày?")
    complex_task = "Rà soát hợp đồng bảo trì, đối chiếu với quy chế công tác phí 2026 nếu liên quan"
    assert not is_version_compare_question(complex_task)
    assert is_version_compare_question("Soạn thông báo về điểm mới của quy chế 2026 so với 2024", strict=False)
    assert not is_simple_project_question(q, [])  # không đi đường tắt một ý
    docs = [_doc("src_aa", "Quy_che_lam_viec_2024_MAU.md"), _doc("src_bb", "Quy_che_lam_viec_2026_MAU.md"),
            _doc("src_cc", "Hop_dong_dich_vu_MAU.md")]
    old, new = pick_pair(docs, q)
    assert (old[0], new[0]) == ("src_aa", "src_bb")
    chunks = {sid: [SourceChunk(chunk_id=f"{sid}_c0000", source_id=sid, source_name=n, text=t, index=0)] for sid, n, t in docs}
    text, cited = answer(old, new, chunks)
    for must in ("12 ngày", "14 ngày", "Thêm Điều 6. Làm việc từ xa", "Bỏ Điều 7. Khen thưởng", "400.000"):
        assert must in text
    assert "Điều 3" in text.split("Giữ nguyên:")[1]  # thời giờ làm việc không đổi
    assert set(cited) <= {"src_aa_c0000", "src_bb_c0000"}


def test_no_pair_means_no_code_answer():
    assert pick_pair([_doc("src_cc", "Hop_dong_dich_vu_MAU.md"), _doc("src_dd", "Noi_quy_lao_dong_MAU.md")], "khác gì so với bản cũ") is None


def test_official_figures_not_answered_from_memory():
    assert is_volatile_figure_question("Lương tối thiểu vùng I năm 2026 là bao nhiêu?")
    assert is_volatile_figure_question("Tỷ giá USD hiện nay")
    assert not is_volatile_figure_question("Nghỉ phép năm bao nhiêu ngày?")


def test_clause_numbers_are_not_flagged_as_figures():
    bad = unsupported_numbers("Được 14 ngày (Điều 4.1) và theo khoản 6.2 tối đa 2 ngày, phạt 0,2%.", "14 ngày phép, tối đa 2 ngày")
    assert bad == ["0.2"]


def test_contract_checklist_detail_and_clean_note():
    text = (SAMPLES / "Hop_dong_dich_vu_MAU.md").read_text(encoding="utf-8")
    assert contract_detail_gap("HD-TH1", text) == "Có tên và người đại diện các bên nhưng không ghi địa chỉ."
    assert contract_detail_gap("HD-TH2", text).startswith("Có nêu thời điểm hiệu lực nhưng không thấy phần chữ ký")
    assert contract_detail_gap("HD-TH2", text + "\nĐẠI DIỆN BÊN A (ký, ghi rõ họ tên)") is None
    assert clean_note("Điều 3 (src_4a25731ae88d278c_c0002) đủ theo yêu cầu BLDS398-c.") == "Điều 3 đủ."


def test_contract_rules_catch_service_contract_risks():
    text = (SAMPLES / "Hop_dong_dich_vu_MAU.md").read_text(encoding="utf-8")
    risks = rule_risks([SourceChunk(chunk_id="src_cc_c0000", source_id="src_cc", source_name="hd", text=text, index=0)])
    by_quote = {r["quote"]: r["level"] for r in risks}
    assert by_quote["Bên A chỉ được chấm dứt khi Bên B đồng ý."] == "HIGH"
    assert any("Thời gian khắc phục do Bên B quyết định" in q and lv == "HIGH" for q, lv in by_quote.items())
    assert any("100%" in q for q in by_quote)
    assert any("Tòa án nhân dân nơi Bên B" in q for q in by_quote)


def test_invented_dates_and_contacts_are_flagged():
    from app.core.answer_checks import unsupported_identifiers
    src = "Quy chế có hiệu lực từ ngày 01/02/2026. Ngày 05 tháng 01 năm 2026."
    assert unsupported_identifiers("Cập nhật trước ngày 15/01/2026, liên hệ hr@minhan.com.", src) == ["15/01/2026", "hr@minhan.com"]
    assert unsupported_identifiers("Hiệu lực 1/2/2026, ký ngày 05/01/2026.", src) == []


def test_pick_pair_uses_named_document_numbers_not_years_in_amended_text():
    """Hỏi 3 nghị định lương tối thiểu từng bị ghép nhầm sang cặp Luật GDĐT 2005/2023 (văn bản hợp nhất nhắc 2024–2026)."""
    from app.research.version_answer import pick_pair
    docs = [
        ("s05", "C02_Luat_Giao_dich_dien_tu_2005_51-2005-QH11.pdf", "Số: 51/2005/QH11 LUẬT GIAO DỊCH ĐIỆN TỬ"),
        ("s23", "C03_Luat_Giao_dich_dien_tu_2023_VBHN_36-VBHN-VPQH_2026.pdf",
         "Luật Giao dịch điện tử số 20/2023/QH15 hiệu lực 01/7/2024, sửa đổi bởi Luật 60/2024/QH15, 116/2025/QH15. Thay thế Luật Giao dịch điện tử số 51/2005/QH11"),
        ("n74", "C05_Nghi_dinh_74-2024-ND-CP_Luong_toi_thieu_vung.pdf", "Số: 74/2024/NĐ-CP mức lương tối thiểu"),
        ("n293", "C06_Nghi_dinh_293-2025-ND-CP_Luong_toi_thieu_vung_2026.pdf", "Số: 293/2025/NĐ-CP mức lương tối thiểu"),
    ]
    three = "Mức lương tối thiểu vùng I thay đổi thế nào qua Nghị định 74/2024/NĐ-CP, Nghị định 293/2025/NĐ-CP và Nghị định 399/2026/NĐ-CP?"
    assert pick_pair(docs, three) is None
    two = "Nghị định 293/2025/NĐ-CP thay đổi gì so với Nghị định 74/2024/NĐ-CP?"
    old, new = pick_pair(docs, two)
    assert (old[0], new[0]) == ("n74", "n293")


def test_unsupported_identifiers_accepts_year_split_by_pdf_extraction():
    from app.core.answer_checks import unsupported_identifiers
    src = "Nghị định này có hiệu lực thi hành từ ngày 01 tháng 01 năm 202 7."
    assert unsupported_identifiers("Áp dụng từ 01/01/2027.", src) == []
    assert unsupported_identifiers("Áp dụng từ 01/01/2028.", src) == ["01/01/2028"]
