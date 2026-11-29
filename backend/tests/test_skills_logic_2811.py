"""Đợt 1 (28/11): lỗi nghiệp vụ kỹ năng đã xác minh bằng chạy thật trên tài liệu mẫu."""
from pathlib import Path

from app.analysis.casework import _rule_text, numeric_verdict, overall_verdict
from app.analysis.domain_tools import _check_item, document_validity, eligibility_rules
from app.core.types import SourceChunk

SAMPLES = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples" / "mau"
EXCL = "Điều 5.2: Sinh viên có học phần dưới 5,0 trong học kỳ không được xét học bổng."


def test_exclusion_rule_is_decided_by_numbers():
    assert numeric_verdict(EXCL, "Điểm trung bình 3,4, rèn luyện 72, có một học phần đạt 4,8 điểm.") == "NOT_MET"
    assert numeric_verdict(EXCL, "Điểm trung bình 3,2, rèn luyện 70, mọi học phần từ 6,0 trở lên.") == "MET"
    assert numeric_verdict(EXCL, "Điểm trung bình 3,2.") is None  # tình huống không nói về học phần: không kết luận


def test_article_numbers_are_not_rule_numbers():
    assert "5.2" not in _rule_text(EXCL) and "5,0" in _rule_text(EXCL)


def test_one_failed_exclusion_makes_case_not_eligible():
    conds = [{"verdict": "MET"}, {"verdict": "NOT_MET"}]
    assert overall_verdict(conds) == "NOT_ELIGIBLE"


def test_eligibility_rules_keep_topic_and_flip_exclusions():
    rules = [
        {"label": "điểm trung bình học kỳ", "op": ">=", "value": 3.2, "_ctx": "Sinh viên được xét học bổng khi điểm trung bình học kỳ từ 3,2 trở lên"},
        {"label": "điểm học phần", "op": "<", "value": 5.0, "_ctx": "Sinh viên có học phần dưới 5,0 trong học kỳ không được xét học bổng."},
        {"label": "tín chỉ tối đa", "op": "<=", "value": 25.0, "_article": "Điều 2. Tín chỉ", "_ctx": "Mỗi học kỳ sinh viên đăng ký tối thiểu 14 tín chỉ, tối đa 25 tín chỉ."},
        {"label": "điểm học phần", "op": ">=", "value": 4.0, "_article": "Điều 3. Điểm học phần", "_ctx": "Học phần đạt khi điểm từ 4,0 trở lên."},
    ]
    kept = eligibility_rules(rules, "Điều kiện xét học bổng khuyến khích học tập")
    assert [(r["label"], r["op"], r["value"]) for r in kept] == [
        ("điểm trung bình học kỳ", ">=", 3.2), ("điểm học phần thấp nhất", ">=", 5.0)]


def test_exclusion_sentence_becomes_minimum_rule():
    from app.analysis.domain_tools import exclusion_rules
    text = (SAMPLES / "Quy_che_hoc_vu_MAU.md").read_text(encoding="utf-8")
    ev = [SourceChunk(chunk_id="src_hv_c0000", source_id="src_hv", source_name="hv", text=text, index=0)]
    got = [(r["label"], r["op"], r["value"]) for r in exclusion_rules(ev, "Điều kiện xét học bổng khuyến khích học tập")]
    assert got == [("học phần thấp nhất", ">=", 5.0)]


def test_faq_question_must_be_a_real_question():
    ev = [SourceChunk(chunk_id="src_aa_c0000", source_id="src_aa", source_name="nq", text="Nghỉ phép năm 12 ngày.", index=0)]
    by_id = {c.chunk_id: c for c in ev}
    assert _check_item("faq", {"question": "1", "answer": "12 ngày", "citation": "src_aa_c0000"}, ev, by_id) is None
    ok = _check_item("faq", {"question": "Nhân viên được nghỉ phép năm bao nhiêu ngày?", "answer": "12 ngày", "citation": "src_aa_c0000"}, ev, by_id)
    assert ok and ok["question"].startswith("Nhân viên")


