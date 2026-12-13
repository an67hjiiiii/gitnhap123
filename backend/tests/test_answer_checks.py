"""Hậu kiểm câu trả lời ô chat (21/11): máy tính thay phép tính, cảnh báo số không có trong nguồn, dọn rác trình bày."""
from app.core.answer_checks import apply_calc, clean, finish, unsupported_numbers


def test_calc_overtime_example_from_demo():
    # câu sai trong kịch bản demo: 12 triệu, 26 công, 4 giờ ngày thường (150%) + 8 giờ ngày nghỉ (200%)
    out = apply_calc("Tổng = [[= 12.000.000/26/8*4*1,5 + 12000000/26/8*8*2 ]] đồng")
    assert out == "Tổng = **1.269.230,77** đồng"


def test_calc_rejects_code_and_keeps_text():
    assert apply_calc("[[= __import__('os') ]]") == "[[= __import__('os') ]]"  # không khớp mẫu số: để nguyên, không chạy
    assert apply_calc("[[= 2**999999 ]]") == "2**999999"  # lũy thừa không được phép (tránh treo máy)
    assert apply_calc("[[= 1/0 ]]") == "1/0"


def test_unsupported_numbers_flag_invented_retirement_ages():
    evidence = "đủ 62 tuổi đối với lao động nam vào năm 2028 và đủ 60 tuổi đối với lao động nữ vào năm 2035; 03 tháng, 04 tháng"
    answer = "Nam 60 tuổi, nữ 50 tuổi; tăng lên 65 tuổi vào năm 2029. Nam 62 tuổi năm 2028."
    assert unsupported_numbers(answer, evidence) == ["2029", "50", "65"]


def test_numbers_in_calc_and_list_markers_are_not_flagged():
    answer = "1. Lương giờ = [[= 12000000/26/8 ]] đồng\n2. Theo Điều 98 (Bo luat · đoạn 90)"
    assert unsupported_numbers(answer, "Điều 98 lương 150%") == []


def test_finish_cleans_junk_and_warns():
    text, bad = finish("Được nghỉ 12 ngày, sai 99 ngày.\n\n| Mục | Chunk ID |\n|---|---|\n\nCác chunk ID liên quan:\n(src_ab · đoạn 1)", "nghỉ 12 ngày")
    assert "Các chunk ID" not in text and "| Nguồn |" in text
    assert bad == ["99"] and "Cần kiểm tra lại" in text
    assert clean("T1 chỉ ra rằng ngày nghỉ là 12") == "chỉ ra rằng ngày nghỉ là 12"


def test_calc_accepts_model_variants():
    assert apply_calc("[[ 3.000 * 1,5 = 45 ]]") == "**4.500**"
    assert apply_calc("[[= 260000000*(1-0.27) ]]") == "**189.800.000**"
    assert apply_calc("Không phải phép tính [[ghi chú]]") == "Không phải phép tính [[ghi chú]]"


def test_percent_written_as_ratio_is_not_flagged():
    assert unsupported_numbers("Chiết khấu 260.000.000 * 0.22", "giá 260.000.000 đ, chiết khấu 22%") == []


def test_wrong_article_number_is_flagged():
    from app.core.answer_checks import unsupported_articles
    src = "Điều 14. Công nhận tốt nghiệp ... 3. Hạng tốt nghiệp bị giảm đi một mức nếu học lại vượt quá 5%"
    assert unsupported_articles("Theo Điều 3, khoản 5 hạng tốt nghiệp bị giảm; Điều 14 quy định", src) == ["3"]
    text, _ = finish("Bị giảm một mức theo Điều 3.", src)
    assert "Lưu ý căn cứ" in text and "Điều 3" in text


def test_fold_fast_path_matches_per_character_filter():
    """22/11: _fold dùng str.translate thay cho lọc từng ký tự; kết quả phải y hệt."""
    import unicodedata
    from app.analysis.evaluation import _content_tokens, _fold
    ref = lambda t: "".join(c for c in unicodedata.normalize("NFD", t.casefold()) if unicodedata.category(c) != "Mn").replace("đ", "d")
    for t in ["Điều 11. Cảnh báo HỌC TẬP – ĐTB tích lũy dưới 1,2", "Ångström naïve ß ẞ İ", "", "Mỗi người có thể được nghỉ"]:
        assert _fold(t) == ref(t)
    assert _content_tokens("Nhân viên phải gửi đơn trước 03 ngày") == ["nhan", "vien", "gui", "don", "truoc", "03", "ngay"]


