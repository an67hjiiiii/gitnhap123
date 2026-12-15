"""Đèn báo độ tin cậy: đối chiếu từng ý của câu trả lời với các đoạn tài liệu mà lượt chạy đã đọc.

Cách làm nhẹ, chạy tại máy, không gọi mô hình. Đánh giá theo từng câu để một câu thiếu căn cứ không bị che bởi điểm trung bình.
- Câu văn: tìm đoạn có tỷ lệ từ nội dung trùng cao nhất; con số trong câu phải có trong đoạn đó, trong đoạn khác (cùng đơn vị)
  hoặc là kết quả phép tính đã kiểm ở bảng.
- Dòng bảng có số lượng, đơn giá, thành tiền: máy nhân lại, nguồn là dòng đơn giá trong bảng giá và dòng số lượng trong danh sách
  (13/12: trước đây so theo chữ nên dòng "Tổng tiền hàng 5.180.000" trỏ sang Quy trình bán hàng và cả bảng bị báo "Cần kiểm tra").
Giới hạn: đối chiếu theo từ ngữ nên câu diễn đạt lại có thể bị đánh "cần kiểm tra"; mức thấp nhất là "chưa thấy căn cứ", không
kết luận là sai.
"""

from __future__ import annotations

import re

from app.analysis.evaluation import _content_tokens, _fold
from app.analysis.traceability import _numbers
from app.core.types import SourceChunk

SUPPORTED, WEAK = 0.6, 0.35
_CHUNK_ID = re.compile(r"src_[0-9a-f]+_c\d+", re.I)
_CHUNK_REF = re.compile(r"\(?(?:chunk(?:_id)?:?\s*)?\[?src_[0-9a-f]+_c\d+\]?\)?", re.I)
# dòng không phải ý cần đối chiếu: tiêu đề, câu hỏi nhắc lại, câu dẫn vào danh sách, ghi chú do hệ thống thêm, dòng liệt kê mã nguồn
_SYSTEM_NOTE = re.compile(r"^>\s*\*\*(?:Chưa thấy nguồn|No source found|Chưa đối chiếu được|Lưu ý căn cứ|Lưu ý hiệu lực|Cần kiểm tra lại)", re.I)
_LABEL_LINE = re.compile(r"^\W*(?:nguồn|sources?|citations?(?: ids?)?)\W*:", re.I)
_ENUM = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
# phần chỉ chỗ ("theo Điều 2 khoản 1 của OQ_03", "(A.5)"): số trong đó không phải số liệu
_REF_NUM = re.compile(r"\b(?:điều|khoản|mục|phần|chương|trang|bước|tr\.|article|section|page)\s+[A-Z]?\.?\d+(?:\.\d+)*|\b[A-Z]\.\d+(?:\.\d+)*\b|\b[A-Z]{2,}[_-]\d+\w*", re.I)
_ARTICLE = re.compile(r"\bđiều\s+(\d+)\b", re.I)
_UNIT_NUM = re.compile(r"(\d+(?:[.,]\d+)*)\s*(%|[^\W\d_]+)?")
_NEG = re.compile(r"\b(?:không|chưa)\s+(?:được|phải|cần|đủ|thuộc|áp dụng|miễn)\b", re.I)
_DEPT = re.compile(r"\b(?:bộ phận|phòng|ban)\s+([A-ZĐ][\wÀ-ỹ]*(?:\s+[a-zà-ỹ]+)?)")
_MEASURE = r"(\d+(?:[.,]\d+)*)\s*(đồng|đ|vnđ|vnd|km|%|ngày|tháng|năm|giờ)(?!\w)"
_OPS = {"trên": ">", "hơn": ">", "vượt": ">", "lớn hơn": ">", ">": ">", "dưới": "<", "nhỏ hơn": "<", "<": "<", "từ": "≥", "đạt": "≥", "≥": "≥",
        "tối thiểu": "≥", "ít nhất": "≥", "≤": "≤", "không quá": "≤", "không vượt quá": "≤", "tối đa": "≤", "trong phạm vi": "≤", "trong vòng": "≤"}
_COMPARE = re.compile(_MEASURE + r"[^\d\n.;]{0,60}?(?<!\w)(trong phạm vi|trong vòng|không vượt quá|không quá|lớn hơn|nhỏ hơn|tối thiểu|tối đa|ít nhất|trên|hơn|vượt|dưới|từ|đạt|[<>≥≤])\s*(?:là\s+)?" + _MEASURE, re.I)


