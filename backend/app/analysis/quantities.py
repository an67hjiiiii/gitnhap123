"""Đọc và so con số có đơn vị trong quy định và trong tình huống (tiền, ngày, giờ, điểm, tín chỉ…), không dùng mô hình.

Một chỗ dùng chung cho Kiểm tra điều kiện, Duyệt đơn từ và tìm cấp duyệt. 13/12: bản cũ lấy hai chữ đứng sát trước con số
làm tên tiêu chí nên so "18 tín chỉ" với điểm 3,45, đọc "30.000.000" thành 30 và bỏ qua mọi câu "không quá N".
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass


def number(value: object) -> float | None:
    """Số trong ô bảng hoặc chuỗi: '3,4' / '3.4' / '1.200.000' / '75%'; không đọc được thì None."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if math.isfinite(value) else None
    text = str(value or "").strip().replace(" ", "").rstrip("%")
    if not text:
        return None
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", text):  # 1.200.000 hoặc 1.200.000,5
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):  # 1,200,000
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        out = float(text)
    except ValueError:
        return None
    return out if math.isfinite(out) else None


def flat(text: str) -> str:
    """Bỏ dấu, chữ thường, GIỮ NGUYÊN độ dài để vị trí tìm được khớp với câu gốc (dạng NFC)."""
    return "".join((unicodedata.normalize("NFD", "d" if c in "đĐ" else c).encode("ascii", "ignore").decode()[:1] or " ")
                   for c in unicodedata.normalize("NFC", text or "")).lower()


_NUM = r"\d+(?:[.,]\d+)*"
_SCALE = {"ty": 1e9, "trieu": 1e6, "nghin": 1e3, "ngan": 1e3}
_UNIT_WORDS = r"dong|vnd|ngay|gio|phut|tuan|thang|nam|tuoi|tin chi|diem|bao gia|lan|%"
_QTY = re.compile(rf"(?P<num>{_NUM})(?:\s*(?P<scale>ty|trieu|nghin|ngan)\b)?(?:\s*(?P<unit>%|(?:{_UNIT_WORDS[:-2]})\b))?")
_UNIT = re.compile(rf"\b(?:{_UNIT_WORDS[:-2]})\b")
# ngày tháng, số thứ tự Điều/khoản, mã biểu mẫu và năm lịch không phải đại lượng để so
_NOISE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b(?:dieu|khoan|muc|chuong|(?<!hoc )phan)\s+\d+(?:\.\d+)*|^\s*(?:\d{1,2}|[a-z])[.)](?=\s)|\b[a-z]{1,6}-\d+\b"
                    r"|\bnam\s+(?:hoc\s+)?(?:19|20)\d\d\b(?:\s*-\s*(?:19|20)\d\d\b)?", re.M)
_STOP = set("so la co duoc phai cua trong moi cho khi thi voi cac nhung mot muc va hoac tu den tro len xuong toi da thieu it nhat khong chua qua"
            " vuot duoi tren hon du lon nho cao thap neu nay do boi theo ve o tai de deu tat ca truoc sau sinh vien nguoi nhan".split())


def _blank(m: re.Match) -> str:
    return " " * len(m.group())


def _clean(text: str) -> str:
    return _NOISE.sub(_blank, flat(text))