def test_calc_supports_pow_english_thousands_and_high_precision_ratios():
    # Q1: lũy thừa và độ chính xác tới 6 chữ số thập phân (không làm tròn 0.9979002 thành 1)
    assert apply_calc("[[= 1 - (1 - 0.99)**2 ]]") == "**0,9999**"
    assert apply_calc("[[= 1 - (1 - 0.99)**3 ]]") == "**0,999999**"
    assert apply_calc("[[= 0.9999 * 0.999999 * 0.998001 ]]") == "**0,9979**"
    assert apply_calc("[[= (1 - 0.9979002) * 365 * 24 ]]") == "**18,3942**"
    # Q2: số nghìn kiểu Anh có đúng 1 dấu phẩy ("250,000") không bị nhầm thành "250.0"
    assert apply_calc("[[= 250,000 / 1,000,000 ]]") == "**0,25**"
    # Giữ nguyên số thập phân kiểu Việt ("0,001" và "1,5") và giới hạn chống DoS với số mũ lớn
    assert apply_calc("[[= 1,000,000 * 0,001 ]]") == "**1.000**"
    assert apply_calc("[[= 2**999999 ]]") == "2**999999"
    # Bug #4: BARE không được xé đôi số thập phân kiểu Anh ở vế sau dấu "=" thứ hai
    assert apply_calc("Tầng 3: Availability = 0.999 * 0.999 = 0.998001") == "Tầng 3: Availability = 0.999 * 0.999 = 0.998001"
    assert apply_calc("Tầng 3 = 0.999 * 0.999") == "Tầng 3 = 0.999 * 0.999 = **0,998001**"


def test_single_number_calc_marker_is_replaced():
    # 10/12 (HV06): "[[= 2 ]]" lọt ra câu trả lời vì mẫu cũ đòi biểu thức ≥ 2 ký tự
    from app.core.answer_checks import apply_calc
    assert apply_calc("Sau [[= 2 ]] ngày làm việc") == "Sau **2** ngày làm việc"


def test_comparison_hint_keeps_equal_threshold():
    # 10/12 (HV12): "đúng 5%" với «vượt quá 5%» là ca biên: phải báo KHÔNG THỎA, không bỏ qua
    from app.core.answer_checks import comparison_hint
    h = comparison_hint("học lại đúng 5% và 6% tín chỉ", "bị giảm một mức nếu học lại vượt quá 5% tổng số tín chỉ")
    assert "5% BẰNG 5% → KHÔNG THỎA điều kiện «vượt quá 5%»" in h and "6% LỚN HƠN 5% → THỎA" in h


def test_unmet_condition_hint_splits_allowed_and_blocked_steps():
    # 10/12 (HV15): "chưa đạt chuẩn ngoại ngữ" → chưa thỏa điều kiện xét công nhận, nhưng ngoại lệ vẫn cho bảo vệ
    from app.core.answer_checks import unmet_condition_hint
    ev = ("Sinh viên đủ các điều kiện sau đây thuộc diện xét công nhận tốt nghiệp:\n\n- Điểm trung bình tích lũy từ 2.00 trở lên;\n\n"
          "- Đạt chuẩn đầu ra Ngoại ngữ và Tin học theo quy định.\n\n5. MỘT SỐ LƯU Ý\n\n"
          "- Sinh viên chưa đạt yêu cầu khảo sát đầu ra Tin học và Ngoại ngữ vẫn được bảo vệ ĐATN/KLTN.")
    h = unmet_condition_hint("Em chưa đạt chuẩn ngoại ngữ. Em có được bảo vệ và xét công nhận tốt nghiệp không?", ev)
    assert "CHƯA thỏa" in h and "xét công nhận tốt nghiệp" in h and "vẫn được bảo vệ" in h
    assert unmet_condition_hint("Em không nợ môn, có được làm đồ án không?", ev) == ""


