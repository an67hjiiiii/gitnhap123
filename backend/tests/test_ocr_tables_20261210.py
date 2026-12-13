"""Dựng bảng kẻ ô trên trang scan (10/12/2026, bộ học vụ HV: bảng học phí K29, bảng chứng chỉ ngoại ngữ)."""
import numpy as np

from app.ingestion import ocr_tables as T


def _grid(rows_y, cols_x, size=(1400, 1200), section_rows=()):
    g = np.full(size, 255, np.uint8)
    for y in rows_y:
        g[y:y + 3, cols_x[0]:cols_x[-1] + 3] = 0
    for i, (y0, y1) in enumerate(zip(rows_y, rows_y[1:])):
        xs = (cols_x[0], cols_x[1], cols_x[-1]) if i in section_rows else cols_x
        for x in xs:
            g[y0:y1 + 3, x:x + 3] = 0
    return g


def _tsv(words):
    head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [f"5\t1\t{b}\t1\t{ln}\t1\t{x}\t{y}\t{w}\t20\t95.5\t{t}" for b, ln, x, y, w, t in words]
    return "\n".join([head, *rows])


def test_rows_found_and_prose_page_untouched():
    g = _grid([200, 260, 320, 380, 440], [100, 200, 600, 800, 1000])
    rows = T.table_rows(g)
    assert len(rows) == 4 and all(len(xs) == 5 for *_, xs in rows)
    assert T.table_rows(np.full((1400, 1200), 255, np.uint8)) == []


def test_cells_get_column_labels_and_group_row_is_not_header():
    # tiêu đề | hàng nhóm (2 ô) | 2 hàng số liệu
    g = _grid([200, 260, 320, 380, 440], [100, 200, 600, 800, 1000], section_rows={1})
    rows = T.table_rows(g)
    words = [
        (1, 1, 120, 220, 40, "STT"), (1, 1, 300, 220, 100, "Ngành"), (1, 1, 650, 220, 40, "Mã"), (1, 1, 850, 220, 80, "Học phí"),
        (2, 1, 120, 280, 20, "II"), (2, 1, 300, 280, 200, "TRƯỜNG MÁY TÍNH"),
        (3, 1, 120, 340, 20, "2"), (3, 1, 300, 340, 150, "Phần mềm"), (3, 1, 650, 340, 40, "102"), (3, 1, 850, 340, 110, "16,560.000"),
        (4, 1, 120, 400, 20, "3"), (4, 1, 300, 400, 150, "Phần mềm"), (4, 1, 650, 400, 90, "102(VJJ)"), (4, 1, 850, 400, 110, "18,560,000"),
    ]
    out = T.page_text(_tsv(words), rows, _tsv([(9, 1, 100, 100, 300, "PHỤ LỤC")]))
    lines = out.splitlines()
    assert lines[0] == "PHỤ LỤC"
    assert "STT | Ngành | Mã | Học phí" in lines
    assert "II | TRƯỜNG MÁY TÍNH" in lines
    assert "2 | Ngành: Phần mềm | Mã: 102 | Học phí: 16.560.000" in lines
    assert "3 | Ngành: Phần mềm | Mã: 102(VJJ) | Học phí: 18.560.000" in lines


def test_two_level_header_merges_into_column_label():
    # TT | Chứng chỉ | Ngành/Khối ngành (gộp 2 cột) ; tầng dưới: Kỹ thuật | Du lịch
    g = np.full((1400, 1200), 255, np.uint8)
    xs = [100, 200, 500, 750, 1000]
    for y in (200, 320, 380, 440):
        g[y:y + 3, 100:1003] = 0
    g[260:263, 500:1003] = 0  # đường kẻ giữa hai tầng tiêu đề chỉ ở phần nhóm
    for x in xs:
        g[200:443, x:x + 3] = 0
    g[200:260, 750:753] = 255  # ô "Ngành/Khối ngành" gộp hai cột ở tầng trên
    rows = T.table_rows(g)
    words = [(1, 1, 120, 280, 30, "TT"), (1, 1, 250, 280, 100, "Chứng chỉ"), (1, 1, 650, 220, 200, "Ngành/Khối ngành"),
             (2, 1, 550, 290, 90, "Kỹ thuật"), (2, 1, 800, 290, 80, "Du lịch"),
             (3, 1, 120, 340, 30, "10"), (3, 1, 250, 340, 80, "TOEIC"), (3, 1, 600, 340, 40, "400"), (3, 1, 850, 340, 40, "470")]
    out = T.page_text(_tsv(words), rows, _tsv([]))
    assert "10 | Chứng chỉ: TOEIC | Ngành/Khối ngành: Kỹ thuật: 400 | Ngành/Khối ngành: Du lịch: 470" in out.splitlines()


def test_num_cell_only_touches_grouped_numbers():
    assert T._num_cell("1,035 000") == "1.035.000"
    assert T._num_cell("102(VJJ)") == "102(VJJ)"
    assert T._num_cell("4.0") == "4.0"


def test_remove_lines_keeps_tall_letter_strokes():
    # chữ in lớn: nét đứng cao 30 điểm ảnh trong ô không phải đường kẻ (lỗi 12/12: "hộp" thành "1ộ2", mất số 1)
    g = _grid([200, 290, 380, 470], [100, 600, 1000])
    g[230:260, 300:304] = 0
    out = T.remove_lines(g, T.table_rows(g))
    assert (out[232:258, 301] == 0).all()
    assert (out[230:260, 601] == 255).all()
