"""13/12: lỗi gốc của 16 kỹ năng và Hồ sơ / Mâu thuẫn / So sánh, tìm ra khi chạy thật bộ tài liệu thử (scripts/qa/bo_thu)."""
import asyncio
import io

import pytest
from docx import Document

from app.analysis import casework, consistency, domain_tools as dt, insights, req_quality
from app.analysis.quantities import bounds, facts
from app.core.types import SourceChunk
from app.ingestion.documents import extract_document

NOI_QUY = """## Điều 2. Đơn xin nghỉ phép
1. Đơn xin nghỉ phép phải gửi trước ít nhất 3 ngày làm việc.
2. Số ngày xin nghỉ không được vượt quá số ngày phép còn lại.
3. Đơn nghỉ dưới 5 ngày do Trưởng phòng duyệt. Đơn nghỉ từ 5 ngày trở lên do Giám đốc duyệt.
## Điều 3. Tạm ứng
1. Mỗi lần tạm ứng không quá 30.000.000 đồng.
2. Khoản tạm ứng dưới 10.000.000 đồng do Trưởng phòng duyệt. Khoản tạm ứng từ 10.000.000 đồng trở lên do Kế toán trưởng duyệt.
## Điều 4. Mua sắm
1. Đề nghị mua sắm từ 20.000.000 đồng trở lên phải kèm ít nhất 3 báo giá.
2. Đề nghị mua sắm dưới 20.000.000 đồng do Trưởng phòng Hành chính duyệt. Đề nghị mua sắm từ 20.000.000 đồng trở lên do Giám đốc duyệt.
## Điều 5. Làm thêm giờ
1. Tổng số giờ làm thêm tối đa 40 giờ mỗi tháng.
2. Trưởng phòng duyệt đề nghị làm thêm giờ trước khi thực hiện."""
RULES = [SourceChunk("c1", "s1", "noi_quy.docx", NOI_QUY, 0)]


class Silent:
    """Mô hình không liệt kê được gì: phần có con số vẫn phải đúng nhờ mã cố định."""
    async def generate(self, *, system, user, **_):
        return type("R", (), {"text": '{"conditions":[],"note":""}', "usage": None})()


def docx(build) -> str:
    d, out = Document(), io.BytesIO()
    build(d)
    d.save(out)
    return extract_document(out.getvalue(), "a.docx").text


def test_word_lists_from_styles_keep_bullets_and_numbers():
    def build(d):
        d.add_heading("Thuật ngữ", 2)
        d.add_paragraph("Đơn gấp: giao trong 24 giờ.", style="List Bullet")
        d.add_paragraph("Lập phiếu", style="List Number")
        d.add_paragraph("Duyệt phiếu", style="List Number")
    assert docx(build).split("\n\n") == ["## Thuật ngữ", "- Đơn gấp: giao trong 24 giờ.", "1. Lập phiếu", "2. Duyệt phiếu"]


@pytest.mark.parametrize("text,value,unit", [("Số tiền tạm ứng (đồng): 15.000.000", 15e6, "dong"), ("xin 12 triệu", 12e6, "dong"),
                                              ("Điểm trung bình học kỳ 3,45", 3.45, "diem"), ("đăng ký 18 tín chỉ", 18, "tin chi")])
def test_facts_read_vietnamese_numbers_and_units(text, value, unit):
    f, = facts(text)
    assert (f.value, f.unit) == (value, unit)


def test_dates_codes_and_article_numbers_are_not_quantities():
    assert facts("Ngày 20/11/2026 theo Điều 5, mẫu MS-01, năm học 2026 - 2027") == []
    assert [(b.op, b.value, b.unit) for b in bounds("Khoản chi từ 5 triệu đến 50 triệu đồng")] == [(">=", 5e6, "dong"), ("<=", 5e7, "dong")]


@pytest.mark.parametrize("rule,case,verdict", [
    ("Số tín chỉ đăng ký trong học kỳ từ 15 tín chỉ trở lên.", "Điểm trung bình học kỳ 3,45; đăng ký 18 tín chỉ.", "MET"),
    ("Số tín chỉ đăng ký trong học kỳ từ 15 tín chỉ trở lên.", "Điểm trung bình học kỳ 3,45.", None),  # không lấy điểm ra so với tín chỉ
    ("Mỗi lần tạm ứng không quá 30.000.000 đồng.", "Số tiền tạm ứng (đồng): 35.000.000", "NOT_MET"),
    ("Số ngày xin nghỉ không được vượt quá số ngày phép còn lại.", "Số ngày xin nghỉ: 5; Số ngày phép còn lại: 3", "NOT_MET"),
    ("Đơn xin nghỉ phép phải gửi trước ít nhất 3 ngày làm việc.", "Số ngày xin nghỉ: 6; Gửi đơn trước (ngày làm việc): 2", "NOT_MET"),
])
def test_numeric_verdict_picks_the_right_number(rule, case, verdict):
    assert casework.numeric_verdict(rule, case) == verdict