def test_school_year_hint_reads_word_dates():
    # 10/12 (HV34): "hết ngày 25 tháng 02 năm 2026" của năm học 2025-2026 không được nhận là hạn năm học 2026–2027
    from app.core.answer_checks import school_year_hint
    ev = "về việc nộp học phí Học kỳ 2 năm học 2025-\n2026: chậm nhất đến hết ngày 25 tháng 02 năm 2026."
    h = school_year_hint("Năm học 2026–2027 hạn kỳ II có phải 25/02/2026 không?", ev)
    assert "thuộc năm học 2025–2026" in h


def test_pin_quoted_dates_only_for_confirm_questions():
    # 10/12 (HV34): "Có phải 25/02/2026 không?" ghim đoạn ghi "25 tháng 02 năm 2026"; câu chỉ kể ngày thì không ghim
    from app.core.types import SourceChunk
    from app.research.pipeline import _pin_quoted_dates
    a = SourceChunk(chunk_id="a_c0", source_id="a", source_name="a", text="Bảng học phí", index=0, score=1.0)
    b = SourceChunk(chunk_id="b_c0", source_id="b", source_name="b", text="chậm nhất đến hết ngày 25 tháng 02 năm 2026", index=0)
    tr: dict = {}
    assert [c.chunk_id for c in _pin_quoted_dates("Hạn kỳ II có phải 25/02/2026 không?", [a], [a, b], tr)] == ["a_c0", "b_c0"]
    assert _pin_quoted_dates("Hợp đồng ký ngày 25/02/2026, lương bao nhiêu?", [a], [a, b], {}) == [a]


def test_dotted_article_becomes_section():
    from app.core.answer_checks import finish_detailed
    out = finish_detailed("Nộp trước 20/12/2026 (theo Điều 1.1.2 của Kế hoạch).", "[src_a_c1] 1.1.2 Nộp đơn trước 20/12/2026")[0]
    assert "mục 1.1.2" in out and "Lưu ý căn cứ" not in out
    assert "Điều 27" in finish_detailed("Theo Điều 27.3", "[src_a_c1] Điều 27. Xếp loại 3. Khá")[0]


def test_code_suffix_tolerates_ocr_noise():
    from app.core.answer_checks import _code_suffix_close as close
    assert close("102(VJJ)", "102(VI])") and close("302(VJI)", "302(VJJ)")
    assert not close("102(VJJ)", "102(CMU)") and not close("102(VJJ)", "102") and not close("102(VJJ)", "1021(VJ)")


def test_anchor_code_rows_moves_citation_to_row_chunk():
    from app.core.answer_checks import anchor_code_rows
    from app.core.types import SourceChunk
    a = SourceChunk("src_aa_c0004", "src_aa", "K29", "Chuyên ngành: X | Mã chuyên ngành: 101 | Đơn giá tín chỉ: 1.035.000 | Mức học phí/học kỳ: 16.560.000", 4)
    b = SourceChunk("src_aa_c0009", "src_aa", "K29", "Chuyên ngành: Y | Mã chuyên ngành: 102 | Đơn giá tín chỉ: 1.035.000 | Mức học phí/học kỳ: 16.560.000", 9)
    ans = "- Mức học phí/học kỳ: 16.560.000 đồng [src_aa_c0004]\n\nNguồn: [src_aa_c0004]"
    out, swaps = anchor_code_rows(ans, "K29 mã 102 học phí", [a, b])
    assert swaps == {"src_aa_c0004": "src_aa_c0009"} and "c0004" not in out
    assert anchor_code_rows(ans, "học phí K29", [a, b])[1] == {}


def test_deadline_hint_quotes_two_party_dates():
    from app.core.answer_checks import deadline_hint
    ev = ("[src_c_c0022] [Trang 7]\n- Đối với chứng chỉ chuẩn đầu ra sinh viên nộp về Phòng tổng hợp trước ngày 20/11/2026, Phòng tổng hợp\n"
          "chuyển về Ban Đào tạo trước ngày 25/11/2026.\n- Sinh viên phải nộp học phí")
    out = deadline_hint("Phân biệt các mốc nộp chứng chỉ chuẩn đầu ra; mốc nào của Phòng tổng hợp?", ev)
    assert "25/11/2026" in out and "20/11/2026" in out
    assert deadline_hint("Lương tháng là bao nhiêu?", ev) == ""


