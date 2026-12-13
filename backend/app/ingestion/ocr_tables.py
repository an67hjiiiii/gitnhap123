"""Dựng lại bảng có kẻ ô trên trang scan (10/12/2026).

Tesseract tự chia trang thành khối chữ nên đọc bảng theo cột: tên ngành, mã, đơn giá, mức học phí rời nhau
(bảng học phí K29, bảng chứng chỉ ngoại ngữ trong kế hoạch tốt nghiệp). Ở đây tìm đường kẻ bằng OpenCV, chia
lưới theo từng hàng, đặt từng từ OCR (TSV) vào ô theo tâm, rồi xuất mỗi hàng thành ``ô | Tên cột: ô | …``.
Trang không có bảng kẻ ô trả ``None`` để giữ nguyên cách OCR cũ.
"""
from __future__ import annotations

import re

import cv2
import numpy as np

_INDEX_HEADER = re.compile(r"^(?:stt|tt|no\.?|#)$", re.I)


def _clusters(values, gap: int) -> list[int]:
    out: list[list[int]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= gap:
            out[-1].append(v)
        else:
            out.append([v])
    return [int(round(sum(c) / len(c))) for c in out]


def _line_masks(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    h, w = mask.shape
    horiz = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, w // 25), 1)))
    vert = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(25, h // 60))))
    return horiz, vert


def table_rows(gray: np.ndarray) -> list[tuple[int, int, list[int]]]:
    """Các hàng của bảng kẻ ô: (y trên, y dưới, các x đường kẻ dọc). Rỗng nếu trang không có bảng."""
    h, w = gray.shape
    horiz, vert = _line_masks(gray)
    ys = _clusters([y for y in range(h) if horiz[y].sum() / 255 >= w * .2], 6)
    rows = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 15 or y1 - y0 > h * .25:
            continue
        inner = vert[y0 + 4:y1 - 4]
        if inner.size == 0:
            continue
        cols = np.where(inner.sum(axis=0) / 255 >= inner.shape[0] * .8)[0]
        xs = _clusters(cols.tolist(), 8)
        if len(xs) >= 2:  # hàng tiêu đề nhóm ("II  TRƯỜNG …") chỉ có viền trái/phải nhưng vẫn thuộc bảng
            rows.append((y0, y1, xs))
    # bảng thật có từ 3 hàng chia từ 2 ô trở lên
    return rows if sum(len(xs) >= 3 for *_, xs in rows) >= 3 else []


def remove_lines(gray: np.ndarray, rows: list[tuple[int, int, list[int]]]) -> np.ndarray:
    horiz, vert = _line_masks(gray)
    # chỉ xóa nét dọc nằm trên đường kẻ đã nhận ra: chữ in lớn có nét h, l, p, 1 cao hơn ngưỡng lọc nên từng bị xóa nhầm
    border = np.zeros_like(vert)
    for y0, y1, xs in rows:
        for x in xs:
            border[max(0, y0 - 4):y1 + 5, max(0, x - 6):x + 7] = 255
    vert = cv2.bitwise_and(vert, border)
    lines = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((3, 3), np.uint8))
    out = gray.copy()
    out[lines > 0] = 255
    return out


def _words(tsv: str) -> list[dict]:
    out = []
    for line in tsv.splitlines()[1:]:
        p = line.split("\t")
        if len(p) < 12 or not p[11].strip() or not re.fullmatch(r"\d+(?:\.\d+)?", p[10]):  # conf -1: không phải từ
            continue
        text = p[11].strip().strip("|").strip()
        if not text:
            continue
        x, y, ww, hh = (int(p[i]) for i in (6, 7, 8, 9))
        out.append({"text": text, "x": x, "y": y, "w": ww, "h": hh, "cx": x + ww / 2, "cy": y + hh / 2,
                    "key": (int(p[2]), int(p[3]), int(p[4]))})
    return out


def _join(words: list[dict]) -> str:
    """Chữ trong một ô: gom theo dòng (gần nhau theo y) rồi trái sang phải."""
    lines: list[list[dict]] = []
    for wd in sorted(words, key=lambda d: d["cy"]):
        if lines and abs(wd["cy"] - lines[-1][-1]["cy"]) <= max(8, wd["h"] * .6):
            lines[-1].append(wd)
        else:
            lines.append([wd])
    return " ".join(" ".join(d["text"] for d in sorted(ln, key=lambda d: d["x"])) for ln in lines).strip()


def _num_cell(t: str) -> str:
    """Ô số OCR lẫn dấu ("16,560.000", "1,035 000") → một kiểu nghìn "16.560.000"."""
    m = re.fullmatch(r"\d{1,3}(?:[.,\s]\d{3})+", t.strip())
    return format(int(re.sub(r"\D", "", t)), ",").replace(",", ".") if m else t


def page_text(tsv: str, rows: list[tuple[int, int, list[int]]], outside_tsv: str | None = None) -> str:
    """tsv: chữ đọc trên ảnh đã xoá đường kẻ (lấy ô bảng); outside_tsv: chữ ngoài bảng (vùng bảng đã tô trắng)."""
    words = _words(tsv)
    items: list[tuple[float, str]] = []  # (y, dòng) để xếp lại theo thứ tự đọc
    used: set[int] = set()
    tables: list[list[tuple[int, int, list[int]]]] = []
    for row in rows:
        if tables and abs(row[0] - tables[-1][-1][1]) <= 6:
            tables[-1].append(row)
        else:
            tables.append([row])
    for table in tables:
        grid: list[tuple[list[tuple[int, int]], list[str]]] = []
        for y0, y1, xs in table:
            cells = list(zip(xs, xs[1:]))
            texts = []
            for x0, x1 in cells:
                inside = [i for i, wd in enumerate(words) if i not in used and y0 <= wd["cy"] < y1 and x0 <= wd["cx"] < x1]
                used.update(inside)
                texts.append(_num_cell(_join([words[i] for i in inside])))
            grid.append((cells, texts))
        # tiêu đề: các hàng đầu không có chữ số; ghép tầng trên vào cột bên dưới theo phần giao nhau
        n_head = 0
        # hàng nhóm ("I | TRƯỜNG CÔNG NGHỆ …", ≤2 ô) không phải tiêu đề cột
        most = max(len(c) for c, _ in grid)
        while n_head < len(grid) - 1 and len(grid[n_head][0]) >= min(3, most) and not any(re.search(r"\d", t) for t in grid[n_head][1]):
            n_head += 1
        header: list[tuple[int, int, str]] = []
        for cells, texts in grid[:n_head]:
            for (x0, x1), t in zip(cells, texts):
                if not t:
                    continue
                # ô tầng trên phủ cả ô này (kể cả phần còn lại sau khi đã tách) → ghép "trên: dưới"
                over = [i for i, (a, b, _) in enumerate(header) if a <= x0 + 8 and b >= x1 - 8]
                if over:
                    a, b, s = header[over[0]]
                    header[over[0]:over[0] + 1] = []
                    header.append((x0, x1, f"{s}: {t}" if s != t else s))
                    if a < x0 - 8:
                        header.append((a, x0, s))
                    if b > x1 + 8:
                        header.append((x1, b, s))
                else:
                    header.append((x0, x1, t))
        header.sort()
        if header:
            items.append((table[0][0], ""))
            items.append((table[0][0] + .1, " | ".join(t for *_, t in header)))
        for k, (cells, texts) in enumerate(grid[n_head:]):
            parts = []
            for (x0, x1), t in zip(cells, texts):
                if not t:
                    continue
                hit = max(header, key=lambda hd: min(x1, hd[1]) - max(x0, hd[0]), default=None)
                single = hit and (x1 - x0) <= (hit[1] - hit[0]) * 1.5 and min(x1, hit[1]) - max(x0, hit[0]) > 0
                label = hit[2] if single and not _INDEX_HEADER.match(hit[2]) else ""
                parts.append(f"{label}: {t}" if label else t)
            if parts:
                items.append((table[n_head + k][0] + .2, " | ".join(parts)))
        items.append((table[-1][1], ""))
    # chữ ngoài bảng: giữ dòng theo bố cục Tesseract
    lines: dict[tuple, list[dict]] = {}
    rest = _words(outside_tsv) if outside_tsv is not None else [wd for i, wd in enumerate(words) if i not in used]
    for wd in rest:
        lines.setdefault(wd["key"], []).append(wd)
    for ln in lines.values():
        items.append((min(d["y"] for d in ln), " ".join(d["text"] for d in sorted(ln, key=lambda d: d["x"]))))
    items.sort(key=lambda it: it[0])
    text = "\n".join(t for _, t in items)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def recognize_table_page(gray: np.ndarray, run_tsv) -> str | None:
    """Trang có bảng kẻ ô → chữ đã dựng hàng; không có bảng → None. run_tsv(ảnh xám, psm) trả TSV của Tesseract."""
    rows = table_rows(gray)
    if not rows:
        return None
    # psm 11 (chữ thưa) đọc từng ô sạch hơn hẳn chế độ tự chia khối trên bảng
    cells = run_tsv(remove_lines(gray, rows), "11")
    outside = gray.copy()
    for y0, y1, xs in rows:
        outside[y0:y1 + 1, xs[0]:xs[-1] + 1] = 255
    return page_text(cells, rows, run_tsv(outside, "3"))
