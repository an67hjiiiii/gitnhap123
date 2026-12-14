"""Danh sách mua nhiều dòng ghép bảng giá bằng mã (12/12: ảnh khách gửi bị tính sai vì mô hình chia đơn giá cho quy cách)."""
from app.core.answer_checks import order_items, order_total_block

PRICES = """## Giấy
Mã | Tên và quy cách | ĐVT | Đơn giá (đ)
P01 | Giấy A4 70gsm, 500 tờ | Ram | 50.000
P02 | Giấy A4 80gsm, 500 tờ | Ram | 60.000
## Bút
Mã | Tên và quy cách | ĐVT | Đơn giá (đ)
Q01 | Bút bi xanh, 20 cây | Hộp | 80.000
Q02 | Bút bi đen, 20 cây | Hộp | 90.000
Giá trị từ 1.000.000 đồng và không quá 20 km thì miễn phí giao.
"""


def test_table_photo_and_sentence_give_same_lines():
    photo = "Tên hàng | Số lượng\nGiấy A4 70gsm | 10 ram\nBút bị xanh, hộp 20 cây | 5 hộp\nCách kho 9 km."
    sentence = "Khách đặt 10 ram giấy A4 70gsm và 5 hộp bút bi xanh, cách kho 9 km."
    numbered = "1. 10 ram giấy A4 70gsm\n2. 5 hộp bút bi xanh"
    for q in (photo, sentence, numbered):
        assert [(i[0], i[1], i[4]) for i in order_items(q, PRICES)] == [(10, "P01", 50000), (5, "Q01", 80000)], q


def test_block_total_and_threshold():
    block, known = order_total_block("10 ram giấy A4 70gsm, 5 hộp bút bi xanh", PRICES)
    assert "= 900.000" in block and {"500000", "400000", "900000"} <= known
    assert "KHÔNG THỎA" in block


def test_unknown_or_ambiguous_item_is_left_to_the_model():
    assert order_items("10 ram giấy A4 70gsm, 3 hộp phấn trắng", PRICES) == []
    assert order_items("10 ram giấy A4, 5 hộp bút bi xanh", PRICES) == []
    assert order_total_block("10 ram giấy A4 70gsm", PRICES) == ("", set())
    assert order_items("Trưởng phòng duyệt trong bao lâu?", PRICES) == []


def test_criteria_phrase_missing_from_document_is_not_covered():
    from app.analysis.traceability import absent_stated_phrases
    quote = "Tổng tiền hàng 900.000 đ. Đơn được miễn phí giao hàng."
    assert absent_stated_phrases("Ghi rõ việc nào còn chờ Vận hành, Kế toán hoặc Trưởng phòng xác nhận", quote) == (
        ["việc nào còn chờ Vận hành", "Kế toán", "Trưởng phòng xác nhận"], 3)
    absent, total = absent_stated_phrases("Có tổng tiền hàng, ghi rõ chưa gồm thuế, phí giao và chiết khấu", quote)
    assert "phí giao" not in absent and "chưa gồm thuế" in absent and total == 3
    assert absent_stated_phrases("Có tổng tiền hàng", quote) == ([], 0)


def test_verdict_codes_have_vietnamese_words():
    from app.analysis.casework import _VERDICT_VI, VERDICTS
    assert set(_VERDICT_VI) == set(VERDICTS)


def test_order_list_is_read_from_the_named_document():
    """13/12: danh sách nằm trong tệp đã nộp (có thêm cột nơi giao), không dán lại vào câu hỏi."""
    from app.core.answer_checks import order_from_documents
    from app.core.types import SourceChunk

    rows = "| Tên hàng | Số lượng | Nơi giao |\n| Giấy A4 70gsm | 10 ram | Trường B (9 km) |\n| Bút bi xanh, hộp 20 cây | 5 hộp | Trường B (9 km) |"
    price, lst = SourceChunk("src_a_c0", "src_a", "Bang_gia.docx", PRICES, 0), SourceChunk("src_b_c0", "src_b", "Danhsachtruongb.docx", rows, 0)
    other = SourceChunk("src_c_c0", "src_c", "Don_truong_C.txt", "Giấy A4 80gsm | 3 ram\nBút bi đen | 2 hộp", 0)
    ask = "Dựa vào tài liệu Danh_Sach_Truong_B, lập giúp tôi báo giá nháp, tính thành tiền từng dòng."
    items, doc = order_from_documents(ask, [price, lst, other])
    assert doc == "Danhsachtruongb.docx"
    assert "= 900.000" in order_total_block(items, PRICES)[0]
    assert order_from_documents("Lập báo giá theo danh sách khách gửi", [price, lst])[1] == "Danhsachtruongb.docx"
    assert order_from_documents("Lập báo giá theo danh sách khách gửi", [price, lst, other]) == ("", "")  # hai danh sách khác nhau: không đoán
    assert order_from_documents("Danh_Sach_Truong_B có những gì?", [price, lst]) == ("", "")


def test_price_chunks_of_an_order_survive_the_token_budget():
    """13/12: 'Chọn lại' một tác tử ra 6.930.000 vì đoạn giá bị trần token cắt; bảng giá của mọi món phải đứng đầu."""
    from app.core.types import SourceChunk
    from app.research.pipeline import _lead_order_prices
    from app.research.token_context import TokenContextController

    head, *rows = [ln for ln in PRICES.strip().splitlines() if "|" in ln]
    parts = [SourceChunk(f"src_a_c{i}", "src_a", "Bang_gia.docx", f"{head}\n{r}", i) for i, r in enumerate(rows)]
    noise = [SourceChunk(f"src_n_c{i}", "src_n", "Doi_tra.docx", f"Quy định đổi trả số {i} " * 12, i, score=5.0) for i in range(4)]
    ask = "Lập báo giá:\nGiấy A4 70gsm | 10 ram\nBút bi xanh, hộp 20 cây | 5 hộp"
    trace: dict = {}
    lead = _lead_order_prices("Tính thành tiền từng dòng", ask, [*noise, parts[0]], parts, trace)
    picked, _ = TokenContextController(260).select(lead, priority_ids={c.chunk_id for c in noise} | set(trace["source_coverage_pinned"]))
    assert "= 900.000" in order_total_block(ask, "\n".join(c.text for c in picked))[0]
    assert _lead_order_prices("Trước khi gửi khách phải hỏi ai", ask, noise, parts, {}) == noise