def test_hypothetical_and_named_item_hints_are_narrow():
    from app.core.answer_checks import hypothetical_hint, named_item_hint
    assert hypothetical_hint("Nếu tạm tính 18 tín chỉ, ra bao nhiêu? Có phải số phải nộp trên MyDTU không?")
    assert hypothetical_hint("Nếu tính 3 năm thì được mấy tháng lương?") == ""
    ev = "[src_c_c0019] + Chứng chỉ MOS (Ít nhất đạt 3 kỹ năng: Word, Excel, Powerpoint); x"
    assert "Powerpoint" in named_item_hint("Em có MOS Word và Excel. Có đủ căn cứ miễn khảo sát chưa?", ev)
    assert named_item_hint("Mức đóng BHXH là bao nhiêu?", "[s] BHXH 8%") == ""


def test_annotate_locators_marks_article_in_effect():
    from app.research.pipeline import _annotate_locators
    from app.core.types import SourceChunk
    seq = [SourceChunk(f"s_c{i}", "s", "QD", t, i) for i, t in enumerate([
        "[Trang 10] Điều 12. Học lại 1. Sinh viên", "c) Được học cải thiện; điểm lần sau là điểm chính thức",
        "Điều 13. Rút học phần 1. Sau thời hạn"])]
    out = _annotate_locators(seq, seq)
    assert out[1].provenance["articles_in_effect"] == ["12"] and out[1].provenance["page_inherited"] == 10
    assert out[2].provenance["articles_in_effect"] == ["13"]


def test_pin_code_rows_finds_ocr_variant():
    from app.research.pipeline import _pin_code_rows
    from app.core.types import SourceChunk
    row = SourceChunk("s_c9", "s", "K29", "Chuyên ngành: CNPM | Mã chuyên ngành: 102(VI]) | Đơn giá tín chỉ: 1.160.000 | Mức học phí/học kỳ: 18.560.000", 9)
    other = SourceChunk("s_c1", "s", "K29", "Quyết định ban hành", 1)
    trace: dict = {}
    assert _pin_code_rows("K29 mã 102(VJJ) học phí?", [other], [other, row], trace)[-1].chunk_id == "s_c9"
    assert _pin_code_rows("học phí K29?", [other], [other, row], {}) == [other]


def test_vanilla_verdict_echoing_question_is_not_refusal():
    import asyncio
    from app.core.types import ProviderResult, RunMetrics, SourceChunk, Usage
    from app.research.vanilla import answer_vanilla

    class P:
        supports_per_call_output_tokens = False

        async def generate(self, system: str, user: str):
            return ProviderResult(text='{"status":"NO_EVIDENCE","answer":"Không, em không đủ căn cứ miễn khảo sát vì MOS cần Word, Excel, Powerpoint.","citations":[],"missing_information":[]}',
                                  usage=Usage(input_tokens=5, output_tokens=5))

    chunk = SourceChunk("src_k_c0019", "src_k", "KH", "+ Chứng chỉ MOS (Ít nhất đạt 3 kỹ năng: Word, Excel, Powerpoint)", 19)
    res = asyncio.run(answer_vanilla(P(), "Em có MOS Word và Excel. Có đủ căn cứ miễn khảo sát Tin học chưa?", [chunk], RunMetrics(), product=True))
    assert res.status == "PARTIAL"


def test_checklist_and_discrepancy_hints():
    from app.core.answer_checks import checklist_hint, discrepancy_hint
    ev = ("[src_c_c0020] Sinh viên đủ các điều kiện sau đây thuộc diện xét công nhận tốt nghiệp:\n"
          "- Sinh viên không bị truy cứu trách nhiệm hình sự;\n- Sinh viên đã hoàn thành các học phần trong Chương trình đào tạo;\n"
          "- Sinh viên đạt điểm trung bình của Hội đồng chấm ĐATN/KLTN từ 5.5 điểm trở lên;\n"
          "- Điểm trung bình chung tích lũy toàn khóa học đạt từ 2.00 trở lên;\n- Đạt chuẩn đầu ra Ngoại ngữ và Tin học theo quy định.")
    out = checklist_hint("Em GPA 3,25, đã xong học phần; dựa vào hai thông tin này kết luận em chắc chắn tốt nghiệp được không?", ev)
    assert "Chưa thể kết luận" in out and "chuẩn đầu ra" in out
    assert "5.5 điểm" not in out.split("Câu hỏi chỉ nêu")[1]
    assert checklist_hint("Lương tối thiểu vùng I là bao nhiêu?", ev) == ""
    assert discrepancy_hint("Em có biên lai nhưng MyDTU vẫn báo nợ. Có khẳng định được không?")
    assert discrepancy_hint("Em nộp học phí rồi. Hạn chót là ngày nào?") == ""


