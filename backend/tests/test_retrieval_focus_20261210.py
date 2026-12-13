"""10/12 (Đợt 3): truy xuất đúng tài liệu — viết tắt IN HOA, đệm phủ nguồn, dòng bảng dựng lại."""
from app.core.answer_checks import matching_table_rows
from app.core.types import SourceChunk
from app.research.knowledge_source import doc_bound
from app.research.pipeline import _ensure_source_coverage
from app.retrieval.source_focus import focus_sources


def _ch(sid: str, name: str, text: str, i: int = 0) -> SourceChunk:
    return SourceChunk(chunk_id=f"{sid}_c{i:04d}", source_id=sid, source_name=name, text=text, index=i)


DOCS = [
    _ch("src_a", "FPT_BaoCaoThuongNien_2025_VI.pdf", "BÁO CÁO THƯỜNG NIÊN 2025"),
    _ch("src_b", "FPT_BaoCaoPhatTrienBenVung_ESG_2025_VI.pdf", "BÁO CÁO PHÁT TRIỂN BỀN VỮNG"),
    _ch("src_c", "C01_Bo_luat_Lao_dong_2019.pdf", "BỘ LUẬT LAO ĐỘNG"),
    _ch("src_d", "C09_NIST_AI_100-1_AI_Risk_Management_Framework.pdf", "Artificial Intelligence Risk Management Framework"),
]


def test_uppercase_acronym_focuses_company_documents():
    focus = focus_sources("Doanh thu của FPT năm 2025 là bao nhiêu?", DOCS, None)
    assert focus is not None and set(focus) <= {"src_a", "src_b"} and "src_a" in focus
    assert focus_sources("Phát thải ESG được báo cáo thế nào?", DOCS, None) == ["src_b"]
    # chữ thường không phải tên riêng: không khóa nguồn vì "ai"
    assert focus_sources("ai chịu trách nhiệm ký hợp đồng?", DOCS, None) is None


def test_acronym_makes_question_document_bound():
    names = [c.source_name for c in DOCS]
    assert doc_bound("Doanh thu FPT 2025?", corpus_names=names)
    assert not doc_bound("ai là người phát minh ra điện thoại?", corpus_names=names)


def test_coverage_padding_skips_unrelated_documents_without_multi_doc_signal():
    found = [_ch("src_a", "BCTN.pdf", "Doanh thu thuần năm 2025 đạt 70.112 tỷ đồng", 1)]
    pool = found + [_ch("src_b", "ESG.pdf", "Phát thải khí nhà kính phạm vi 1", 1), _ch("src_c", "Luat.pdf", "Hợp đồng lao động", 1)]
    out = _ensure_source_coverage("Doanh thu thuần năm 2025 là bao nhiêu?", found, pool, 8, {})
    assert [c.source_id for c in out] == ["src_a"]
    both = _ensure_source_coverage("So sánh doanh thu và phát thải giữa các tài liệu", found, pool, 8, {})
    assert {c.source_id for c in both} == {"src_a", "src_b", "src_c"}


def test_rebuilt_pipe_rows_match_by_longest_label_phrase():
    ev = ("[src_a_c0758 | Tài liệu: BCTN.pdf | tr. 169] Bảng: KẾT QUẢ KINH DOANH | Đơn vị: triệu đồng | Cột: 2025, 2024\n"
          "Doanh thu bán hàng và cung cấp dịch vụ (mã 01) | 2025: 72.010.500 | 2024: 62.848.880\n"
          "Doanh thu thuần về bán hàng và cung cấp dịch vụ (mã 10) | 2025: 71.892.300 | 2024: 62.727.930\n"
          "Giá vốn hàng bán (mã 11) | 2025: 45.100.700 | 2024: 39.567.640")
    rows = matching_table_rows("Doanh thu thuần năm 2025 của FPT?", ev)
    assert len(rows) == 1 and "71.892.300" in rows[0] and "BCTN.pdf" in rows[0]
    assert matching_table_rows("Giá vốn hàng bán 2024", ev)[0].endswith("2024: 39.567.640")


