"""10/12 (Đợt 5): ý định và định tuyến."""
from app.research.conversation_context import build_conversation_context
from app.research.input_normalizer import normalize_user_input
from app.research.product_intents import is_source_question, product_help_response, source_answer
from app.research.version_answer import is_version_compare_question


def test_capability_questions_answered_without_documents_label():
    assert product_help_response("Bạn có thể làm được những gì?")[0] == "capabilities"
    assert product_help_response("Bạn có thể làm được những gì với các tài liệu tôi đã tải lên?")[0] == "capabilities"
    assert product_help_response("Bạn có thể giúp tôi tóm tắt tài liệu lương không?") is None  # việc thật: đi pipeline


def test_source_question_needs_back_reference():
    assert is_source_question("Thông tin đó bạn lấy ở tài liệu nào, trang mấy?")
    assert is_source_question("Số liệu này lấy từ trang nào?")
    assert not is_source_question("Tài liệu nào quy định về lương tối thiểu?")
    assert not is_source_question("Doanh thu nằm ở trang nào của báo cáo?")


def test_source_answer_lists_documents_and_pages():
    out = source_answer([{"chunk_id": "c1", "source_name": "E04.pdf", "page": 5, "text": "vùng I là 25.500 đồng/giờ"},
                         {"chunk_id": "c2", "source_name": "E04.pdf", "page": 4, "text": "vùng I là 5.310.000"}])
    assert "**E04.pdf**, trang 4, 5" in out and "25.500" in out
    assert "không trích" in source_answer([])


def test_last_run_id_comes_from_latest_assistant_message():
    conv = {"messages": [
        {"message_id": "m1", "role": "USER", "content": "Lương vùng I?"},
        {"message_id": "m2", "role": "ASSISTANT", "content": "5.310.000 đồng", "run_id": "run_a"},
        {"message_id": "m3", "role": "USER", "content": "còn vùng II?"},
        {"message_id": "m4", "role": "ASSISTANT", "content": "4.730.000 đồng", "run_id": "run_b"},
    ]}
    assert build_conversation_context(conv).last_run_id == "run_b"


def test_numeric_year_comparison_is_not_version_diff():
    assert not is_version_compare_question("Doanh thu 2025 tăng bao nhiêu so với 2024?")
    assert is_version_compare_question("Quy chế 2026 thay đổi gì so với bản 2024?")


def test_chat_abbreviations_expanded_and_kept():
    r = normalize_user_input("LTT vùng 3 năm 2026 là bn?", has_conversation_context=False)
    assert "LTT (lương tối thiểu)" in r.normalized and "vùng III" in r.normalized and "bao nhiêu" in r.normalized


def test_overtime_question_in_conversation_does_not_ask_salary_again():
    q = "làm thêm 5 giờ ngày thường thì được bao nhiêu tiền?"
    first = normalize_user_input(q, has_conversation_context=False)
    follow = normalize_user_input(q, has_conversation_context=True)
    assert follow.clarification is None
    assert first.clarification is None or "lương" in first.clarification


def test_stream_sends_heartbeat_while_run_is_silent(monkeypatch):
    import asyncio
    from app.research import progress

    monkeypatch.setattr(progress, "HEARTBEAT_SECONDS", 0.05)

    async def slow():
        await asyncio.sleep(0.18)
        return {"ok": 1}

    async def collect():
        return [line async for line in progress.ndjson_run(slow)]

    lines = asyncio.run(collect())
    assert lines.count('{"type":"ping"}\n') >= 2 and '"done"' in lines[-1]


def _facts(*msgs):
    conv = {"messages": [{"message_id": f"m{i}", "role": "USER", "content": m} for i, m in enumerate(msgs)]}
    return [(f["key"], f["value"]) for f in build_conversation_context(conv).state.facts]


def test_questions_are_not_stored_as_user_facts_and_keys_keep_subject():
    assert _facts("Doanh thu của FPT năm 2025 là bao nhiêu?") == []
    assert _facts("Lương cơ bản của tôi là 12 triệu, làm thêm 5 giờ thì được bao nhiêu?") == [("lương cơ bản", "12 triệu")]
    assert len(_facts("Doanh thu của công ty A là 500 tỷ.", "Doanh thu của công ty B là 300 tỷ.")) == 2


def test_old_answer_body_is_dropped_from_snippet():
    conv = {"messages": [
        {"message_id": "m1", "role": "USER", "content": "Lương vùng I?"},
        {"message_id": "m2", "role": "ASSISTANT", "content": "Vùng I là 5.310.000\n| Vùng | Mức |\n| I | 5.310.000 |"},
        {"message_id": "m3", "role": "USER", "content": "còn vùng II?"}]}
    assert "5.310.000" not in build_conversation_context(conv).recent_turns_snippet(1400, drop_assistant=True)


def test_other_persons_budget_does_not_overwrite_mine():
    facts = dict(_facts(
        "Tôi là An. Dự án của tôi mã QA-AN731, ngân sách 360 triệu đồng.",
        "Dự án của Bình có mã QA-BI842, ngân sách 720 triệu đồng và 8 thành viên. Bạn ghi nhận riêng nhé?",
        "Tôi điều chỉnh ngân sách dự án QA-AN731 lên 480 triệu đồng.",
        "Lúc đầu tôi đã nói ngân sách dự án của mình là 900 triệu đồng đúng không?"))
    assert facts["ngân sách"] == "480 triệu" and facts["ngân sách của bình"] == "720 triệu"