def _sentences(line: str) -> list[str]:
    # dấu ; trong ngoặc là của câu trích ("từ 5.000.000 đồng; không quá 20 km"), không phải hết ý; "… không? | Vận hành" là một ô bảng chép lại
    held = re.sub(r"«[^»]*»|“[^”]*”|\"[^\"]*\"|\([^()]*\)", lambda m: m.group(0).replace("; ", ";\x00"), line)
    return [s.replace("\x00", " ").strip() for s in re.split(r"(?<=[.!?;])\s+(?!\|)", held) if s.strip()]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _units(answer: str) -> list[tuple[str, object]]:
    """Câu trả lời thành các ý: ("claim", câu) và ("table", các dòng của một bảng)."""
    text = re.sub(r"\n\s*Nguồn:.*$", "", (answer or "").strip(), flags=re.S)
    out: list[tuple[str, object]] = []
    table: list[list[str]] = []
    for line in [*text.splitlines(), ""]:
        row = line.strip()
        if row.count("|") >= 2 and not row.startswith(">"):
            if not re.fullmatch(r"[\s|:\-]+", row):
                table.append(_cells(row))
            continue
        if table:
            out.append(("table", table))
            table = []
        if not row or row.startswith("#") or _SYSTEM_NOTE.match(row) or _LABEL_LINE.match(_CHUNK_REF.sub("", row)):
            continue
        row = _ENUM.sub("", row).strip()
        bare = _CHUNK_REF.sub("", row).strip()
        if re.fullmatch(r"\*\*[^*\d]{1,90}\*\*:?", bare) or (bare.isupper() and not re.search(r"\d", bare)):
            continue
        out += [("claim", s) for s in _sentences(row)]
    return out


def _is_claim(sentence: str) -> bool:
    plain = _CHUNK_REF.sub("", sentence).replace("*", "").strip()
    return len(_content_tokens(plain)) >= 3 and not plain.endswith(("?", ":"))


def answer_sentences(answer: str) -> list[str]:
    """Câu có nội dung của câu trả lời: bỏ dòng "Nguồn:", mã đoạn, tiêu đề, câu dẫn; câu dưới 3 từ nội dung bị bỏ qua."""
    return [_CHUNK_REF.sub("", s).strip() for kind, s in _units(answer) if kind == "claim" and _is_claim(s)]


def _bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    return set(zip(tokens, tokens[1:]))


def _value(text: str) -> int | None:
    """"2.070.000 đ" → 2070000; không nhận số thập phân hay ô có nhiều số."""
    found = re.findall(r"\d+(?:[.,]\d+)*", text or "")
    if len(found) != 1:
        return None
    raw = re.sub(r"[.,](?=\d{3}(?!\d))", "", found[0])
    return int(raw) if raw.isdigit() else None