def test_self_introduction_does_not_lock_sources_by_profile_words():
    """12/12 (demo P01): "Em là sinh viên K29 ngành …" tả người hỏi; không được khóa vào tệp học phí K29/gợi ý đề tài."""
    docs = [
        _ch("hp", "Quyết định mức thu học phí K29 năm học 2026–2027.pdf", "QUYẾT ĐỊNH mức thu học phí"),
        _ch("gy", "Gợi ý đề tài thực tập tốt nghiệp ngành Quản trị kinh doanh Marketing.pdf", "GỢI Ý ĐỀ TÀI"),
        _ch("kh", "Kế hoạch tốt nghiệp toàn trường tháng 12-2026.pdf", "THÔNG BÁO Kế hoạch tốt nghiệp"),
        _ch("lt", "Lịch thi tốt nghiệp tháng 12-2026.pdf", "THÔNG BÁO lịch thi"),
    ]
    q = ("Em là sinh viên K29 ngành Quản trị kinh doanh Marketing, dự kiến tốt nghiệp đợt tháng 12/2026. "
         "Hạn chót nộp đơn đề nghị công nhận tốt nghiệp là ngày nào?")
    focus = focus_sources(q, docs, None)
    assert focus is None or ("kh" in focus and "hp" not in focus and "gy" not in focus)
    # không tự giới thiệu: tên tệp vẫn được nhận như trước
    assert focus_sources("Học phí K29 ngành Quản trị kinh doanh Marketing là bao nhiêu?", docs, None) is not None


def test_month_period_prefers_same_batch_over_other_batch_of_same_year():
    """12/12 (demo P04): "đợt tháng 12/2026" không được lấy KH Khoa 6-2026 (cùng năm 2026, khác đợt)."""
    docs = [
        _ch("k6", "Kế hoạch tốt nghiệp Khoa Marketing tháng 6-2026.pdf", "KẾ HOẠCH tốt nghiệp"),
        _ch("k12", "Kế hoạch tốt nghiệp Khoa Marketing tháng 12-2025.pdf", "KẾ HOẠCH tốt nghiệp"),
        _ch("t12", "Kế hoạch tốt nghiệp toàn trường tháng 12-2026.pdf", "THÔNG BÁO kế hoạch tốt nghiệp"),
        _ch("st", "Sổ tay sinh viên Khoa Marketing 2025.pdf", "SỔ TAY"),
    ]
    focus = focus_sources("Điều kiện làm khóa luận tốt nghiệp ở đợt tháng 12/2026 là gì?", docs, None)
    assert focus == ["t12"]
    assert focus_sources("Theo kế hoạch tốt nghiệp Khoa Marketing tháng 6-2026, khóa luận làm từ ngày nào?", docs, None) == ["k6"]


def test_discount_request_finds_special_price_procedure():
    """12/12 (demo A3/A4): "xin giảm 8%" phải tìm được đoạn quy trình viết bằng "giá đặc biệt/ưu đãi"."""
    from app.retrieval.hybrid import fuse
    docs = [
        _ch("gn", "OQ_03.docx", "Miễn phí giao khi tiền hàng từ 5.000.000 đồng và không quá 20 km; dưới 5.000.000 đồng báo phí.", 1),
        _ch("qt", "OQ_05.docx", "A.4. Ưu đãi. Khi khách đề nghị giá đặc biệt, nhân viên ghi lý do, gửi Trưởng phòng; chỉ báo khách mức đã duyệt.", 1),
        _ch("bg", "OQ_02.docx", "Thành tiền từng dòng bằng số lượng nhân đơn giá. Báo giá ghi rõ tiền hàng.", 1),
    ]
    got, _ = fuse("Khách xin giảm 8% cho đơn 5.220.000 đồng, em nên xử lý thế nào?", docs, [], 3)
    assert got[0].chunk_id == "qt_c0001"


def test_topic_phrase_shared_with_file_name_does_not_lock_sources():
    """12/12 (demo): "thực tập tốt nghiệp" là chủ đề câu hỏi, không phải tên tệp "Gợi ý đề tài…"; nội dung trả lời ở cẩm nang."""
    from app.research.pipeline import _named_sources

    docs = [
        _ch("de_tai", "Gợi ý đề tài thực tập tốt nghiệp ngành Marketing.pdf", "Nhóm bán hàng: hoàn thiện quy trình bán hàng. Nhóm thương hiệu."),
        _ch("so_tay", "Cẩm nang Khoa.pdf", "CẨM NANG\nĐiều kiện đơn vị nhận sinh viên thực tập tốt nghiệp: hạch toán độc lập, hoạt động từ 3 năm."),
        _ch("hoc_phi", "Mức thu học phí K29.pdf", "Đơn giá tín chỉ theo ngành."),
    ]
    q = "Khoa quy định đơn vị nhận sinh viên thực tập tốt nghiệp phải đáp ứng điều kiện gì?"
    assert focus_sources(q, docs, None) == ["de_tai"]
    assert _named_sources(q, docs, None) is None
    assert _named_sources("Trong gợi ý đề tài thực tập tốt nghiệp, nhóm bán hàng có đề tài nào?", docs, None) == ["de_tai"]