def test_backfill_code_rows_adds_missing_row_values():
    from app.core.answer_checks import backfill_code_rows
    from app.core.types import SourceChunk
    a = SourceChunk("src_ab_c0009", "src_ab", "K29", "Chuyên ngành: CNPM | Mã chuyên ngành: 102 | Đơn giá tín chỉ: 1.035.000 | Mức học phí/học kỳ: 16.560.000", 9)
    b = SourceChunk("src_ab_c0019", "src_ab", "K29", "Chuyên ngành: CNPM CMU | Mã chuyên ngành: 102(CMU) | Đơn giá tín chỉ: 1.100.000 | Mức học phí/học kỳ: 17.600.000", 19)
    out = backfill_code_rows("Chênh 1.040.000 đồng.\n\nNguồn: [src_ab_c0019]", "mã 102 và mã 102(CMU) ai cao hơn?", [a, b])
    assert "16.560.000" in out and "17.600.000" in out and "[src_ab_c0009]" in out.split("Nguồn:")[1]
    assert backfill_code_rows("Mức 17.600.000 đồng.", "K29 mã 102(CMU)?", [a, b]) == "Mức 17.600.000 đồng."
    assert backfill_code_rows("Chênh 1.040.000.", "học phí K29?", [a, b]) == "Chênh 1.040.000."


def test_attribution_accepts_annotated_article_numbers():
    from app.research.attribution import lexical_match
    from app.core.types import SourceChunk
    c = SourceChunk("src_ab_c0045", "src_ab", "Thông tư 08/2021", "a) Từ 3,2 đến cận 3,6: Giỏi; b) Từ 2,5 đến cận 3,2: Khá", 45,
                    provenance={"articles_in_effect": ["10"]})
    from app.research.attribution import _locator, _numbers
    assert "10" in _numbers(_locator(c)) and "Điều 10" in _locator(c)


def test_pack_unit_hint_keeps_box_price_whole():
    """12/12 (demo O02): "20 hộp bút bi xanh" — đơn giá 84.000 là giá một hộp, không chia cho 20 cây."""
    from app.core.answer_checks import pack_unit_hint
    ev = "Mã | Tên và quy cách | ĐVT | Đơn giá (đ)\nB01 | Bút bi xanh, 20 cây | Hộp | 84.000\nF01 | Bìa còng A4 gáy 7 cm | Cái | 48.000"
    hint = pack_unit_hint("Khách đặt 20 hộp bút bi xanh và 15 bìa còng", ev)
    assert "B01 Bút bi xanh, 20 cây — Đơn giá (đ): 84.000 cho 1 Hộp (1 Hộp = 20 cây)" in hint and "F01 Bìa" not in hint
    assert "THIẾU MÃ" not in hint  # "A4"/"20" không phải mã hàng
    assert pack_unit_hint("Thời hạn đổi trả là bao lâu?", ev) == ""
    cost = "Mã | Tên và quy cách | ĐVT | Giá vốn (đ)\nG01 | Giấy A4 70gsm, 500 tờ | Ram | 52.000\nF01 | Bìa còng A4 gáy 7 cm | Cái | 35.000"
    gap = pack_unit_hint("40 ram G01, 20 hộp B01, 15 cái F01: biên lãi gộp?", ev + "\n\n" + cost)
    assert "Bảng «Giá vốn (đ)» trong EVIDENCE có G01, F01 nhưng KHÔNG có B01" in gap


