"""Bảng số trong PDF (10/12/2026): pypdf mặc định đọc bảng THEO CỘT (mọi mã số, rồi mọi số năm 2025, rồi mọi số 2024,
rồi mới tới tên chỉ tiêu), làm mất quan hệ dòng–cột–năm–đơn vị (BCTN FPT trang 169: lấy giá vốn làm doanh thu).

Chỉ khi trang có dấu hiệu đó (nhiều dòng chỉ chứa một con số), đọc lại trang bằng chế độ giữ bố cục của pypdf và dựng
mỗi dòng bảng thành một dòng tự mô tả: "Tên chỉ tiêu (mã 01) | 2025: 70.207.688.944.553 | 2024: 62.962.652.134.635".
Trang văn bản thường, trang hai cột và bảng đã đọc đúng theo dòng không bị đụng tới.
"""
from __future__ import annotations

import re
from collections import Counter

_AMOUNT = re.compile(r"^\(?[-–]?\d{1,3}(?:[.,]\d{3})+(?:,\d+)?\)?$|^\(?[-–]?\d+,\d+\)?%?$|^\(?[-–]?\d{5,}\)?$")
_YEARISH = re.compile(r"^(?:19|20)\d\d$")
_CODE = re.compile(r"^\d{1,3}[a-z]?$|^[IVX]{1,4}\.?$")
_NOTE = re.compile(r"^\d{1,2}(?:\.\d{1,2})?(?:\([a-z]\))?$|^\d{1,2}\([a-z]\)$")
_SEG = re.compile(r"\S+(?: \S+)*")  # một ô = các từ cách nhau MỘT khoảng trắng; hai khoảng trắng trở lên là ranh giới ô
_UNIT = re.compile(r"Đơn vị(?: tính)?\s*:\s*(\S+(?: \S+){0,3})", re.I)


def _is_amount(s: str) -> bool:
    return bool(_AMOUNT.match(s)) and not _YEARISH.match(s)


def looks_column_flattened(plain: str) -> bool:
    """Dấu hiệu bảng bị đọc theo cột: có chuỗi ≥4 dòng liên tiếp mà mỗi dòng chỉ là một số tiền/số liệu."""
    run = best = 0
    for line in plain.splitlines():
        s = line.strip()
        if s and _is_amount(s):
            run += 1
            best = max(best, run)
        elif s:
            run = 0
    return best >= 4


