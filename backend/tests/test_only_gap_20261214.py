from app.core.answer_checks import name_lettered_sections, only_gap
from app.core.types import SourceChunk

Q = "Khách đang xin giảm giá cho đơn 5.180.000 đồng. Theo quy chế chiết khấu, mình được giảm tối đa bao nhiêu phần trăm?"


def test_off_topic_answer_without_the_asked_number_keeps_only_the_gap():
    answer = ("Theo quy chế chiết khấu trong OQ_03, đơn hàng 5.180.000 đồng được miễn phí giao hàng tiêu chuẩn [src_aa_c0002]. "
              "Tuy nhiên, tài liệu không cung cấp thông tin về mức giảm giá tối đa.\n\nNguồn: [src_aa_c0002]")
    assert only_gap(Q, answer) == "Tài liệu không cung cấp thông tin về mức giảm giá tối đa."


def test_real_answers_are_untouched():
    assert only_gap(Q, "Tối đa 8%. Tài liệu không có ngoại lệ nào.") is None
    assert only_gap(Q, "Tối đa 8 phần trăm.") is None
    assert only_gap("Đơn này có được miễn phí giao hàng không?", "Tài liệu không có thông tin này.") is None
    assert only_gap("Được nghỉ bao nhiêu ngày và thưởng bao nhiêu phần trăm?", "Tài liệu không nêu mức thưởng. Nghỉ 12 ngày.") is None


def test_invented_article_becomes_the_only_heading_of_the_passage():
    c = SourceChunk("src_aa_c0002", "src_aa", "OQ_03.docx", "A.2. Điều kiện và phí vận chuyển\nTừ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn.", 2)
    out = name_lettered_sections("Đơn 5.180.000 đồng, cách 9 km (dưới 20 km) được miễn phí giao hàng tiêu chuẩn theo Điều 1 khoản 2 của OQ_03 [src_aa_c0002].", [c])
    assert "theo mục A.2 của OQ_03" in out and "Điều 1" not in out
