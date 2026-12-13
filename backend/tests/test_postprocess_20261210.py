"""10/12 (Đợt 6): hậu xử lý bằng regex không được làm hỏng câu đúng."""
from app.core.answer_checks import _verified_arithmetic_results, apply_calc, clean, condition_conflicts, fix_doc_numbers, pal_conflicts


def test_month_year_is_not_a_document_number():
    src = "Nghị định số 293/2025/NĐ-CP; 12/2024/TT-BLĐTBXH"
    assert fix_doc_numbers("áp dụng từ tháng 12/2025", src) == "áp dụng từ tháng 12/2025"
    assert fix_doc_numbers("Theo Nghị định 293/2023, …", src) == "Theo Nghị định 293/2025, …"


def test_score_after_colon_is_not_divided():
    assert apply_calc("Điểm đánh giá: 8.5/10, rất tốt.") == "Điểm đánh giá: 8.5/10, rất tốt."
    assert "57.692,31" in apply_calc("Đơn giá: 12000000 / 26 / 8")


def test_article_with_dotted_number_kept_when_document_uses_it():
    assert "Điều 5.2" in clean("Theo Điều 5.2, nhân viên…", "Điều 5.2. Thời gian thử việc")
    assert "Điều 52 khoản 1" in clean("Theo Điều 52.1, …", "Điều 52. Thời hạn…")


def test_exclusion_condition_does_not_force_yes():
    q = "Nhân viên có hệ số 1,3 có được hưởng thưởng không?"
    ev = "Nhân viên không được hưởng thưởng khi hệ số dưới 1,4."
    assert condition_conflicts("Không thuộc diện được thưởng vì 1,3 nhỏ hơn 1,4.", q, ev) == []


_X02 = ("- Tiền lương bình thường cho 3 giờ làm việc vào ban đêm: 40.000 đồng/giờ * 3 giờ = 120.000 đồng\n"
        "- Phần tiền lương thêm: 120.000 đồng * 30% = 36.000 đồng")


def test_compound_unit_intermediate_step_is_verified():
    # R1 X02: "đồng/giờ" trước dấu * không phải phép chia; 120.000 là bước trung gian có căn cứ
    assert "120000" in _verified_arithmetic_results(_X02, {"40000", "3", "30", "30%"})


def test_intermediate_from_question_numbers_is_not_pal_conflict():
    assert pal_conflicts(_X02, {"36000"}, {"40000", "3"}) == []
    # vẫn bắt thiếu hệ số khi máy tính có giá trị cùng tầm (X14)
    assert pal_conflicts("57.692,31 × 10 = 576.923,10 đồng", {"865384.62"}, {"10"}) == ["576.923,1"]


def test_inline_chunk_id_label_removed_keeps_citation():
    out = clean("Quy định tại Điều 25 (trang 6) với chunk_id [src_9664ccd89107e88f_c0033].")
    assert "chunk_id" not in out and "[src_9664ccd89107e88f_c0033]" in out


def test_evidence_block_label_not_leaked_in_vietnamese():
    out = clean("Quy định 2024 không được cung cấp, do EVIDENCE không có toàn văn; không thực hiện trong khối EVIDENCE.")
    assert "EVIDENCE" not in out and "do tài liệu không có toàn văn" in out


def test_yes_no_hint_only_for_yes_no_questions():
    from app.core.answer_checks import yes_no_hint
    assert yes_no_hint("Theo quy định 2021, nghỉ học tạm thời vì lý do cá nhân có tính vào thời gian tối đa không?")
    assert yes_no_hint("GPA 3,30 xếp học lực và xếp hạng tốt nghiệp có giống nhau không? Giả sử không bị hạ hạng.")
    assert yes_no_hint("Anh học K30, dùng 17.600.000 đồng của bảng này được không?")
    assert yes_no_hint("Có đủ căn cứ miễn khảo sát Tin học đợt tháng 12/2026 chưa?")
    assert not yes_no_hint("Hạn chót nộp học phí là ngày nào?")
    assert not yes_no_hint("Doanh thu thuần năm 2025 là bao nhiêu?")


def test_multi_subject_hint():
    from app.core.answer_checks import multi_subject_hint
    ev = "tổng số tín chỉ chưa hoàn thành không quá 5% tổng số tín chỉ"
    h = multi_subject_hint("một bạn nợ đúng 6/120 tín chỉ, còn bạn kia nợ 6/120 có điểm F. Ai qua bước xét vớt?", ev)
    assert "RIÊNG" in h and "≤ X" in h
    assert multi_subject_hint("Hai bạn cùng GPA 3,30 học lại 5% và 6%. Xếp loại từng bạn?", "")
    assert not multi_subject_hint("Hạn nộp học phí là ngày nào?", ev)