def boilerplate_lines(page_texts: list[str]) -> frozenset[str]:
    """Dòng chữ lặp lại trên nhiều trang (mục lục bên lề, đầu/chân trang) của cùng tài liệu."""
    seen: Counter[str] = Counter()
    for text in page_texts:
        seen.update({s for s in (ln.strip() for ln in text.splitlines()) if len(s) >= 4 and re.search(r"[^\W\d_]{2,}", s)})
    need = max(3, len(page_texts) // 5)
    return frozenset(s for s, n in seen.items() if n >= need)


def _segments(line: str, boilerplate: frozenset[str] = frozenset()) -> list[tuple[int, str]]:
    segs = [(m.start(), m.group(0)) for m in _SEG.finditer(line)]
    if not boilerplate:
        return segs
    out: list[tuple[int, str]] = []
    for k, (pos, t) in enumerate(segs):
        if t in boilerplate:
            continue
        nxt = segs[k + 1][1] if k + 1 < len(segs) else ""
        if re.fullmatch(r"\d{1,4}", t) and nxt in boilerplate:  # số thứ tự của mục lục bên lề ("02   DẤU ẤN 2025")
            continue
        out.append((pos, t))
    return out


def rebuild_table_page(layout: str, plain: str, boilerplate: frozenset[str] = frozenset()) -> str | None:
    """Dựng lại văn bản trang từ bản giữ bố cục; None nếu không nhận ra bảng (giữ nguyên bản thường)."""
    lines = layout.splitlines()
    segs = [_segments(ln, boilerplate) for ln in lines]
    row_idx = [i for i, sg in enumerate(segs) if sum(_is_amount(t) for _, t in sg) >= 1 and any(re.search(r"[^\W\d_]{2,}", t) for _, t in sg)]
    if len(row_idx) < 3:
        return None
    first, last = row_idx[0], row_idx[-1]
    # lề trái lặp lại (mục lục bên cạnh của báo cáo thường niên): ô nằm xa bên trái cột bắt đầu phổ biến của các dòng bảng
    left = Counter(sg[0][0] for sg in (segs[i] for i in row_idx) if sg).most_common(1)[0][0]

    def body(sg: list[tuple[int, str]]) -> list[str]:
        return [t for pos, t in sg if pos >= left - 10]

    amounts_per_row = Counter(sum(_is_amount(t) for t in body(segs[i])) for i in row_idx)
    ncols = amounts_per_row.most_common(1)[0][0]
    cols: list[str] = []
    for j in range(first - 1, max(-1, first - 8), -1):  # dòng tiêu đề cột ngay trên bảng (2025 / 2024, Số cuối năm…)
        cells = [t for t in body(segs[j]) if not _is_amount(t)]
        if len(cells) >= ncols >= 1:
            tail = cells[-ncols:]
            if all(len(c) <= 25 and (_YEARISH.match(c) or re.search(r"năm|kỳ|cuối|đầu|\d{1,2}/\d{1,2}/\d{4}|%", c, re.I)) for c in tail):
                cols = tail
                break
    unit = next((m.group(1).strip() for m in (_UNIT.search(ln) for ln in lines[: last + 1]) if m), "")
    title = ""
    for j in range(first - 1, -1, -1):
        caps = [t for t in body(segs[j]) if len(t) >= 12 and t == t.upper() and re.search(r"[^\W\d_]{3,} [^\W\d_]{2,}", t)]
        if caps:
            title = max(caps, key=len)
            break

    out_rows: list[str] = []
    used_text: set[str] = set()
    for i in range(first, last + 1):
        cells = body(segs[i])
        if not cells:
            continue
        amounts = [t for t in cells if _is_amount(t)]
        words = [t for t in cells if not _is_amount(t)]
        if not amounts:
            text = " ".join(t for t in words if not _CODE.match(t))
            if not text:
                continue
            used_text.add(text)
            if out_rows and (text.startswith("(") or text[:1].islower()):
                out_rows[-1] = out_rows[-1].replace(" |", f" {text} |", 1)  # dòng nối tiếp của tên chỉ tiêu, vd "(30 = 20 + 21 …)"
            else:
                out_rows.append(f"Nhóm: {text}")
            continue
        code = words[0] if words and _CODE.match(words[0]) else ""
        label_parts = [t for t in words[1 if code else 0:] if not _NOTE.match(t)]
        label = " ".join(label_parts).strip(" .:")
        used_text.update(label_parts)
        if not label:
            label = "(không tên)"
        name = f"{label} (mã {code})" if code else label
        if cols and len(amounts) == len(cols):
            vals = [f"{c}: {a}" for c, a in zip(cols, amounts)]
        else:
            vals = amounts
        out_rows.append(name + " | " + " | ".join(vals))
    # cổng chất lượng: chỉ thay bản thường khi bảng sạch (có tiêu đề cột khớp số cột, tên chỉ tiêu ngắn); trang biểu đồ
    # hoặc trang trộn chữ hai cột với bảng (BCTN tr. 11, 58) dựng ra dòng lẫn lộn thì giữ nguyên như trước
    data_rows = [r for r in out_rows if " | " in r]
    labels = sorted(len(r.split(" | ", 1)[0]) for r in data_rows)
    if (len(data_rows) < 3 or not cols
            or sum(1 for r in data_rows if all(f"{c}: " in r for c in cols)) < 0.8 * len(data_rows)
            or labels[len(labels) // 2] > 90
            or sum(1 for r in data_rows if r.startswith("(không tên)")) > 0.1 * len(data_rows)):
        return None
    caption = " | ".join(x for x in (f"Bảng: {title}" if title else "Bảng", f"Đơn vị: {unit}" if unit else "",
                                    f"Cột: {', '.join(cols)}" if cols else "") if x)
    # phần chữ còn lại của trang: bản thường bỏ đi phần dư của bảng bị đọc theo cột (số trần, mã, tên chỉ tiêu đã dựng lại)
    rest = []
    for line in plain.splitlines():
        s = line.strip()
        if (not s or _is_amount(s) or _CODE.match(s) or _NOTE.match(s) or s in used_text or s in boilerplate
                or (title and s.startswith(title[:30]))):
            continue
        if re.fullmatch(r"(?:Mã số|Thuyết\s+minh|(?:19|20)\d\d)(?:\s+(?:Mã số|Thuyết\s+minh|(?:19|20)\d\d))*", s):
            continue
        rest.append(s)
    return "\n".join([caption, *out_rows]) + ("\n\n" + "\n".join(rest) if rest else "")


def table_aware_page_text(page, plain: str, boilerplate: frozenset[str] = frozenset()) -> str:
    """Văn bản trang: giữ bản thường, chỉ dựng lại khi bảng bị đọc theo cột và bản giữ bố cục nhận ra được bảng."""
    if not plain or not looks_column_flattened(plain):
        return plain
    try:
        layout = page.extract_text(extraction_mode="layout") or ""
    except Exception:  # pypdf cũ / trang lỗi: giữ bản thường
        return plain
    return rebuild_table_page(layout, plain, boilerplate) or plain