@pytest.mark.parametrize("request_,who", [
    ("Đơn nghỉ phép. Số ngày xin nghỉ: 6; Gửi đơn trước (ngày làm việc): 2", "Giám đốc"), ("Đơn tạm ứng. Số tiền tạm ứng (đồng): 8.000.000", "Trưởng phòng"),
    ("Đơn tạm ứng. Số tiền tạm ứng (đồng): 15.000.000", "Kế toán trưởng"), ("Đơn mua sắm. Giá trị (đồng): 12 triệu", "Trưởng phòng Hành chính"),
    ("Đơn làm thêm giờ. Số giờ: 10", "Trưởng phòng"), ("Tạm ứng 30 triệu ai ký?", "Kế toán trưởng")])
def test_approver_by_days_money_and_kind(request_, who):
    assert dt.approver_by_rule(request_, NOI_QUY)[0] == who


@pytest.mark.parametrize("kind,case,overall", [
    ("nghỉ phép", "Số ngày xin nghỉ: 6; Gửi đơn trước (ngày làm việc): 2; Số ngày phép còn lại: 8", "NOT_ELIGIBLE"),
    ("nghỉ phép", "Số ngày xin nghỉ: 2; Gửi đơn trước (ngày làm việc): 5; Số ngày phép còn lại: 8", "ELIGIBLE"),
    ("mua sắm", "Giá trị (đồng): 50.000.000; Hạng mục: Máy tính", "INSUFFICIENT_INFO"),
    ("mua sắm", "Giá trị (đồng): 50.000.000; Số báo giá kèm theo: 3", "ELIGIBLE"),
    ("mua sắm", "Giá trị (đồng): 12.000.000; Hạng mục: Máy in", "ELIGIBLE"),  # quy định 3 báo giá chỉ áp từ 20 triệu
    ("làm thêm giờ", "Số giờ: 10; Tổng giờ làm thêm trong tháng: 45", "NOT_ELIGIBLE")])
def test_request_check_does_not_depend_on_the_model(kind, case, overall):
    question = f"Đơn {kind} này có đáp ứng điều kiện theo quy định không?"
    out = asyncio.run(casework.check_conditions(Silent(), question, case, RULES, kind))
    assert out["overall"] == overall and all(c["case_fact"] for c in out["conditions"])


def test_procedure_not_in_document_returns_no_steps():
    out = asyncio.run(casework.extract_procedure(Silent(), "Quy trình tuyển dụng nhân sự", RULES))
    assert out["steps"] == [] and "không nói tới quy trình này" in out["note"]


def test_faq_uses_document_wording_when_model_writes_broken_or_bare_numbers():
    src = SourceChunk("s_c0002", "s", "a.docx", "Nhân viên được hỗ trợ 50% học phí khóa học chuyên môn, tối đa 5.000.000 đồng mỗi năm.", 0)
    for answer in ("50% học phí, tối đa 5.000.0.000 đồng mỗi năm (c0002)", "5.000.000"):
        item = dt._check_item("faq", {"question": "Học phí khóa học chuyên môn được hỗ trợ tối đa bao nhiêu mỗi năm?", "answer": answer, "citation": "s_c0002"}, [src], {"s_c0002": src})
        assert item["answer"] == src.text
    assert dt._check_item("faq", {"question": "Phụ cấp gửi xe bao nhiêu?", "answer": "35.020 đồng một ngày", "citation": "s_c0002"}, [src], {"s_c0002": src}) is None


def test_permission_conflict_is_found_and_confirmed():
    a = SourceChunk("a", "a", "a.docx", "Nhân viên không được mang máy tính của công ty về nhà.", 0)
    b = SourceChunk("b", "b", "b.docx", "Nhân viên được mang máy tính của công ty về nhà khi có việc gấp.", 0)
    pair, = consistency.candidate_pairs(consistency.extract_statements([a, b]))
    assert pair["reason"] == "negation_differs" and consistency.unconfirmed_reason("", "", a.text, b.text) is None
    assert consistency.unconfirmed_reason("", "", a.text, "Nhân viên được nghỉ 12 ngày phép.") == "non_numeric_unverified"