def test_sibling_code_hint():
    from app.core.answer_checks import sibling_code_hint
    ev = "Mức thu Học phí đối với khóa K29 Năm học 2026-2027\nMã chuyên ngành: 102(CMU) | Mức học phí/học kỳ: 17.600.000"
    h = sibling_code_hint("Anh học K30 mã 102(CMU), dùng 17.600.000 đồng của bảng này được không?", ev)
    assert "K30" in h and "K29" in h
    assert not sibling_code_hint("Em K29 mã 102(CMU) học phí bao nhiêu?", ev)
    # mã có nguyên văn, hoặc không có mã cùng tiền tố: không nhắc
    assert not sibling_code_hint("Nghị định 74/2024 quy định gì?", "Nghị định 74/2024")
    assert not sibling_code_hint("Theo NIST AI 100-1 thì sao?", "NIST AI 100-1 framework")


def test_range_band_hint_per_table():
    from app.core.answer_checks import range_band_hint
    ev = ("Điều 27. Xếp hạng năm đào tạo\n3. Xếp hạng học lực\n"
          "Loại giỏi : Điểm trung bình chung tích lũy từ 3.34 đến 3.67\nLoại khá : Điểm trung bình chung tích lũy từ 2.68 đến 3.33\n"
          "Điều 32. Xếp hạng tốt nghiệp\nLoại giỏi : Điểm trung bình chung tích lũy từ 3.20 đến 3.59\n"
          "Loại khá : Điểm trung bình chung tích lũy từ 2.50 đến 3.19\n")
    h = range_band_hint("Theo quy định 2021, GPA 3,30 xếp học lực và xếp hạng tốt nghiệp có giống nhau không?", ev)
    assert "«Loại khá» (2.68–3.33) theo 3. Xếp hạng học lực" in h
    assert "«Loại giỏi» (3.20–3.59) theo Điều 32. Xếp hạng tốt nghiệp" in h
    assert "2.50" not in h
    assert not range_band_hint("Hạn nộp học phí ngày nào?", ev)


def test_row_compare_hint_two_codes_and_ocr_confusable():
    from app.core.answer_checks import row_compare_hint
    ev = ("Chuyên ngành: Công nghệ Phần mềm | Mã chuyên ngành: 102 | Đơn giá tín chỉ: 1.035.000 | Mức học phí/học kỳ: 16.560.000\n"
          "Chuyên ngành: Công nghệ Phần mềm chuẩn CMU | Mã chuyên ngành: 102(CMU) | Đơn giá tín chỉ: 1.100.000 | Mức học phí/học kỳ: 17.600.000\n"
          "Chuyên ngành: Điều dưỡng | Mã chuyên ngành: 302 | Đơn giá tín chỉ: 678.500 | Mức học phí/học kỳ: 10.856.000\n"
          "Chuyên ngành: Điều dưỡng | Mã chuyên ngành: 302(VJI) | Đơn giá tín chỉ: 803.500 | Mức học phí/học kỳ: 12.856.000")
    h = row_compare_hint("Một bạn mã 102 và một bạn mã 102(CMU). Ai cao hơn?", ev)
    assert "chênh 1.040.000 (mã 102(CMU) cao hơn)" in h and "16.560.000" in h and "17.600.000" in h
    h = row_compare_hint("Em K29 mã 302(VJJ), bạn bảo đóng như Điều dưỡng mã 302?", ev)
    assert "chênh 2.000.000 (mã 302(VJJ) cao hơn)" in h and "gần giống" in h
    assert row_compare_hint("Mã 102 học phí bao nhiêu?", ev) == ""
    assert row_compare_hint("mã 102 và mã 999", ev) == ""


def test_school_year_hint():
    from app.core.answer_checks import school_year_hint
    ev = "THÔNG BÁO nộp học phí học kỳ II năm học 2025–2026\n...\nHạn chót nộp học phí: 25/02/2026."
    h = school_year_hint("K29 năm học 2026–2027, hạn đóng kỳ II có phải 25/02/2026 không?", ev)
    assert "2025–2026" in h and "2026–2027" in h
    assert school_year_hint("Năm học 2025–2026, hạn đóng kỳ II có phải 25/02/2026 không?", ev) == ""
    assert school_year_hint("Hạn đóng kỳ II có phải 25/02/2026 không?", ev) == ""


def test_task_id_label_cleaned():
    from app.core.answer_checks import clean
    out = clean("**Lưu ý**: Task T2 không có đủ bằng chứng.\n| 2. Phương thức | Không nêu | T2 |")
    assert "T2" not in out and "phần này" in out
    assert "Mã T2024" in clean("Mã T2024 giữ nguyên")


def test_chunk_id_in_footnote_removed():
    from app.core.answer_checks import clean
    out = clean("*Chú thích: Dữ liệu lấy từ tài liệu cụ thể theo chunk_id như sau*\n- NĐ 74: 4.960.000 [src_30ce0f82b2d2acde_c0004]")
    assert "chunk_id" not in out and "[src_30ce0f82b2d2acde_c0004]" in out
