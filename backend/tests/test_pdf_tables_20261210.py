"""10/12: bảng PDF bị pypdf đọc theo cột (mã → số năm này → số năm trước → tên chỉ tiêu) nên mô hình ghép nhầm dòng.
Dựng lại từng dòng "chỉ tiêu | 2025: X | 2024: Y" từ bản trích giữ bố cục; trang không phải bảng giữ nguyên."""
from app.ingestion.pdf_tables import looks_column_flattened, rebuild_table_page, table_aware_page_text
from app.retrieval.text import _is_heading_line, make_chunks

LAYOUT = """
                 BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH
                                                          Đơn vị: triệu đồng
   Chỉ tiêu                                  Mã số          2025           2024
   Doanh thu bán hàng và cung cấp dịch vụ       01     72.010.500     62.848.880
   Các khoản giảm trừ doanh thu                 02        118.200        120.950
   Doanh thu thuần về bán hàng                  10     71.892.300     62.727.930
   Giá vốn hàng bán                             11     45.100.700     39.567.640
   Lợi nhuận gộp về bán hàng                    20     26.791.600     23.160.290
"""
PLAIN = "\n".join([
    "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH", "Đơn vị: triệu đồng", "Chỉ tiêu", "Mã số", "2025", "2024",
    "01", "02", "10", "11", "20",
    "72.010.500", "118.200", "71.892.300", "45.100.700", "26.791.600",
    "62.848.880", "120.950", "62.727.930", "39.567.640", "23.160.290",
    "Doanh thu bán hàng và cung cấp dịch vụ", "Các khoản giảm trừ doanh thu", "Doanh thu thuần về bán hàng",
    "Giá vốn hàng bán", "Lợi nhuận gộp về bán hàng",
])


class _Page:
    def __init__(self, layout: str):
        self._layout = layout

    def extract_text(self, extraction_mode: str = "plain", **_):
        return self._layout if extraction_mode == "layout" else PLAIN


def test_flattened_table_rebuilt_row_by_row():
    assert looks_column_flattened(PLAIN)
    out = rebuild_table_page(LAYOUT, PLAIN)
    assert out is not None
    rows = [ln for ln in out.splitlines() if "|" in ln and "2025:" in ln]
    assert len(rows) == 5
    revenue = next(r for r in rows if r.startswith("Doanh thu bán hàng"))
    assert "2025: 72.010.500" in revenue and "2024: 62.848.880" in revenue
    cogs = next(r for r in rows if r.startswith("Giá vốn"))
    assert "45.100.700" in cogs and "72.010.500" not in cogs  # giá vốn không bị ghép số của doanh thu
    assert "triệu đồng" in out


def test_prose_page_kept_unchanged():
    prose = "Năm 2025 doanh thu tăng trưởng tốt.\nCông ty mở rộng thị trường Nhật Bản và Hàn Quốc."
    assert not looks_column_flattened(prose)
    assert table_aware_page_text(_Page(prose), prose) == prose


def test_number_row_is_not_a_heading():
    assert not _is_heading_line("1. Doanh thu bán hàng 72.010.500 62.848.880")
    assert _is_heading_line("Điều 5. Phạm vi điều chỉnh")  # tiêu đề Điều vẫn là tiêu đề


def test_chunk_without_page_marker_inherits_previous_page():
    body = "[Trang 7]\n" + ("Nội dung trang bảy rất dài. " * 120) + "\n" + ("Tiếp nội dung không có mốc trang. " * 120)
    chunks = make_chunks("bao-cao.pdf", body, max_chars=1200)
    assert len(chunks) >= 2
    assert all(c.provenance.get("page_start") == 7 for c in chunks)