def test_quiz_rejects_answer_when_another_option_matches_source_better():
    text = "Ràng buộc thực thể: khóa chính không được rỗng để xác định duy nhất mỗi bộ."
    ev = [SourceChunk(chunk_id="src_bb_c0000", source_id="src_bb", source_name="csdl", text=text, index=0)]
    by_id = {c.chunk_id: c for c in ev}
    raw = {"question": "Vì sao khóa chính không được rỗng?", "citation": "src_bb_c0000", "explanation": "",
           "options": ["Để xác định duy nhất mỗi bộ", "Để khóa chính không tồn tại", "Để tăng tốc truy vấn", "Để giảm dung lượng"]}
    assert _check_item("quiz", {**raw, "answer": 1}, ev, by_id) is None
    assert _check_item("quiz", {**raw, "answer": 0}, ev, by_id) is not None


def test_validity_contract_is_not_a_decision_and_issue_date_is_not_effective_date():
    docs = [(n, n, (SAMPLES / n).read_text(encoding="utf-8")) for n in ("Hop_dong_dich_vu_MAU.md", "Quy_che_hoc_vu_MAU.md")]
    out = {d["source_id"]: d for d in document_validity(docs)["documents"]}
    hd = out["Hop_dong_dich_vu_MAU.md"]
    assert hd["kind"] == "Hợp đồng" and "không phải văn bản quy phạm" in hd["status_note"]
    hv = out["Quy_che_hoc_vu_MAU.md"]
    assert hv["effective"] == "2025-09-01" and hv["issued"] is None


def test_missing_fact_never_becomes_eligible():
    conds = [{"condition": "Điểm tích lũy từ 2,0", "verdict": "MET", "case_fact": "2,5"},
             {"condition": "Không đang bị kỷ luật đình chỉ học tập", "verdict": "UNKNOWN", "case_fact": ""}]
    assert overall_verdict(conds) == "INSUFFICIENT_INFO"
    import app.analysis.casework as cw
    assert not hasattr(cw, "_deciding")  # bộ lọc từng biến "chưa biết" thành "đủ điều kiện"


def test_exclusion_looks_at_every_number():
    assert numeric_verdict(EXCL, "Có học phần 8,0 và một học phần 4,8.") == "NOT_MET"
    assert numeric_verdict(EXCL, "Có một học phần 8,0.") == "UNKNOWN"


def test_threshold_without_topic_word_in_its_sentence_is_kept():
    art = "Điều 6. Điều kiện tốt nghiệp. Tích lũy đủ tín chỉ, điểm trung bình tích lũy từ 2,0 trở lên."
    rules = [{"label": "tích lũy", "op": ">=", "value": 2.0, "_ctx": "điểm trung bình tích lũy từ 2,0 trở lên", "_article": art},
             {"label": "x", "op": ">=", "value": 5.0, "_ctx": "tốt nghiệp khi x từ 5,0", "_article": ""}]
    assert len(eligibility_rules(rules, "Điều kiện tốt nghiệp")) == 2


def test_version_pair_is_not_guessed_for_years_outside_library():
    from app.research.version_answer import pick_pair
    d = [("a", "QC_2024", "Số: 05/2024/QĐ-MA\nĐiều 1. A\nx"), ("b", "QC_2026", "Số: 12/2026/QĐ-MA\nthay thế 05/2024/QĐ-MA\nĐiều 1. A\ny")]
    assert pick_pair(d, "Quy chế 2023 khác gì so với 2025?") is None
    assert pick_pair(d, "2026 khác gì so với 2024?")


def test_article_lookup_uses_value_not_sentence_prefix():
    from app.analysis.domain_tools import _article_of
    text = "Điều 3. Điểm học phần\n1. Làm tròn đến một chữ số.\n2. Học phần đạt khi điểm từ 4,0 trở lên.\n\nĐiều 4. Cảnh báo học tập\n1. Bị cảnh báo khi điểm dưới 1,0."
    assert "Điều 3" in _article_of(4.0, text) and "Điều 4" in _article_of(1.0, text)
    assert _article_of(7.0, "cuối Điều trước: từ 7,0.\nĐiều 9. Khác\nx") == ""  # không rõ thuộc Điều nào: giữ ngưỡng