def _vnd(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _quote(text: str, words: set[str], nums: set[str], limit: int = 260) -> str:
    """Dòng (hoặc câu) của đoạn nguồn nói gần nhất với ý đang kiểm."""
    parts = [p for ln in (text or "").splitlines() for p in (_sentences(ln) if "|" not in ln else [ln.strip()]) if p.strip() and not p.startswith("#")]
    best = max(parts, key=lambda p: len(words & set(_content_tokens(p))) + 2 * len(nums & _numbers(p)), default="")
    best = " · ".join(c for c in _cells(best) if c) if "|" in best else best.replace("**", "")
    return best if len(best) <= limit else best[:limit].rsplit(" ", 1)[0] + "…"


def best_quote(sentence: str, text: str) -> str:
    return _quote(text, set(_content_tokens(sentence)), _numbers(sentence))


def _source(chunk: SourceChunk, role: str, quote: str) -> dict:
    return {"chunk_id": chunk.chunk_id, "source_name": chunk.source_name, "role": role, "quote": quote}


def _row(text: str, level: str, score: float, *, sources=(), missing=(), kind="claim", calc=None, note=None) -> dict:
    first = sources[0] if sources else {}
    return {"text": text, "level": level, "score": round(score, 3), "missing_numbers": list(missing), "chunk_id": first.get("chunk_id"),
            "source_name": first.get("source_name"), "kind": kind, "calc": calc, "note": note, "sources": list(sources)}


def _line_with(name: str, value: int, chunks: list[SourceChunk], *, skip: str | None = None) -> tuple[SourceChunk, str] | None:
    """Dòng bảng trong tài liệu có đúng món này và đúng con số này."""
    want, best = set(_content_tokens(name)), None
    for c in chunks:
        if c.chunk_id == skip:
            continue
        for line in (c.text or "").splitlines():
            if "|" not in line or not any(_value(re.sub(r"(?i)[^\d.,\s]+", " ", cell)) == value for cell in _cells(line)):
                continue
            hit = len(want & set(_content_tokens(line))) / max(1, len(want))
            if hit >= .6 and (best is None or hit > best[0]):
                best = (hit, c, " · ".join(x for x in _cells(line) if x))
    return best[1:] if best else None


def _pair_for(name: str, amount: int, chunks: list[SourceChunk]) -> tuple[int, int] | None:
    """Số lượng và đơn giá của món này ở hai tài liệu khác nhau, nhân ra đúng thành tiền (bảng gọn chỉ ghi "Dòng hàng | Thành tiền")."""
    want, vals = set(_content_tokens(name)), []
    for c in chunks:
        for line in (c.text or "").splitlines():
            if "|" in line and len(want & set(_content_tokens(line))) / max(1, len(want)) >= .6:
                vals += [(v, c.chunk_id) for cell in _cells(line) if (v := _value(re.sub(r"(?i)[^\d.,\s]+", " ", cell)))]
    return next(((q, p) for p, pc in vals for q, qc in vals if qc != pc and 1 < q < p and q * p == amount), None)


def _table_rows(rows: list[list[str]], chunks: list[SourceChunk], computed: set[str]) -> list[dict]:
    head = [_fold(c.replace("*", "")) for c in rows[0]]
    col = lambda *keys: next((i for i, h in enumerate(head) if any(k in h for k in keys)), None)  # noqa: E731
    name_i, qty_i, price_i, sum_i = col("ten hang", "san pham", "mat hang", "hang hoa", "ten"), col("so luong"), col("don gia", "gia ban"), col("thanh tien")
    name_i = 0 if name_i is None else name_i  # "Dòng hàng", "Nội dung"…: cột đầu là tên món
    out: list[dict] = []
    amounts: list[int] = []
    prices: dict[str, dict] = {}
    for cells in rows[1:]:
        cells = [_CHUNK_REF.sub("", c).replace("*", "").strip() for c in cells]
        text = " · ".join(c for c in cells if c and c != "-")
        # 15/12: mô hình có lúc bỏ cột số lượng, đơn giá: vẫn tính lại được nếu tài liệu có đủ hai số đó
        compact = len(cells) == len(head) and sum_i is not None and None in (qty_i, price_i)
        if len(cells) != len(head) or (None in (qty_i, price_i, sum_i) and not compact):
            # bảng không phải bảng tính tiền: mỗi dòng là một ý so theo chữ
            if len(_content_tokens(text)) >= 3:
                out.append(ground_sentence(text, chunks, computed))
            continue
        amount = _value(cells[sum_i])
        if amounts and not (qty_i is not None and _value(cells[qty_i])) and amount is not None and any("tong" in _fold(c) for c in cells):
            total, calc = sum(amounts), " + ".join(map(_vnd, amounts))
            if total == amount:
                computed.add(str(amount))
                out.append(_row(text, "supported", 1.0, kind="calc", calc=f"{calc} = {_vnd(total)}", sources=list(prices.values()), note="Máy đã cộng lại các dòng"))
            else:
                out.append(_row(text, "unsupported", 0.0, kind="calc", calc=f"{calc} = {_vnd(total)}", missing=[_vnd(amount)],
                                note=f"Cộng lại được {_vnd(total)}, câu trả lời ghi {_vnd(amount)}"))
            continue
        if compact:
            if not (pair := _pair_for(cells[name_i], amount, chunks) if amount else None):
                if len(_content_tokens(text)) >= 3:
                    out.append(ground_sentence(text, chunks, computed))
                continue
            qty, price = pair
        else:
            qty, price = _value(re.sub(r"(?i)[^\d.,\s]+", " ", cells[qty_i])), _value(cells[price_i])
        if None in (qty, price, amount):
            out.append(_row(text, "unsupported", 0.0, kind="calc", note="Dòng chưa đủ số lượng, đơn giá và thành tiền để tính lại"))
            continue
        calc, found = f"{_vnd(qty)} × {_vnd(price)} = {_vnd(qty * price)}", _line_with(cells[name_i], price, chunks)
        listed = _line_with(cells[name_i], qty, chunks, skip=found[0].chunk_id if found else None)
        sources = ([_source(found[0], "Đơn giá", found[1])] if found else []) + ([_source(listed[0], "Số lượng", listed[1])] if listed else [])
        amounts.append(amount)
        if qty * price != amount:
            out.append(_row(text, "unsupported", 0.0, kind="calc", calc=calc, sources=sources, missing=[_vnd(amount)],
                            note=f"Tính lại được {_vnd(qty * price)}, câu trả lời ghi {_vnd(amount)}"))
        elif not found:
            out.append(_row(text, "unsupported", 0.0, kind="calc", calc=calc, sources=sources, missing=[_vnd(price)], note="Không thấy đơn giá này trong tài liệu"))
        else:
            computed.add(str(amount))
            prices.setdefault(found[0].chunk_id, _source(found[0], "Bảng giá", "Các đơn giá dùng trong bảng"))
            out.append(_row(text, "supported", 1.0, kind="calc", calc=calc, sources=sources, note="Máy đã nhân lại"))
    if amounts and all(r["level"] == "supported" for r in out):
        computed.add(str(sum(amounts)))  # tổng ghi ngoài bảng ("Tổng tiền hàng: …") cũng được đối chiếu
    return out


def _comparisons(sentence: str) -> tuple[list[str], bool]:
    """Phép so ngay trong câu ("5.180.000 đ (trên 5.000.000 đ)"): (cách viết gọn, mọi phép so đều đúng)."""
    money = {"đồng", "đ", "vnđ", "vnd"}
    shown, ok = [], True
    for m in _COMPARE.finditer(sentence.replace("*", "")):
        a, ua, op, b, ub = m.groups()
        ua, ub, op = ua.casefold(), ub.casefold(), _OPS[op.casefold()]
        if ua != ub and not {ua, ub} <= money:
            continue
        x, y = (float(re.sub(r"[.,](?=\d{3}(?!\d))", "", n).replace(",", ".")) for n in (a, b))
        good = {">": x > y, "<": x < y, "≥": x >= y, "≤": x <= y}[op]
        shown.append(f"{a} {op} {b}" + ("" if good else " (sai)"))
        ok = ok and good
    return shown, ok


def _best_chunk(sentence: str, chunks: list[SourceChunk]) -> tuple[SourceChunk | None, float]:
    tokens = _content_tokens(_CHUNK_REF.sub("", sentence))
    words, pairs = set(tokens), _bigrams(tokens)
    cited, folded = set(_CHUNK_ID.findall(sentence)), _fold(sentence)
    best: tuple[SourceChunk | None, float, float] = (None, 0.0, -1.0)
    for c in chunks:
        have = _content_tokens(c.text)
        score = 0.7 * len(words & set(have)) / max(1, len(words)) + 0.3 * (len(pairs & _bigrams(have)) / len(pairs) if pairs else 0)
        # từ nằm gọn trong một dòng đáng tin hơn từ rải khắp đoạn ("được miễn phí giao hàng" từng trỏ sang Quy trình bán hàng)
        lines = [_content_tokens(ln) for ln in (c.text or "").splitlines()]
        line = max((len(words & set(t)) + len(pairs & _bigrams(t)) for t in lines), default=0) / max(1, len(words) + len(pairs))
        # câu tự nêu mã văn bản ("theo OQ_03") hoặc tự ghi nguồn: ưu tiên đúng tài liệu đó khi điểm gần nhau
        code = re.match(r"[A-Za-z]{2,}[_-]\d+", c.source_name or "")
        rank = score + .6 * line + (.15 if code and _fold(code.group(0)) in folded else 0) + (.08 if c.chunk_id in cited else 0)
        if rank > best[2]:
            best = (c, score, rank)
    return best[0], best[1]


def ground_sentence(sentence: str, chunks: list[SourceChunk], computed: set[str] | None = None) -> dict:
    """Một câu: mức căn cứ, đoạn nguồn kèm câu trích, phép so trong câu, lý do khi chưa chắc."""
    text = _CHUNK_REF.sub("", sentence).strip()
    chunk, score = _best_chunk(sentence, chunks)
    claim = _REF_NUM.sub(" ", text)
    nums, words = _numbers(claim), set(_content_tokens(claim))
    if chunk is None:
        return _row(text, "unsupported", 0.0, missing=sorted(nums))
    sources = [_source(chunk, "Căn cứ", _quote(chunk.text, words, nums))]
    have, missing = _numbers(chunk.text), []
    units = {_numbers(n).pop(): _fold(u or "") for n, u in _UNIT_NUM.findall(claim)}
    for n in sorted(nums - have):
        if n in (computed or set()):
            continue
        # số lấy từ tài liệu khác ("cách kho 9 km" trong danh sách khách gửi): phải đi cùng đúng đơn vị
        other = next(((c, ln) for c in chunks if c.chunk_id != chunk.chunk_id for ln in c.text.splitlines()
                      if len(units.get(n, "")) >= 2 and any(_numbers(x).pop() == n and _fold(u or "") == units[n] for x, u in _UNIT_NUM.findall(ln))), None)
        if other:
            sources.append(_source(other[0], "Số liệu", _quote(other[1], words, {n})))
        else:
            missing.append(n)
    shown, right = _comparisons(text)
    calc = "; ".join(shown) or None
    if not right:
        return _row(text, "unsupported", score, sources=sources, missing=missing, calc=calc, note="Phép so sánh trong câu không đúng")
    if shown and not missing:
        score = min(1.0, score + .15)  # câu nêu phép so đã kiểm đúng, mọi số đều có nguồn
    note = None
    if missing:
        note = "Có số không thấy trong nguồn: " + ", ".join(_vnd(int(n)) if n.isdigit() else n for n in missing)
    elif _NEG.search(text) and not _NEG.search(sources[0]["quote"]):
        note = "Câu mang ý phủ định nhưng đoạn nguồn không nói vậy"
    elif (dept := next((d for d in _DEPT.findall(text.replace("*", "")) if _fold(d) not in _fold(" ".join(c.text for c in chunks if c.chunk_id == chunk.chunk_id))), None)):
        note = f"Đoạn nguồn không nhắc tới bộ phận {dept}"
    elif (arts := [a for a in _ARTICLE.findall(text) if not re.search(rf"(?i)\bđiều\s+{a}\b", chunk.text)
                   and int(a) not in {int(x) for x in (chunk.provenance or {}).get("articles_in_effect") or [] if str(x).isdigit()}]):
        note = f"Đoạn nguồn không ghi Điều {', '.join(arts)}"
    level = "supported" if score >= SUPPORTED and not note else "weak" if score >= WEAK else "unsupported"
    return _row(text, level, score, sources=sources, missing=missing, calc=calc, note=note)


def ground_answer(answer: str, chunks: list[SourceChunk]) -> dict:
    from app.core.answer_checks import _verified_arithmetic_results, numbers

    # "6 năm × 0,5 = 3": kết quả của phép tính nêu rõ, mọi toán hạng có trong tài liệu
    computed = set(_verified_arithmetic_results(answer or "", numbers("\n".join(c.text for c in chunks))))
    rows: list[dict] = []
    for kind, item in _units(answer):
        if kind == "table":
            rows += _table_rows(item, chunks, computed)
        elif _is_claim(item):
            rows.append(ground_sentence(item, chunks, computed))
    counts = {lv: sum(r["level"] == lv for r in rows) for lv in ("supported", "weak", "unsupported")}
    return {"sentences": rows, "counts": counts, "evidence_chunks": len(chunks)}


def run_evidence_ids(run: dict) -> list[str]:
    """Mã các đoạn lượt chạy đã đưa cho mô hình (retrieval của A, của từng nhiệm vụ B/C) cộng trích dẫn."""
    ids: list[str] = []
    for event in run.get("events") or []:
        if event.get("stage") in ("vanilla_retrieval", "task_retrieval"):
            ids += [str(x) for x in event.get("selected") or []]
    for result in run.get("task_results") or []:
        ids += [str(x) for x in result.get("citations") or []]
    return list(dict.fromkeys(i for i in ids if i))
