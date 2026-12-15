"""Hồi quy các lỗi trong gói kiểm toán ORCHESTRIQ_DEEP_DEMO_ACL_PRODUCT_AUDIT_MAX (15/12/2026), chỉ hàm thuần, không gọi mô hình."""
from types import SimpleNamespace

from app.core.answer_checks import (
    condition_conflicts, detect_degeneration, finish_detailed, order_from_documents, order_items, order_total_block, strip_degeneration,
)

PRICES = """Mã | Tên và quy cách | ĐVT | Đơn giá (đ)
G01 | Giấy Double A A4 70gsm, 500 tờ | Ram | 69.000
G02 | Giấy Paper One A4 70gsm, 500 tờ | Ram | 65.000
Mã | Tên và quy cách | ĐVT | Đơn giá (đ)
B01 | Bút bi xanh, 20 cây | Hộp | 84.000
F02 | Bìa lá A4, 10 cái | Tập | 26.000
Mã | Tên và quy cách | ĐVT | Đơn giá (đ)
K03 | Ghim bấm số 10, 1.000 ghim | Hộp | 6.000
K10 | Giấy ghi chú 76 × 76 mm, 100 tờ | Tập | 18.000"""

SHIP = """Giá trị / khoảng cách | Áp dụng
Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng tiêu chuẩn.
Dưới 5.000.000 đồng; không quá 20 km | Vận hành báo phí trước khi khách xác nhận.
Trên 20 km | Báo phí riêng, không mặc định miễn phí.
Giao gấp, nhiều điểm, bốc xếp đặc biệt | Xác nhận phạm vi và báo phí riêng."""

HOA_MAI = """Tên hàng | Số lượng
Giấy Double A A4 70gsm | 30 ram
Bút bi xanh, hộp 20 cây | 20 hộp
Bìa lá A4, tập 10 cái | 25 tập
Ghim bấm số 10 | 40 hộp
Giấy ghi chú 76 x 76 mm | 30 tập"""


def codes(q):
    return [(n, c) for n, c, *_ in order_items(q, PRICES)]


def test_ma_hang_ngan_va_tron_ten_deu_du_dong():  # QA-03
    want = [(35, "G01"), (25, "B01"), (20, "F02")]
    assert codes("Tính tổng tiền cho 35 ram G01, 25 hộp B01 và 20 tập F02") == want
    assert codes("Tính tổng tiền cho 35 ram G01, 25 hộp bút bi xanh và 20 tập bìa lá A4") == want
    block, _ = order_total_block("Tính tổng tiền cho 35 ram G01, 25 hộp bút bi xanh và 20 tập bìa lá A4", PRICES)
    assert "5.035.000" in block


def test_so_luong_khong_hop_le_khong_ra_tong():  # QA-04
    for q in ("Tính tổng tiền cho -1 ram giấy Double A A4 70gsm, 25 hộp bút bi xanh và 20 tập bìa lá A4",
              "Tính tổng tiền cho 0 ram giấy Double A A4 70gsm, 25 hộp bút bi xanh và 20 tập bìa lá A4",
              "Tính báo giá nháp cho G01 số lượng -1 ram, B01 số lượng 0 hộp và F02 số lượng 2,5 tập."):
        assert order_items(q, PRICES) == []
        block, _ = order_total_block(q, PRICES)
        assert "KHÔNG tính tổng" in block and "tong_tien_hang" not in block


def test_ban_le_theo_quy_cach_phai_hoi_lai():  # QA-04 (UNIT)
    block, _ = order_total_block("Bút bi xanh B01: mua 30 cây, báo giá trước VAT.", PRICES)
    assert "không bán lẻ theo cây" in block


def test_don_tu_mang_danh_sach_khong_bi_noi_don_hoa_mai():  # QA-02 (N13)
    chunks = [SimpleNamespace(text=PRICES, source_id="oq02", source_name="OQ_02.docx", index=0),
              SimpleNamespace(text=HOA_MAI, source_id="hm", source_name="Danh_sach_Hoa_Mai.txt", index=0)]
    q = "Lập báo giá nháp tháng 12/2026: 34 ram G01, 25 hộp B01, 20 tập F02. Giao tiêu chuẩn một điểm, 20 km. Tổng tiền hàng là bao nhiêu?"
    assert order_from_documents(q, chunks) == ("", "")
    assert "4.966.000" in order_total_block(q, PRICES)[0]
    # ca dương: gọi đích danh tệp thì vẫn đọc danh sách trong tệp
    items, doc = order_from_documents("Dựa vào tài liệu Danh_sach_Hoa_Mai, lập báo giá nháp cho trường Hoa Mai.", chunks)
    assert doc == "Danh_sach_Hoa_Mai.txt" and "30 ram" in items