def _content(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", _UNIT.sub(" ", text)) if len(w) > 1 and w not in _STOP}


def _norm(value: float, scale: str | None, unit: str) -> tuple[float, str]:
    if scale:
        return value * _SCALE[scale], "dong"
    return (value, "dong") if unit == "vnd" else (value, unit)


@dataclass(frozen=True)
class Fact:
    value: float
    unit: str
    words: frozenset[str]
    every: bool   # "mọi / tất cả / thấp nhất": đúng cho mọi mục cùng tên
    negated: bool
    text: str     # câu chữ gốc để hiển thị


def facts(case: str) -> list[Fact]:
    """Các con số trong tình huống kèm tên của chúng: "Số ngày phép còn lại: 8; đăng ký 18 tín chỉ"."""
    raw = unicodedata.normalize("NFC", case or "")
    text, out, start = _clean(raw), [], 0
    for end in [m.end() for m in re.finditer(r"[;\n?!]|,\s(?!\d)|\.(?=\s|$)|\bva\b", text)] + [len(text)]:
        part, offset, start = text[start:end], start, end
        hits = [m for m in _QTY.finditer(part) if number(m.group("num")) is not None]
        for i, m in enumerate(hits):
            before = part[hits[i - 1].end() if i else 0:m.start()]
            after = part[m.end():] if i + 1 == len(hits) else ""
            unit = m.group("unit") or ""
            if not unit and not m.group("scale"):  # đơn vị nằm ở tên mục: "Số tiền (đồng): 15.000.000", "Số giờ: 10"
                inside = re.search(rf"\(\s*({_UNIT_WORDS[:-2]})\b", before)
                named = inside or _UNIT.search(before)
                unit = named.group(1) if inside else named.group() if named else ""
            value, unit = _norm(number(m.group("num")), m.group("scale"), unit)
            label = before + " " + after
            out.append(Fact(value, unit, frozenset(_content(label)), bool(re.search(r"\b(moi|tat ca|cac|thap nhat|deu)\b", label)),
                            bool(re.search(r"\b(khong|chua)\b", before)), raw[offset:offset + len(part)].strip(" ;,.\n")))
    return out


_OP = {"khong duoc vuot qua": "<=", "khong vuot qua": "<=", "khong duoc qua": "<=", "khong qua": "<=", "toi da": "<=", "cham nhat": "<=",
       "khong duoi": ">=", "khong it hon": ">=", "khong thap hon": ">=", "toi thieu": ">=", "it nhat": ">=", "tu du": ">=", "tu": ">=", "du": ">=",
       "vuot qua": ">", "lon hon": ">", "cao hon": ">", "nhieu hon": ">", "tren": ">", "hon": ">", "qua": ">",
       "nho hon": "<", "thap hon": "<", "it hon": "<", "duoi": "<", "den": "<="}
_BOUND = re.compile(rf"(?:\b(?P<op>{'|'.join(sorted(_OP, key=len, reverse=True))})\s+(?:la\s+)?)?{_QTY.pattern}(?P<post>(?:\s+lien tiep|\s+lam viec)?\s+tro (?:len|xuong))?")


@dataclass(frozen=True)
class Bound:
    op: str
    value: float
    unit: str
    name: frozenset[str]   # tên tiêu chí đứng trước con số
    words: frozenset[str]  # cả phần sau con số
    start: int
    end: int

    def holds(self, value: float) -> bool:
        return {">=": value >= self.value - 1e-9, ">": value > self.value + 1e-9,
                "<=": value <= self.value + 1e-9, "<": value < self.value - 1e-9}[self.op]


def bounds(rule: str) -> list[Bound]:
    """Các ngưỡng số trong một câu quy định: "từ 5 ngày trở lên", "dưới 10.000.000 đồng", "từ 1 đến 3 ngày"."""
    text = _clean(rule)
    hits = [m for m in _BOUND.finditer(text) if (m.group("op") or m.group("post")) and number(m.group("num")) is not None]
    out: list[Bound] = []
    for i, m in enumerate(hits):
        before = re.split(r"\bva\b|[,;)]", text[hits[i - 1].end() if i else 0:m.start()])[-1]
        after = text[m.end():hits[i + 1].start() if i + 1 < len(hits) else len(text)]
        op = ("<=" if "xuong" in m.group("post") else ">=") if m.group("post") else _OP[m.group("op")]
        unit, scale = m.group("unit") or "", m.group("scale")
        if m.group("op") in ("den", "duoi") and out and not before.strip():  # vế sau của khoảng "từ 1 đến 3 ngày" / "từ 5 đến dưới 10 ngày"
            name = set(out[-1].name)
            value, unit = _norm(number(m.group("num")), scale, unit or out[-1].unit)
            if not out[-1].unit or (scale and out[-1].value < 1000):
                factor = _SCALE[scale] if scale and out[-1].value < 1000 else 1
                out[-1] = Bound(out[-1].op, out[-1].value * factor, unit, out[-1].name, out[-1].words, out[-1].start, out[-1].end)
        else:
            name = _content(before) or (set(out[-1].name) if out else set())  # "không quá 40 giờ trong 1 tháng và không quá 200 giờ…": cùng một tên
            if not unit and not scale and (named := _UNIT.search(before)):
                unit = named.group()
            value, unit = _norm(number(m.group("num")), scale, unit)
        out.append(Bound(op, value, unit, frozenset(name), frozenset(name | _content(after)), m.start(), m.end()))
    return out


def match(bound: Bound, known: list[Fact], loose: tuple[str, ...] = ()) -> list[Fact]:
    """Dữ kiện nói về đúng tiêu chí của ngưỡng: cùng đơn vị và trùng tên nhiều nhất; không chắc thì trả rỗng để không đoán.
    loose: đơn vị mà khi tình huống chỉ có một con số thì nhận luôn, dù tên khác ("Giá trị (đồng)" với "Đề nghị mua sắm từ…")."""
    same = [f for f in known if f.unit == bound.unit or not f.unit or not bound.unit]
    scored = []
    for f in same:
        shared = bound.words & f.words
        # quá nửa tên tiêu chí: "học phần" không khớp "điểm trung bình học kỳ" dù cùng có chữ "học"
        near = bool(shared) and (2 * len(bound.name & f.words) > len(bound.name) > 0 or 2 * len(shared) >= len(f.words))
        if near:
            scored.append(((len(shared), len(shared) / len(f.words)), f))
    if scored:
        top = max(s for s, _ in scored)
        return [f for s, f in scored if s == top]
    exact = [f for f in known if f.unit and f.unit == bound.unit]
    return exact if len(exact) == 1 and bound.unit in ("tuoi", *loose) else []


def check(bound: Bound, known: list[Fact], loose: tuple[str, ...] = ()) -> tuple[bool | None, Fact | None]:
    """(đạt / không đạt / chưa rõ, dữ kiện đã dùng). Dữ kiện phủ định hoặc trái nhau thì chưa rõ."""
    hits = match(bound, known, loose)
    if not hits or any(f.negated for f in hits):
        return None, None
    results = {bound.holds(f.value) for f in hits}
    return (results.pop(), hits[0]) if len(results) == 1 else (None, None)
