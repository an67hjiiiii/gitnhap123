"""Đợt sửa không gian làm việc 08/12/2026: các ca lấy từ lượt đánh giá hai chế độ trên kho văn bản thật."""
from app.core.answer_checks import clean
from app.core.types import SourceChunk
from app.research.attribution import lexical_match

C0210 = SourceChunk(chunk_id="src_ec16_c0210", source_id="src_ec16", source_name="C01_Bo_luat_Lao_dong_2019_45-2019-QH14.pdf", index=0, text=(
    "Điều 169. Tuổi nghỉ hưu\n2. Tuổi nghỉ hưu của người lao động trong điều kiện lao động bình thường được điều chỉnh theo lộ trình cho đến khi "
    "đủ 62 tuổi đối với lao động nam vào năm 2028 và đủ 60 tuổi đối với lao động nữ vào năm 2035."))
C0099 = SourceChunk(chunk_id="src_3fce_c0099", source_id="src_3fce", source_name="C03_Luat_Giao_dich_dien_tu_2023.pdf", index=0, text=(
    "Điều 52. Hiệu lực thi hành\n1. Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2024.\n"
    "2. Luật Giao dịch điện tử số 51/2005/QH11 hết hiệu lực kể từ ngày Luật này có hiệu lực thi hành."))


def test_lexical_match_gan_nguon_cau_chep_gan_nguyen_van():
    assert lexical_match("Nam: đủ 62 tuổi vào năm 2028", [C0099, C0210]) == "src_ec16_c0210"
    assert lexical_match("Luật này thay thế Luật Giao dịch điện tử số 51/2005/QH11.", [C0210, C0099]) == "src_3fce_c0099"


def test_lexical_match_khong_gan_khi_so_khong_co_trong_doan():
    assert lexical_match("Nam: đủ 65 tuổi vào năm 2030", [C0210]) is None
    assert lexical_match("Mức phạt là 50.000.000 đồng", [C0210, C0099]) is None


def test_clean_bo_vo_trich_dan_rong_va_ma_doan_cut():
    assert clean("Tăng dần [src_ec16_c0210].\n\n[Chú thích: Thông tin này được trích dẫn từ]") == "Tăng dần [src_ec16_c0210]."
    assert clean("Xem (xem Điều 98) và (Nguồn: ) xong") == "Xem (xem Điều 98) và xong"
    assert clean("a [src_ec161f4b] b [c0210] c [src_ec16_c0210]") == "a b c [src_ec16_c0210]"


def test_dong_ghi_nguon_cua_mo_hinh_khong_bi_doi_chieu():
    from app.research.attribution import split_answer
    rows = split_answer("Ý chính rất rõ ràng ở đây.\n\n**Source**: (NIST AI 100-1 AI RMF 1.0, p. 3), (NIST AI 100-1, p. 4)\nNguồn tham khảo: Điều 52")
    assert [p.text for row in rows for p in row if p.check] == ["Ý chính rất rõ ràng ở đây."]


def test_tach_cau_khong_cat_sau_chu_viet_tat():
    from app.research.attribution import split_sentences
    assert split_sentences("Gao et al. (2023) chia RAG thành ba mô hình. Ý thứ hai.") == ["Gao et al. (2023) chia RAG thành ba mô hình.", "Ý thứ hai."]
    assert split_sentences("Xem NIST, p. 3 về điều này. Câu hai giúp ích.") == ["Xem NIST, p. 3 về điều này.", "Câu hai giúp ích."]
    assert split_sentences("Hệ thống hỗ trợ help. Câu hai.") == ["Hệ thống hỗ trợ help.", "Câu hai."]


def test_clean_bo_chu_dan_nguon_khong_dong_ngoac():
    assert clean("là 5.310.000 đồng (trích dẫn từ [src_5f5b_c0003]. Mức") == "là 5.310.000 đồng [src_5f5b_c0003]. Mức"
    assert clean("B (theo Điều 3).") == "B (theo Điều 3)."
