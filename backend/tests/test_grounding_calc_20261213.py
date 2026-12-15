"""Kiểm chứng câu trả lời báo giá (13/12): dòng tính tiền, câu ghép hai tài liệu, câu sai."""
import asyncio
import json
from types import SimpleNamespace

from app.analysis.grounding import ground_answer
from app.core.types import RunMetrics, SourceChunk, Usage
from app.research.attribution import attach_sources

PRICE = SourceChunk("src_aa_c0002", "src_aa", "OQ_02_Bang_gia.docx", "Mã | Tên và quy cách | ĐVT | Đơn giá (đ)\nG01 | Giấy Double A A4 70gsm, 500 tờ | Ram | 69.000\nB01 | Bút bi xanh, 20 cây | Hộp | 84.000", 2)
SHIP = SourceChunk("src_bb_c0002", "src_bb", "OQ_03_Giao_nhan.docx", "Giá trị / khoảng cách | Áp dụng\nTừ 2.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn.", 2)
SALE = SourceChunk("src_cc_c0003", "src_cc", "OQ_05_Quy_trinh.docx", "Các bước xử lý đơn hàng\n03. Tính giá | Tính thành tiền, tổng tiền hàng; đối chiếu OQ_03. | Không tự áp thuế, phí giao hàng, miễn giảm chưa rõ.", 3)
LIST = SourceChunk("src_dd_c0000", "src_dd", "Danhsach.docx", "Giấy Double A A4 70gsm | 30 ram | Trường B (cách kho 9 km)\nBút bi xanh, hộp 20 cây | 20 hộp | Trường B (cách kho 9 km)", 0)
ALL = [SALE, SHIP, LIST, PRICE]
HEAD = "| Tên hàng | Số lượng | Đơn vị bán | Đơn giá (đ) | Thành tiền (đ) |\n|---|---|---|---|---|\n"
TABLE = HEAD + "| Giấy Double A A4 70gsm | 30 | Ram | 69.000 | 2.070.000 |\n| Bút bi xanh, hộp 20 cây | 20 hộp | Hộp | 84.000 | 1.680.000 |\n"


def rows(answer):
    return ground_answer(answer, ALL)["sentences"]


def test_money_rows_point_to_price_list_and_order_list():
    out = rows(TABLE + "| **Tổng tiền hàng** | | | | **3.750.000** |")
    assert [r["level"] for r in out] == ["supported"] * 3
    assert out[0]["calc"] == "30 × 69.000 = 2.070.000"
    assert [s["chunk_id"] for s in out[0]["sources"]] == ["src_aa_c0002", "src_dd_c0000"]
    assert out[2]["chunk_id"] == "src_aa_c0002" and out[2]["calc"].endswith("= 3.750.000")  # không trỏ sang quy trình bán hàng


def test_wrong_amount_total_and_price_are_not_supported():
    bad = HEAD + "| Giấy Double A A4 70gsm | 30 | Ram | 69.000 | 2.700.000 |\n| Bút bi xanh | 20 | Hộp | 48.000 | 960.000 |\n| Tổng tiền hàng | | | | 9.000.000 |"
    out = rows(bad)
    assert [r["level"] for r in out] == ["unsupported"] * 3
    assert "2.070.000" in out[0]["note"] and "đơn giá" in out[1]["note"] and "3.660.000" in out[2]["note"]


def test_condition_sentence_combines_rule_distance_and_computed_total():
    claim = "Đơn được miễn phí giao hàng vì tổng tiền hàng là 3.750.000 đ (trên 2.000.000 đ) và khoảng cách 9 km (dưới 20 km)."
    row = rows(TABLE + "| Tổng tiền hàng | | | | 3.750.000 |\n\n" + claim)[-1]
    assert row["level"] == "supported" and row["calc"] == "3.750.000 > 2.000.000; 9 < 20"
    assert [s["chunk_id"] for s in row["sources"]] == ["src_bb_c0002", "src_dd_c0000"]
    assert rows("Đơn được miễn phí giao hàng.")[0]["chunk_id"] == "src_bb_c0002"


def test_wrong_comparison_negation_and_unknown_number_are_flagged():
    assert rows("Đơn được miễn phí giao hàng tiêu chuẩn vì 9 km (trên 20 km).")[0]["level"] == "unsupported"
    assert "phủ định" in rows("Đơn này không được miễn phí giao hàng tiêu chuẩn.")[0]["note"]
    assert "10" in rows("Giao hàng tiêu chuẩn miễn phí cho nơi cách kho không quá 10 km.")[0]["missing_numbers"]


def test_headings_questions_and_system_notes_are_not_claims():
    text = "## Thành tiền từng dòng\n**Đơn này có được miễn phí giao hàng không?**\nTrước khi gửi khách, cần xác nhận với Vận hành:\n\n> **Lưu ý căn cứ:** câu trả lời nhắc Điều 2 nhưng đoạn đã dùng không chứa.\n\nNguồn: [src_aa_c0002]"
    assert rows(text) == []


class Silent:
    async def generate_structured(self, **_):
        return SimpleNamespace(text=json.dumps({"items": [{"sentence": 1, "passages": []}]}), usage=Usage())