def test_long_first_document_does_not_hide_the_second():
    long = SourceChunk("a", "a", "a.docx", "\n".join(f"Khoản mục số {i} phải được kiểm tra trước ngày {i} hằng tháng." for i in range(1, 600)), 0)
    short = SourceChunk("b", "b", "b.docx", "Đơn xin nghỉ phép phải gửi trước ít nhất 5 ngày làm việc.", 0)
    assert any(s.source_id == "b" for s in consistency.extract_statements([long, short]))


def test_contact_lines_are_not_glossary_and_title_is_not_an_obligation():
    defined, _ = insights.glossary_candidates("- Đơn gấp: đơn hàng phải giao trong vòng 24 giờ.\n- Quỹ công đoàn: số tài khoản 0041000123456 tại Đà Nẵng")
    assert [t["term"] for t in defined] == ["Đơn gấp"]
    assert req_quality.obligations("Tìm kiếm sản phẩm\nHệ thống phải trả kết quả nhanh.") == ["Hệ thống phải trả kết quả nhanh"]


def test_document_text_undoes_chunk_repetition():
    from app.retrieval.text import document_text, make_chunks
    clauses = "\n\n".join(f"{i}. Thuật ngữ số {i} là khái niệm dùng trong văn bản này và được giải thích đầy đủ để người đọc hiểu đúng nghĩa." for i in range(1, 40))
    long_line = " ".join(f"Câu thứ {i} nêu một quy định riêng của trường." for i in range(1, 80))
    text = f"## Điều 1. Giải thích từ ngữ\n\n{clauses}\n\n## Điều 2. Quy định chung\n\n{long_line}\n\n## Điều 3. Hiệu lực\n\nCó hiệu lực từ ngày ký."
    chunks = make_chunks("a.docx", text)
    assert len(chunks) > 5
    back = document_text(chunks)
    assert back.split() == text.split()
    assert [a["number"] for a in dt.split_articles("a.docx", back)] == ["1", "2", "3"]


def test_subject_missing_from_rules_is_no_rule():
    out = asyncio.run(casework.check_conditions(Silent(), "Đơn công tác này có đáp ứng không?", "Số ngày: 3", RULES, "công tác nước ngoài"))
    assert out["overall"] == "NO_RULE"


def test_second_limit_in_one_sentence_keeps_the_name():
    rule = "Số giờ làm thêm không quá 50% số giờ làm việc bình thường trong 01 ngày; không quá 40 giờ trong 01 tháng và không quá 200 giờ trong 01 năm."
    assert casework.numeric_verdict(rule, "Số giờ: 5; Tổng giờ làm thêm trong tháng: 50") == "NOT_MET"


def test_download_note_is_not_issue_date():
    doc = "Nguồn: trang công khai. Tải ngày 21/11/2026.\nSố: 51/2005/QH11\nHà Nội, ngày 29 tháng 11 năm 2005\nLUẬT\nCăn cứ Hiến pháp đã được sửa đổi, bổ sung theo Nghị quyết số 51/2001/QH10"
    item, = dt.document_validity([("a", "luat.docx", doc)])["documents"]
    assert item["issued"] == "2005-11-29" and item["amends"] == [] and item["references"] == ["51/2001/QH10"]


def test_statements_join_wrapped_pdf_lines_and_skip_signing_dates():
    chunk = SourceChunk("a", "a", "a.pdf", "Hà Nội, ngày 17 tháng 4 năm 2023\nBên kiểm soát phải thông báo vi phạm cho cơ quan\nchuyên trách trong vòng 72 giờ kể từ khi phát hiện.", 0)
    assert [s.text for s in consistency.extract_statements([chunk])] == ["Bên kiểm soát phải thông báo vi phạm cho cơ quan chuyên trách trong vòng 72 giờ kể từ khi phát hiện."]


def test_percent_rule_without_percent_in_case_is_unknown():
    class Guess:
        async def generate(self, **_):
            return type("R", (), {"usage": None, "text": '{"note":"","conditions":[{"condition":"Số giờ làm thêm không quá 50% số giờ làm việc bình thường trong ngày","citation":"p","case_fact":"Số giờ: 5","reason":"","verdict":"MET"}]}'})()
    src = [SourceChunk("p", "p", "a.docx", "Số giờ làm thêm không quá 50% số giờ làm việc bình thường trong ngày.", 0)]
    out = asyncio.run(casework.check_conditions(Guess(), "Đơn làm thêm giờ có đáp ứng không?", "Số giờ: 5", src, "làm thêm giờ"))
    assert [c["verdict"] for c in out["conditions"]] == ["UNKNOWN"]