def test_pal_conflicts_accepts_question_value_minus_pal_result():
    from app.core.answer_checks import pal_conflicts
    ans = "Giảm [[= 5220000 * 7 / 100 ]] đồng, còn lại [[= 5220000 - 365400 ]] đồng."
    assert pal_conflicts(ans, {"365400"}, {"5220000", "8"}) == []
    assert pal_conflicts("Còn lại [[= 5220000 - 300000 ]] đồng.", {"365400"}, {"5220000"}) == ["4.920.000"]


def test_condition_conflict_uses_total_computed_by_upstream_task():
    from app.core.answer_checks import condition_conflicts, upstream_totals
    ev = "| Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn. |\n| Dưới 5.000.000 đồng; không quá 20 km | Vận hành báo phí. |"
    q = "Đơn cách kho 12 km, đơn này có được miễn phí giao hàng không"
    q2 = q + " " + upstream_totals(["**Tổng tiền hàng**: **5.220.000 đ**"])
    wrong = "Đơn này **không được miễn phí giao hàng** (5.220.000 đ vượt mức 5.000.000 đ)."
    assert any("5.220.000 THỎA" in x for x in condition_conflicts(wrong, q2, ev))
    assert not condition_conflicts("Được miễn phí giao hàng vì tiền hàng từ 5.000.000 đ.", q2, ev)


def test_upstream_total_comes_first_so_hint_limit_keeps_it():
    from types import SimpleNamespace
    from app.core.answer_checks import comparison_hint
    from app.research.worker import _cmp_question
    q = ("Trường cách kho khoảng 12 km đặt 40 ram giấy A4 70gsm, 20 hộp bút, 15 bìa gáy 7 cm và 10 hộp ghim; "
         "đơn này có được miễn phí giao hàng không")
    ev = "| Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng. |\n| Dưới 5.000.000 đồng; trên 20 km | Vận hành báo phí. |"
    up = [SimpleNamespace(status="COMPLETE", answer="**2. Tổng tiền hàng**: **5.220.000 đ**")]
    assert "5.220.000 LỚN HƠN 5.000.000 → THỎA điều kiện «từ 5.000.000»" in comparison_hint(_cmp_question(q, up), ev)


def test_upstream_total_takes_result_of_sum_line():
    from app.core.answer_checks import upstream_totals
    t = "**2. Tổng tiền hàng**: 2.760.000 + 1.680.000 + 720.000 + 60.000 = **5.220.000 đ**"
    assert upstream_totals([t]) == "tổng 5.220.000"


def test_clean_keeps_bare_citation_when_model_writes_markdown_link():
    raw = "Tra bảng giá (theo [src_45e04714e457a768_c0003](OQ_05_Quy_trinh.docx)). Giao hàng [src_45e04714e457a768_c0004](a b.docx)."
    assert clean(raw) == "Tra bảng giá [src_45e04714e457a768_c0003]. Giao hàng [src_45e04714e457a768_c0004]."


def test_clean_drops_leaked_chunk_header():
    assert clean("Theo quy định tại | Tài liệu: OQ_03_Giao_nhan.docx] (mục A.2), tiền hàng từ 5 triệu.") == "Theo quy định tại OQ_03_Giao_nhan (mục A.2), tiền hàng từ 5 triệu."
    table = "| Tài liệu | Mục |\n|---|---|\n| A | 1 |"
    assert clean(table) == table


def test_condition_conflict_catches_invented_threshold():
    from app.core.answer_checks import condition_conflicts
    ev = "| Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn. |\n| Trên 20 km | Báo phí riêng. |"
    q = "Giao tại trường, cách kho khoảng 9 km. Tổng tiền hàng 5.180.000 đồng. Đơn này có được miễn phí giao hàng không, vì sao?"
    for wrong in ("Đơn này **không được** miễn phí giao hàng vì 9 km vượt quá giới hạn 5 km.",
                  "Đơn này không được miễn phí giao hàng vì trường cách kho 9 km (trên 3 km)."):
        assert condition_conflicts(wrong, q, ev)
    assert not condition_conflicts("Đơn được miễn phí giao hàng vì 9 km không quá 20 km.", q, ev)
    # phủ định đúng, không dẫn ngưỡng lạ: không ép đổi
    assert not condition_conflicts("Đơn này không phải trả phí giao, trường cách kho 9 km.", q, ev)