def test_phep_tinh_dai_hop_le_khong_bi_cat():  # QA-06
    s = "Tổng: [[=40*65000+20*84000+30*26000]]"
    assert not detect_degeneration(s)
    assert "5.060.000" in finish_detailed(s, "")[0]
    assert strip_degeneration("Tổng: [[=1+2+3+4+5+6]]") == "Tổng: [[=1+2+3+4+5+6]]"
    assert detect_degeneration("x = 1*100*100*100*100*100*100")  # lặp thật vẫn bị chặn


def test_ket_luan_mien_phi_khi_khong_du_dieu_kien_bi_bat():  # QA-05
    q = "Đơn giao tiêu chuẩn 20,1 km, tiền hàng trước thuế và giảm giá là 5.050.000 đồng. Có miễn phí không?"
    bad = condition_conflicts("Có, đơn này được miễn phí giao hàng tiêu chuẩn.", q, SHIP)
    assert bad and "20,1 KHÔNG THỎA" in bad[0]
    assert condition_conflicts("Không, 20,1 km vượt quá 20 km nên Vận hành báo phí riêng.", q, SHIP) == []
    ok = "Đơn giao tiêu chuẩn 20 km, tiền hàng trước thuế và giảm giá là 5.050.000 đồng. Có miễn phí không?"
    assert condition_conflicts("Có, đơn này được miễn phí giao hàng tiêu chuẩn.", ok, SHIP) == []


def test_tu_choi_dung_khong_bi_bao_nham():  # QA-05 (N06)
    q = "Điểm giao của đơn này đổi thành cách kho 21 km. Có được miễn phí vận chuyển tiêu chuẩn nữa không, vì sao?"
    assert condition_conflicts("Không, không được miễn phí vận chuyển tiêu chuẩn vì 21 km vượt quá 20 km.", q, SHIP) == []


def test_bang_trung_bi_bo():  # QA-09
    from app.core.answer_checks import drop_duplicate_tables
    t = "| Mã | Thành tiền |\n|---|---|\n| G01 | 2.070.000 |"
    out = drop_duplicate_tables(f"Bảng:\n\n{t}\n\nTổng 2.070.000.\n\n{t.replace('G01', '**G01**')}\n\nHết.")
    assert out.count("| G01") + out.count("| **G01") == 1 and out.endswith("Hết.")
    two = f"{t}\n\n{t.replace('2.070.000', '520.000')}"
    assert drop_duplicate_tables(two) == two  # bảng khác nội dung thì giữ


def test_soan_thao_khong_tu_them_han():  # QA-07
    from app.analysis.composer import drop_unasked_dates
    ask = "Đơn thử QAT-1215 gồm 12 ram G01 và 9 hộp B01. Nhờ Vận hành xác nhận tồn kho. Không thêm ngày giao, đơn giá."
    out = drop_unasked_dates("Nhờ phòng Vận hành xác nhận tồn kho cho 12 ram G01 và 9 hộp B01. Vui lòng phản hồi trước ngày 18/11/2026.", ask)
    assert "18/11" not in out and "12 ram G01" in out
    # không dặn gì về ngày: chỉ bỏ ngày đặt làm hạn; ngày người dùng tự đưa thì giữ
    assert "20/12" in drop_unasked_dates("Phản hồi trước 20/12.", "Hạn phản hồi là 20/12.")
    assert "15/11" not in drop_unasked_dates("Gửi lại. Hạn chót 15/11/2026.", "Viết email nhắc nộp báo cáo.")


def test_ten_hang_khop_nhieu_ma_phai_neu_du():  # QA-11
    from app.core.answer_checks import ambiguous_item_hint
    h = ambiguous_item_hint("Giấy A4 70gsm giá sao?", PRICES)
    assert "G01" in h and "G02" in h and "69.000" in h and "65.000" in h
    assert ambiguous_item_hint("Giấy Double A A4 70gsm mã G01 giá bao nhiêu?", PRICES) == ""
    assert ambiguous_item_hint("Bút bi xanh giá bao nhiêu?", PRICES) == ""


def test_khong_co_so_ton_thi_khong_ket_luan():  # QA-10 (HM-STOCK)
    from app.core.answer_checks import stock_gap_hint
    assert "KHÔNG CÓ SỐ LƯỢNG TỒN KHO" in stock_gap_hint("G01 còn hàng không?", PRICES)
    assert stock_gap_hint("G01 còn hàng không?", PRICES + "\nTồn kho G01: 120 ram") == ""