def _judge(title, body, text, cite, chunks):
    from app.analysis.traceability import Requirement, check_requirement

    class Model:
        async def generate(self, **_):
            return type("R", (), {"usage": None, "text": '{"status":"COVERED","citations":["%s"],"covered_points":["x"],"missing_points":[],"note":"%s"}' % (cite, text)})()
    return asyncio.run(check_requirement(Model(), Requirement("R1", title, body, [], "database"), chunks))


def test_traceability_repairs_wrong_citation_and_reports_absent_action():
    chunks = [SourceChunk("a", "a", "tk.docx", "API DELETE /v1/appointments/{id} cho phép bệnh nhân hủy lịch. Mã OTP gồm 6 chữ số.", 0),
              SourceChunk("b", "a", "tk.docx", "Tác vụ nền gửi tin nhắn nhắc lịch trước giờ khám 24 giờ.", 1)]
    out = _judge("Nhắc lịch", "Hệ thống phải gửi tin nhắn nhắc lịch trước giờ khám 24 giờ.", "ok", "a", chunks)
    assert (out["status"], out["citations"], out["flags"]) == ("COVERED", ["b"], ["citation_corrected"])
    out = _judge("Bảo mật", "Hệ thống phải mã hóa số điện thoại của bệnh nhân khi lưu trữ.", "ok", "a", chunks)
    assert out["status"] == "MISSING" and "mã hóa" in out["note"]


def test_tieu_chi_khong_co_chu_de_nao_trong_tai_lieu():
    from app.analysis.traceability import absent_topics
    doc = "Mục tiêu: gặp 8 doanh nghiệp. Tổng kinh phí dự kiến 45 triệu. Nguồn kinh phí: khoa. Phân công: thầy Hòa. Truyền thông trước 3 tuần. Ngày 20/03."
    assert absent_topics("Có phương án y tế và an toàn cho người tham dự", doc) == (["y tế", "an toàn"], 2)
    for ok in ("Có nêu mục tiêu của sự kiện", "Có phân công người phụ trách từng việc", "Có kế hoạch truyền thông trước sự kiện", "Có ghi ngày, giờ và địa điểm tổ chức",
               "Có dự trù tổng kinh phí và nguồn kinh phí"):
        absent, total = absent_topics(ok, doc)
        assert len(absent) < total, ok


def test_tra_cuu_chi_dap_con_so_thi_dua_nguyen_cau():
    import asyncio
    from types import SimpleNamespace

    from app.analysis.domain_tools import lookup_articles, split_articles

    class Fake:
        async def generate(self, system, user):
            return SimpleNamespace(text='{"answer":"25","articles":["A1"]}', usage=None, input_tokens=0, output_tokens=0)

    arts = split_articles("qc.docx", "Điều 3. Đăng ký học phần\n1. Mỗi học kỳ đăng ký tối đa 25 tín chỉ.\n2. Được rút học phần trong 4 tuần đầu.")
    r = asyncio.run(lookup_articles(Fake(), "Mỗi học kỳ đăng ký tối đa bao nhiêu tín chỉ?", arts))
    assert "25 tín chỉ" in r["answer"] and r["cited"]


def test_cau_giai_thich_khop_ket_luan():
    from app.analysis.casework import _summary
    from app.analysis.domain_tools import clean_note
    met = {"condition": "Nghỉ không quá số phép còn lại.", "verdict": "MET", "case_fact": "còn 8"}
    late = {"condition": "Gửi trước ít nhất 3 ngày làm việc.", "verdict": "NOT_MET", "case_fact": "gửi trước 2 ngày"}
    assert _summary([met, late]) == "Không đạt: Gửi trước ít nhất 3 ngày làm việc (tình huống nêu: gửi trước 2 ngày)."
    assert _summary([met, met]) == "Đạt cả 2 điều kiện liên quan."
    assert clean_note("Thiết kế không đề cập đến địa điểm.") == "Hợp đồng không đề cập đến địa điểm."
    assert clean_note("Hợp đồng thiết kế có nêu giá.") == "Hợp đồng thiết kế có nêu giá."