def test_restore_units_keeps_source_polarity_for_included_tax():
    from types import SimpleNamespace
    from app.core.answer_checks import restore_units
    src = [SimpleNamespace(text="Đơn giá bằng đồng Việt Nam, chưa bao gồm thuế, phí giao hàng và chiết khấu.")]
    assert restore_units("Giá đã bao gồm thuế, chưa bao gồm phí giao hàng.", src) == "Giá chưa bao gồm thuế, chưa bao gồm phí giao hàng."
    both = [SimpleNamespace(text="Giá bán lẻ đã bao gồm thuế. Giá bán buôn chưa bao gồm thuế.")]
    assert restore_units("Giá bán lẻ đã bao gồm thuế.", both) == "Giá bán lẻ đã bao gồm thuế."


def test_comparison_hint_only_compares_same_unit():
    from app.core.answer_checks import comparison_hint
    q = "30 ram giấy Double A A4 70gsm, 40 hộp ghim bấm số 10, giấy ghi chú 76 x 76 mm. Giao cách kho khoảng 9 km."
    h = comparison_hint(q, "| Từ 5.000.000 đồng; không quá 20 km | Miễn phí. |\n| Trên 20 km | Báo phí riêng. |")
    assert "9 NHỎ HƠN 20 → THỎA điều kiện «không quá 20»" in h
    assert not any(x in h for x in ("70 LỚN", "30 LỚN", "40 LỚN", "10 NHỎ", "76 LỚN"))


def test_condition_conflict_without_quoting_any_threshold():
    from app.core.answer_checks import condition_conflicts
    ev = "Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn.\nTrên 20 km | Báo phí riêng, không mặc định miễn phí."
    q = "tổng 5.180.000 Giao cách kho khoảng 9 km. Đơn này có được miễn phí giao hàng không, vì sao."
    wrong = "**Không**, đơn này **không được miễn phí giao hàng** do khoảng cách 9 km từ kho."
    assert condition_conflicts(wrong, q, ev)
    far = "tổng 5.180.000 Giao cách kho khoảng 25 km. Đơn này có được miễn phí giao hàng không, vì sao."
    assert not condition_conflicts("Đơn này không được miễn phí giao hàng vì trường ở xa.", far, ev)
    small = "tổng 4.200.000 Giao cách kho khoảng 9 km. Đơn này có được miễn phí giao hàng không, vì sao."
    assert not condition_conflicts("Đơn này không được miễn phí giao hàng vì chưa đủ giá trị.", small, ev)


def test_bo_muc_giam_gia_tu_bia():
    from app.core.answer_checks import drop_invented_discounts as f
    a = "| **Tổng** | 5.180.000 |\n\n*Ghi chú: Giá chưa gồm thuế. Giao cách kho 9 km, giảm giá 5% cho trường học (sau giảm giá: 4.921.000 đ).*"
    assert f(a, "Nếu được thì giảm giá cho trường.") == "| **Tổng** | 5.180.000 |\n\n*Ghi chú: Giá chưa gồm thuế.*"
    assert f(a, "Nếu giảm 5% thì còn bao nhiêu?") == a
    assert f("Mức tối đa là 7% cho đơn này.", "") == "Mức tối đa là 7% cho đơn này."


def test_bo_ket_luan_ho_viec_khac():
    from app.core.answer_checks import condition_conflicts, drop_foreign_conclusions as f
    q = "1. Tính tổng tiền hàng.\n2. Đơn này có được miễn phí giao hàng không, vì sao."
    a = "Tổng: 5.180.000\n- Giá trị 5.180.000 đồng > 5.000.000 đồng → **Không được miễn phí giao hàng** (OQ_03).\n- Khoảng cách 9 km."
    assert f(a, q, "1. Tính tổng tiền hàng.") == "Tổng: 5.180.000\n- Khoảng cách 9 km."
    assert f(a, q, q) == a
    issues = condition_conflicts("Không được miễn phí giao hàng.", "Đơn 5.180.000 đồng, cách kho 9 km có được miễn phí giao hàng không?", "Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn.")
    assert issues and all(i[0].isdigit() for i in issues)