def test_answer_sources_agree_with_verification_panel():
    answer = (TABLE + "| Tổng tiền hàng | | | | 3.750.000 |\n\nĐơn được miễn phí giao hàng vì tổng tiền hàng là 3.750.000 đ (trên 2.000.000 đ) và khoảng cách 9 km (dưới 20 km) (citations:[src_cc_c0003], [src_bb_c0002].\n\n"
              "**Citation IDs**: [src_aa_c0002], [src_bb_c0002] (đối với báo giá)")
    out = asyncio.run(attach_sources(Silent(), answer, ALL, RunMetrics(), "vi"))
    assert out["status"] == "ok" and not out["unsourced"]
    assert out["citations"][0] == "src_aa_c0002" and "src_bb_c0002" in out["citations"] and "src_cc_c0003" not in out["citations"]
    assert "itation" not in out["answer"] and "Chưa thấy nguồn" not in out["answer"]


def test_invented_article_is_renamed_to_lettered_section():
    from app.core.answer_checks import name_lettered_sections

    sec = SourceChunk("src_bb_c0002", "src_bb", "OQ_03_Giao_nhan.docx", "## A.2. Điều kiện và phí vận chuyển\n" + SHIP.text, 2)
    other = SourceChunk("src_bb_c0009", "src_bb", "OQ_03_Giao_nhan.docx", "## B.2. Kiểm hàng\nKiểm tra bao bì.", 9)
    note = "\n\n> **Lưu ý căn cứ:** câu trả lời nhắc Điều 2 nhưng đoạn tài liệu đã dùng không chứa Điều đó."
    out = name_lettered_sections("Đơn được miễn phí theo Điều 2 khoản 1 của OQ_03 [src_bb_c0002]." + note, [sec, other])
    assert out == "Đơn được miễn phí theo mục A.2 của OQ_03 [src_bb_c0002]."
    law = SourceChunk("src_ee_c0001", "src_ee", "Luat.docx", "Điều 2. Đối tượng áp dụng", 1)
    assert name_lettered_sections("Theo Điều 2 [src_ee_c0001]." + note, [law]).startswith("Theo Điều 2 ")


def test_first_column_name_total_outside_table_and_quoted_semicolon():
    table = "| Dòng hàng | Số lượng | Đơn giá (đ) | Thành tiền (đ) |\n|---|---|---|---|\n| Giấy Double A A4 70gsm | 30 ram | 69.000 | 2.070.000 |\n| Bút bi xanh, hộp 20 cây | 20 hộp | {p} | {a} |\n\n**Tổng tiền hàng**: {t} đ\n"
    quote = 'Đơn được miễn phí giao hàng vì thỏa điều kiện «Từ 2.000.000 đồng; không quá 20 km» theo OQ_03.'
    out = rows(table.format(p="84.000", a="1.680.000", t="3.750.000") + quote)
    assert [r["level"] for r in out[:2]] == ["supported"] * 2 and out[0]["kind"] == "calc"
    assert out[-1]["text"].count("km") == 1 and "2.000.000" in out[-1]["text"]
    bad = rows(table.format(p="35.000", a="700.000", t="2.770.000") + quote)
    assert bad[1]["level"] == "unsupported" and "đơn giá" in bad[1]["note"] and bad[2]["level"] != "supported"


def test_quoted_table_cell_stays_in_one_piece():
    from app.analysis.grounding import _sentences
    assert _sentences("Câu hỏi: 'Có đủ hàng không? | Vận hành'. Câu sau.") == ["Câu hỏi: 'Có đủ hàng không? | Vận hành'.", "Câu sau."]


def test_bang_gon_chi_co_thanh_tien_van_tinh_lai_duoc():
    """15/12 (diễn tập câu 4): bảng "Dòng hàng | Thành tiền" bị ghi "số không thấy trong nguồn" dù 30 × 69.000 đúng."""
    from app.analysis.grounding import ground_answer
    from app.core.types import SourceChunk
    ch = [SourceChunk("src_c2_c0003", "src_c2", "OQ_02.docx", "G01 | Giấy Double A A4 70gsm, 500 tờ | Ram | 69.000\nB01 | Bút bi xanh, 20 cây | Hộp | 84.000", 3),
          SourceChunk("src_ds_c0001", "src_ds", "Danh_sach_Hoa_Mai.txt", "Tên hàng | Số lượng\nGiấy Double A A4 70gsm | 30 ram\nBút bi xanh, hộp 20 cây | 20 hộp", 1)]
    ans = "| Dòng hàng | Thành tiền (đ) |\n|---|---|\n| Giấy Double A A4 70gsm | 2.070.000 |\n| Bút bi xanh | 1.680.000 |\n| Tổng tiền hàng | 3.750.000 |"
    assert [r["level"] for r in ground_answer(ans, ch)["sentences"]] == ["supported"] * 3
    bad = ground_answer(ans.replace("1.680.000", "1.700.000").replace("3.750.000", "3.770.000"), ch)["sentences"]
    assert [r["level"] for r in bad][1:] != ["supported", "supported"]  # số sai vẫn không được nhận
