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