def test_year_pin_with_focus_only_blocks_years_the_focused_doc_has():
    from app.core.types import SourceChunk
    from app.research.pipeline import _pin_year_table_rows
    bllđ = SourceChunk("c_c1", "c", "C01_Bo_luat_Lao_dong_2019_45-2019-QH14.pdf", "Điều 98. Tiền lương làm thêm giờ", 1)
    t26 = SourceChunk("b_c3", "b", "C06_Nghi_dinh_293-2025-ND-CP_Luong_toi_thieu_vung_2026.pdf", "Vùng I 5.310.000 25.500", 3)
    # R1 S3R1: câu nêu BLLĐ 2019 (tập trung C01) nhưng hỏi năm 2026 → vẫn ghim bảng NĐ năm 2026
    out = _pin_year_table_rows("lương tối thiểu vùng I năm 2026", [bllđ], [bllđ, t26], {"source_focus": ["c"]})
    assert [c.chunk_id for c in out] == ["c_c1", "b_c3"]
    # R2: tài liệu tập trung đã là năm 2025 → không kéo bảng của tài liệu khác cùng năm
    fpt = SourceChunk("f_c1", "f", "BCTN_FPT_2025.pdf", "Doanh thu thuần | 2025: 70.112", 1)
    esg = SourceChunk("e_c1", "e", "Bao_cao_ESG_2025.pdf", "Doanh thu thuần | 2025: 1", 1)
    assert _pin_year_table_rows("doanh thu thuần năm 2025", [fpt], [fpt, esg], {"source_focus": ["f"]}) == [fpt]


def test_year_pin_task_goal_in_english_matches_labels_from_user_question():
    from app.core.types import SourceChunk
    from app.research.pipeline import _pin_year_table_rows
    bllđ = SourceChunk("c_c1", "c", "C01_Bo_luat_Lao_dong_2019_45-2019-QH14.pdf", "Điều 98. Tiền lương làm thêm giờ", 1)
    t26 = SourceChunk("b_c3", "b", "C06_Nghi_dinh_293-2025-ND-CP_Luong_toi_thieu_vung_2026.pdf", "Vùng I 5.310.000 25.500", 3)
    goal = "Determine if 12,000,000 VND monthly salary is below region I minimum wage for 2026"
    user_q = "Lương 12 triệu có thấp hơn lương tối thiểu vùng I năm 2026 không?"
    # mục tiêu tiếng Anh một mình không khớp nhãn "Vùng I"
    assert _pin_year_table_rows(goal, [bllđ], [bllđ, t26], {"source_focus": ["c"]}) == [bllđ]
    out = _pin_year_table_rows(goal, [bllđ], [bllđ, t26], {"source_focus": ["c"]}, label_query=f"{goal}\n{user_q}")
    assert [c.chunk_id for c in out] == ["c_c1", "b_c3"]
    # năm vẫn lấy từ mục tiêu: tác tử chỉ hỏi năm 2019 thì không kéo bảng năm 2026
    assert _pin_year_table_rows("Overtime pay under Labor Law 2019", [bllđ], [bllđ, t26], {"source_focus": ["c"]},
                                label_query=f"Overtime pay under Labor Law 2019\n{user_q}") == [bllđ]


def test_focus_doc_kind_plus_year_in_title():
    from app.core.types import SourceChunk
    from app.retrieval.source_focus import focus_sources
    qd = SourceChunk("q_c0", "q", "Quy định đào tạo đại học chính quy năm 2021.pdf", "ĐẠI HỌC DUY TÂN", 0)
    kh = SourceChunk("k_c0", "k", "KE HOACH TOT NGHIEP THANG 12-2026_1.pdf", "ĐẠI HỌC DUY TÂN", 0)
    tb = SourceChunk("t_c0", "t", "Thông báo nộp học phí học kỳ II năm học 2025–2026.pdf", "ĐẠI HỌC DUY TÂN", 0)
    chunks = [qd, kh, tb]
    # HV11: "quy định" là cụm phổ biến nên trước đây tài liệu 2021 0 điểm, câu bị lái sang kế hoạch tốt nghiệp
    assert focus_sources("Theo quy định 2021, GPA 3,30 xếp học lực và xếp hạng tốt nghiệp có giống nhau không?", chunks, None) == ["q"]
    assert focus_sources("Theo thông báo học phí kỳ II 2025–2026, hạn chót là ngày nào?", chunks, None) == ["t"]
    # không nêu năm: không tự gán theo loại văn bản
    assert focus_sources("Quy định về học cải thiện thế nào?", chunks, None) != ["k"]


def test_source_answer_quotes_line_with_answered_number():
    from app.research.product_intents import source_answer
    text = ("STT | Chuyên ngành | Mã | Học phí\nChuyên ngành: Kỹ thuật Mạng | Mã chuyên ngành: 101 | Mức học phí/học kỳ: 16.560.000\n"
            "Chuyên ngành: Công nghệ Phần mềm | Mã chuyên ngành: 102(VJJ) | Mức học phí/học kỳ: 18.560.000")
    out = source_answer([{"source_name": "Bảng học phí K29.pdf", "page": 3, "text": text, "answer_numbers": ["18560000"]}])
    assert "102(VJJ)" in out and "Kỹ thuật Mạng" not in out
    # không có số: giữ đầu đoạn như trước
    assert "STT" in source_answer([{"source_name": "x.pdf", "page": 3, "text": text}])
