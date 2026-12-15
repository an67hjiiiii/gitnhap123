"""Đọc và trình bày tài liệu: sơ đồ tư duy, giải thích đoạn bôi đen, báo cáo từ câu trả lời, xuất Word,
kiểm tra cả kho tài liệu, chủ đề được hỏi nhiều.

Sơ đồ "theo cấu trúc", xuất Word, kiểm tra kho và chủ đề chạy tại máy. Sơ đồ "AI tóm lược", giải thích và báo cáo
gọi mô hình cục bộ; mọi nút sơ đồ trỏ về đoạn tài liệu sinh ra nó (mã đoạn ràng buộc enum).
"""

from __future__ import annotations

import io
import math
import re
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

from app.analysis.design import _call, _obj, _text
from app.analysis.evaluation import _content_tokens, _fold
from app.analysis.insights import _doc_text, quality_report

_STR = {"type": "string"}
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$")
MAX_NODES = 140


def _label(value: object, limit: int = 70) -> str:
    text = re.sub(r"[*`#>]+|(?<!\w)_|_(?!\w)", "", str(value or ""))  # giữ dấu _ trong tên cột như created_at
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = _text(text, 400).strip(" :;,.-")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ---------------- Sơ đồ tư duy theo cấu trúc (tại máy)
def mindmap_outline(source_name: str, chunks, items_per_node: int = 5) -> dict:
    """Cây đề mục của tài liệu (#, ##, ...), mỗi đề mục kèm tối đa vài gạch đầu dòng đầu tiên của nó."""
    ordered = sorted(chunks, key=lambda c: c.index)
    root = {"id": "n0", "label": _label(re.sub(r"\.[^.]+$", "", source_name).replace("_", " ")),
            "chunk_id": ordered[0].chunk_id if ordered else None, "children": []}
    stack: list[tuple[int, dict]] = [(0, root)]
    count, titled = 1, False

    def add(parent: dict, label: str, chunk_id: str, kind: str) -> dict | None:
        nonlocal count
        if count >= MAX_NODES or not label:
            return None
        node = {"id": f"n{count}", "label": label, "chunk_id": chunk_id, "kind": kind, "children": []}
        count += 1
        parent["children"].append(node)
        return node

    for chunk in ordered:
        for line in chunk.text.splitlines():
            line = line.strip()
            heading = _HEADING.match(line)
            if heading:
                level, label = len(heading.group(1)), _label(heading.group(2))
                if level == 1 and not titled and not root["children"]:
                    root.update(label=label, chunk_id=chunk.chunk_id)
                    titled = True
                    continue
                while len(stack) > 1 and stack[-1][0] >= level:
                    stack.pop()
                node = add(stack[-1][1], label, chunk.chunk_id, "heading")
                if node:
                    stack.append((level, node))
                continue
            bullet = _BULLET.match(line)
            parent = stack[-1][1]
            if bullet and parent is not root and sum(c["kind"] == "item" for c in parent["children"]) < items_per_node:
                add(parent, _label(bullet.group(1), 60), chunk.chunk_id, "item")

    if not root["children"]:  # tài liệu không có đề mục: mỗi đoạn một nhánh, nhãn là câu đầu
        for chunk in ordered[:12]:
            first = re.split(r"(?<=[.!?])\s|\n", chunk.text.strip(), maxsplit=1)[0]
            add(root, _label(first, 60), chunk.chunk_id, "heading")
    return {"mode": "outline", "root": root, "links": [], "nodes": count}


# ---------------- Sơ đồ tư duy do mô hình tóm lược
def _walk(node: dict):
    yield node
    for child in node.get("children", []):
        yield from _walk(child)


async def mindmap_ai(provider, source_name: str, chunks) -> dict:
    # B111-MINDMAP-01: giữ ngân sách 6000 ký tự ổn định cho qwen3:4b nhưng lấy mẫu phân tầng đều toàn văn bản
    # (luôn phủ từ đoạn đầu đến đoạn cuối thay vì chỉ đọc 23 đoạn đầu).
    ordered = sorted(chunks, key=lambda c: c.index)
    max_budget_chars = 6000
    min_per_chunk = 250
    max_samples = max(1, max_budget_chars // (min_per_chunk + 12))
    if len(ordered) <= max_samples:
        sampled = ordered
    else:
        step = (len(ordered) - 1) / (max_samples - 1)
        picked_idx = sorted({min(len(ordered) - 1, round(i * step)) for i in range(max_samples)})
        sampled = [ordered[idx] for idx in picked_idx]
    per = max(min_per_chunk, max_budget_chars // max(1, len(sampled)) - 12)
    alias, parts, size = {}, [], 0
    for i, c in enumerate(sampled, 1):
        part = f"[D{i}] {c.text[:per]}"
        if parts and size + len(part) > max_budget_chars + 300:
            break
        alias[f"D{i}"] = c.chunk_id
        parts.append(part)
        size += len(part)
    text, used, ids = "\n\n".join(parts), len(parts), [c.chunk_id for c in ordered]
    cid = {"type": "string", "enum": list(alias)}
    # Lá là chuỗi (details) thay vì đối tượng lồng cấp ba: qwen3:4b trả về {} với lược đồ lồng ba cấp đối tượng.
    mid = _obj({"label": _STR, "chunk_id": cid, "details": {"type": "array", "items": _STR}})
    top = _obj({"label": _STR, "chunk_id": cid, "children": {"type": "array", "items": mid}})
    schema = _obj({"central": _STR, "branches": {"type": "array", "items": top},
                   "links": {"type": "array", "items": _obj({"from": _STR, "to": _STR, "label": _STR})}})
    system = ("MIND_MAP_BUILDER. Organize the document into a mind map a reader can scan in 30 seconds. "
              "Use only the excerpts. Make 4-7 main branches that together cover the WHOLE document, not just its start. "
              "Each branch has 2-5 sub-topics; details are 1-3 concrete facts per sub-topic (limits, numbers, components, "
              "rules) copied exactly. Labels are short noun phrases of 2-7 words, never full sentences. chunk_id is the "
              "excerpt the node comes from. links connect two sub-topics in DIFFERENT branches that depend on each other "
              "(a flow step, a rule that protects a component), using their exact labels. Write every label in Vietnamese; "
              "keep names, codes, article numbers and technical terms as written. Return JSON only.")
    user = f"DOCUMENT: {source_name}\n\nEXCERPTS:\n{text}\n\nTối đa 7 nhánh, 6 liên kết. NGÔN NGỮ: mọi nhãn viết bằng tiếng Việt."
    obj, measured = await _call(provider, system, user, schema, 2000)

    count = 1
    root = {"id": "n0", "label": _label(obj.get("central")) or _label(source_name), "chunk_id": ids[0] if ids else None,
            "kind": "root", "children": []}

    def build(parent: dict, items, depth: int, limit: int) -> None:
        nonlocal count
        seen = set()
        for item in (items or [])[:limit]:
            if isinstance(item, str):
                item = {"label": item}
            if not isinstance(item, dict) or count >= MAX_NODES:
                continue
            label = _label(item.get("label"), 60)
            if not label or label.casefold() in seen:
                continue
            seen.add(label.casefold())
            chunk_id = alias.get(item.get("chunk_id")) or parent.get("chunk_id")
            node = {"id": f"n{count}", "label": label, "chunk_id": chunk_id, "kind": "item" if depth == 3 else "heading", "children": []}
            count += 1
            parent["children"].append(node)
            if depth < 3:
                build(node, item.get("children") if depth == 1 else item.get("details"), depth + 1, 5 if depth == 1 else 3)

    build(root, obj.get("branches"), 1, 7)
    by_label = {n["label"].casefold(): n for n in _walk(root)}
    parent_of = {c["id"]: n["id"] for n in _walk(root) for c in n["children"]}
    links, seen_links = [], set()
    for link in obj.get("links") or []:
        if not isinstance(link, dict):
            continue
        a, b = by_label.get(_label(link.get("from"), 60).casefold()), by_label.get(_label(link.get("to"), 60).casefold())
        if not a or not b or a is b or parent_of.get(a["id"]) == b["id"] or parent_of.get(b["id"]) == a["id"]:
            continue
        key = tuple(sorted((a["id"], b["id"])))
        if key in seen_links:
            continue
        seen_links.add(key)
        links.append({"from": a["id"], "to": b["id"], "label": _label(link.get("label"), 40)})
    if len(root["children"]) < 2:
        # Dự phòng an toàn khi mô hình nhỏ cắt JSON hoặc gom về 1 nhánh: dựng từ cấu trúc toàn văn bản thay vì lỗi 502
        outline = mindmap_outline(source_name, ordered)
        return {**outline, "mode": "ai", "fallback": "outline", "chunks_read": used, "chunks_total": len(chunks), **measured}
    return {"mode": "ai", "root": root, "links": links[:6], "nodes": count, "chunks_read": used, "chunks_total": len(chunks), **measured}


# ---------------- Bôi đen để hỏi
async def explain_selection(provider, source_name: str, selection: str, context: str) -> dict:
    schema = _obj({"explanation": _STR, "example": _STR})
    system = ("PLAIN_EXPLAINER. Explain the highlighted passage to a colleague who is not a specialist, in simple words. "
              "Use the surrounding document context to understand what it means in THIS document. If it is a technical "
              "term, say what it is and why it matters here. MANDATORY QUALIFIERS: Preserve every statutory/technical "
              "condition, qualifier, exception, deadline, and safety requirement verbatim (such as 'bảo đảm an toàn', "
              "'chậm nhất', 'tối thiểu', 'trừ trường hợp'); never omit a required legal qualifier when simplifying. "
              "Do not invent rules, numbers or facts that are not in the context; general well-known meaning of a term "
              "is allowed. Return JSON only.")
    user = (f"DOCUMENT: {source_name}\n\nCONTEXT:\n{context[:2400]}\n\nHIGHLIGHTED:\n{selection}\n\n"
            'Schema: {"explanation":"giải thích dễ hiểu, 2-4 câu","example":"một ví dụ đời thường ngắn, để trống nếu không cần"}\n'
            "NGÔN NGỮ: tiếng Việt.")
    obj, measured = await _call(provider, system, user, schema, 450)
    explanation = _text(obj.get("explanation"), 1200)
    if not explanation:
        raise ValueError("Mô hình không trả lời được phần giải thích.")
    return {"explanation": explanation, "example": _text(obj.get("example"), 400), **measured}


# ---------------- Báo cáo từ câu trả lời
async def answer_report(provider, question: str, answer: str, evidence) -> dict:
    excerpts = "\n\n".join(f"[{c.chunk_id}] ({c.source_name}) {c.text[:700]}" for c in evidence[:12])
    schema = _obj({"title": _STR, "summary": _STR,
                   "sections": {"type": "array", "items": _obj({"heading": _STR, "body": _STR})},
                   "recommendations": {"type": "array", "items": _STR}})
    system = ("REPORT_WRITER. Turn the answer and its source excerpts into a complete, well-structured report for a "
              "project stakeholder. Use only the answer and the excerpts; keep numbers, limits and identifiers exact; do "
              "not add facts. When the answer has a Markdown table, copy that table unchanged into the matching section. Write 3-5 sections (context, main content, risks or notes when the sources support them). "
              "Return JSON only.")
    user = (f"QUESTION:\n{question}\n\nANSWER:\n{answer[:4000]}\n\nSOURCE EXCERPTS:\n{excerpts or '(không có)'}\n\n"
            'Schema: {"title":"tiêu đề báo cáo","summary":"tóm tắt 2-4 câu","sections":[{"heading":"tên mục","body":'
            '"nội dung mục, có thể nhiều đoạn, gạch đầu dòng bắt đầu bằng - "}],"recommendations":["khuyến nghị cụ thể"]}\n'
            "NGÔN NGỮ: tiếng Việt.")
    obj, measured = await _call(provider, system, user, schema, 1600)
    title = _text(obj.get("title"), 160) or _text(question, 160)
    sections = [(_text(s.get("heading"), 120), str(s.get("body") or "").strip()[:4000])
                for s in (obj.get("sections") or []) if isinstance(s, dict)]
    sections = [(h, b) for h, b in sections if h and b]
    if not sections:
        raise ValueError("Mô hình không viết được nội dung báo cáo.")
    # mã đoạn nội bộ (src_…) đổi thành tên tài liệu để người đọc hiểu
    names = {c.chunk_id: f"({re.sub(r'[.][A-Za-z0-9]{2,5}$', '', c.source_name)} · đoạn {c.index + 1})" for c in evidence}
    readable = lambda t: re.sub(r"\[?(src_[0-9a-f]+_c\d+)\]?", lambda m: names.get(m.group(1), ""), t)
    sections = [(h, readable(b)) for h, b in sections]
    recs = [readable(_text(r, 400)) for r in (obj.get("recommendations") or [])[:8] if _text(r)]
    sources, seen = [], set()
    for c in evidence:
        key = (c.source_name, c.index)
        if key not in seen:
            seen.add(key)
            page = (c.provenance or {}).get("page_start") if (c.provenance or {}).get("page_count") else None
            sources.append(f"- {c.source_name} ({f'trang {page}' if page else f'đoạn {c.index + 1}'})")
    md = [f"# {title}", "", f"**Câu hỏi:** {question.strip()}", "", "## Tóm tắt", "", readable(_text(obj.get("summary"), 1500)), ""]
    for heading, body in sections:
        md += [f"## {heading}", "", body, ""]
    if recs:
        md += ["## Khuyến nghị", "", *[f"- {r}" for r in recs], ""]
    if sources:
        md += ["## Nguồn tham khảo", "", *sources, ""]
    md += ["---", "", "*Báo cáo do mô hình cục bộ biên soạn từ câu trả lời và tài liệu đã truy xuất; cần người kiểm tra trước khi dùng chính thức.*"]
    return {"title": title, "markdown": "\n".join(md), **measured}


# ---------------- Xuất Word (.docx) bằng thư viện chuẩn
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _runs(text: str, bold: bool = False) -> str:
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)", _CTRL.sub("", text)):
        if not part:
            continue
        props = "<w:b/>" if bold else ""
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            part, props = part[2:-2], "<w:b/>"
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            part, props = part[1:-1], '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:shd w:val="clear" w:color="auto" w:fill="F1F3F5"/>'
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            part, props = part[1:-1], props + "<w:i/>"
        rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def _para(text: str, style: str | None = None, indent: int = 0, justify: bool = False, first: int = 0) -> str:
    ppr = (
        (f'<w:pStyle w:val="{style}"/>' if style else "")
        + ('<w:jc w:val="both"/>' if justify and not style else "")
        + (f'<w:ind w:left="{indent}" w:hanging="260"/>' if indent else f'<w:ind w:firstLine="{first}"/>' if first else "")
    )
    return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{_runs(text)}</w:p>"


_SUMMARY_ROW_RE = re.compile(r"^\s*(?:tổng(?:\s+cộng)?|toàn\s+(?:trường|công\s+ty|hệ\s+thống)|tong\b|total\b|trung\s+bình\s+chung)", re.IGNORECASE)
_DATE_LIKE_RE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
_NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9/])([+-]?\d{1,3}(?:\.\d{3})+(?:,\d+)?|[+-]?\d+(?:[.,]\d+)?)")


def _parse_vn_number(raw: str) -> float | None:
    text = _CTRL.sub("", str(raw or "")).replace("**", "").replace("`", "").strip()
    if not text or _DATE_LIKE_RE.search(text):
        return None
    m = _NUM_TOKEN_RE.search(text)
    if not m:
        return None
    tok = m.group(1)
    if "." in tok and "," in tok:
        tok = tok.replace(".", "").replace(",", ".")
    elif "," in tok:
        tok = tok.replace(",", ".")
    elif tok.count(".") >= 2 or re.fullmatch(r"[+-]?\d{1,3}\.\d{3}", tok):
        tok = tok.replace(".", "")
    try:
        val = float(tok)
        return val if val == val and abs(val) < 1e15 else None
    except ValueError:
        return None


def _is_numeric_cell(raw: str) -> bool:
    clean = str(raw or "").replace("**", "").strip()
    if not clean or len(clean) > 28:
        return False
    return _parse_vn_number(clean) is not None and not re.search(r"[A-Za-zÀ-ỹ]{10,}", clean)


def _extract_table_chart(rows: list[list[str]]) -> dict | None:
    """Trích xuất dữ liệu biểu đồ xác định từ bảng Markdown (0% bịa số liệu)."""
    if len(rows) < 3:
        return None
    headers = rows[0]
    data_rows = [r for r in rows[1:] if r and r[0].strip() and not _SUMMARY_ROW_RE.match(r[0].replace("**", "").strip())]
    if len(data_rows) < 2:
        return None
    cols = max(len(r) for r in rows)
    # ưu tiên cột tiền: cột số lượng thường lẫn nhiều đơn vị (ram, hộp, tập), vẽ chung một trục là sai
    money = [i for i in range(1, cols) if i < len(headers) and re.search(r"thành tiền|doanh thu|giá trị|chi phí|kinh phí", headers[i], re.I)]
    for col_idx in [*money, *(i for i in range(1, cols) if i not in money)]:
        cats: list[str] = []
        vals: list[float] = []
        for r in data_rows[:12]:
            val = _parse_vn_number(r[col_idx]) if col_idx < len(r) else None
            if val is not None:
                label = re.sub(r"[*`]", "", r[0]).strip()[:36]
                cats.append(label)
                vals.append(val)
        if len(vals) >= 2 and any(v != 0 for v in vals):
            col_title = re.sub(r"[*`]", "", headers[col_idx] if col_idx < len(headers) else f"Chỉ số {col_idx}").strip()
            return {"title": col_title or "Biểu đồ số liệu", "categories": cats, "values": vals}
    return None


def _chart_xml(title: str, categories: list[str], values: list[float]) -> str:
    """Sinh tệp OOXML Chart gốc của Microsoft Word (word/charts/chartN.xml), tự chứa số liệu thật."""
    cat_pts = "".join(
        f'<c:pt idx="{i}"><c:v>{escape(_CTRL.sub("", c))}</c:v></c:pt>'
        for i, c in enumerate(categories)
    )
    val_pts = "".join(
        f'<c:pt idx="{i}"><c:v>{v:.15g}</c:v></c:pt>'
        for i, v in enumerate(values)
    )
    safe_title = escape(_CTRL.sub("", title))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<c:roundedCorners val="0"/>'
        '<c:chart>'
        f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="1100" b="1"><a:solidFill><a:srgbClr val="1B3B6F"/></a:solidFill></a:defRPr></a:pPr>'
        f'<a:r><a:rPr lang="vi-VN" sz="1100" b="1"/><a:t>{safe_title}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>'
        '<c:autoTitleDeleted val="0"/>'
        '<c:plotArea><c:layout/>'
        '<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>'
        '<c:ser><c:idx val="0"/><c:order val="0"/>'
        f'<c:tx><c:v>{safe_title}</c:v></c:tx>'
        '<c:spPr><a:solidFill><a:srgbClr val="1D66C9"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr>'
        '<c:dLbls><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>'
        f'<c:cat><c:strLit><c:ptCount val="{len(categories)}"/>{cat_pts}</c:strLit></c:cat>'
        f'<c:val><c:numLit><c:formatCode>#,##0.##</c:formatCode><c:ptCount val="{len(values)}"/>{val_pts}</c:numLit></c:val>'
        '</c:ser>'
        '<c:gapWidth val="90"/><c:axId val="1001"/><c:axId val="1002"/>'
        '</c:barChart>'
        '<c:catAx><c:axId val="1001"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/>'
        '<c:axPos val="b"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/>'
        '<c:spPr><a:ln w="9525"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:ln></c:spPr>'
        '<c:crossAx val="1002"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/></c:catAx>'
        '<c:valAx><c:axId val="1002"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/>'
        '<c:axPos val="l"/><c:majorGridlines><c:spPr><a:ln w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:ln></c:spPr></c:majorGridlines>'
        '<c:numFmt formatCode="#,##0" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/>'
        '<c:spPr><a:ln><a:noFill/></a:ln></c:spPr>'
        '<c:crossAx val="1001"/><c:crosses val="autoZero"/><c:crossBetween val="between"/></c:valAx>'
        '</c:plotArea>'
        '<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/>'
        '</c:chart></c:chartSpace>'
    )


def _chart_drawing(rel_id: str, chart_idx: int, caption: str) -> str:
    cx, cy = 5486400, 3017520  # ~15.2cm x 8.4cm vừa đẹp khổ A4
    drawing = (
        '<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:before="80" w:after="60"/></w:pPr><w:r><w:drawing>'
        '<wp:inline distT="0" distB="0" distL="0" distR="0" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:docPr id="{100 + chart_idx}" name="BieuDo{chart_idx}"/>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
        f'<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="{rel_id}"/>'
        '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
    )
    cap = _center(f"Biểu đồ {chart_idx}: {caption}", italic=True, size=22)
    return drawing + cap + "<w:p/>"


def _table(rows: list[list[str]], *, table_idx: int = 0, academic: bool = False) -> str:
    cols = max(len(r) for r in rows)
    total_w = 9000 if academic else 9600
    border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="BFC5CC"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    grid = "".join(f'<w:gridCol w:w="{total_w // cols}"/>' for _ in range(cols))
    cell_mar = '<w:tblCellMar><w:top w:w="75" w:type="dxa"/><w:left w:w="110" w:type="dxa"/><w:bottom w:w="75" w:type="dxa"/><w:right w:w="110" w:type="dxa"/></w:tblCellMar>'
    body = []
    for i, row in enumerate(rows):
        cells = []
        for j in range(cols):
            val = row[j] if j < len(row) else ""
            if i == 0:
                shade = '<w:shd w:val="clear" w:color="auto" w:fill="E8EFF8"/>'
                jc = '<w:jc w:val="center"/>'
            else:
                shade = '<w:shd w:val="clear" w:color="auto" w:fill="F8FAFC"/>' if i % 2 == 0 else ""
                jc = '<w:jc w:val="right"/>' if (j > 0 and _is_numeric_cell(val)) else ""
            cells.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{total_w // cols}" w:type="dxa"/>{shade}<w:vAlign w:val="center"/></w:tcPr>'
                f'<w:p><w:pPr>{jc}<w:spacing w:before="20" w:after="20"/></w:pPr>{_runs(val, bold=i == 0)}</w:p></w:tc>'
            )
        trpr = "<w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if i == 0 else "") + "</w:trPr>"
        body.append(f"<w:tr>{trpr}{''.join(cells)}</w:tr>")
    caption = (
        f'<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/><w:spacing w:before="140" w:after="60"/></w:pPr>'
        f'<w:r><w:rPr><w:b/><w:i/><w:sz w:val="24"/></w:rPr><w:t xml:space="preserve">Bảng {table_idx}: Số liệu tổng hợp đối chiếu</w:t></w:r></w:p>'
        if academic and table_idx > 0
        else ""
    )
    return (
        caption
        + f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{border}</w:tblBorders>{cell_mar}</w:tblPr>'
        f"<w:tblGrid>{grid}</w:tblGrid>{''.join(body)}</w:tbl><w:p/>"
    )


DOC_KINDS = {
    "to_trinh": "TỜ TRÌNH",
    "bien_ban": "BIÊN BẢN",
    "thong_bao": "THÔNG BÁO",
    "bao_cao": "BÁO CÁO",
    "quyet_dinh": "QUYẾT ĐỊNH",
    "cong_van": "",  # công văn không ghi tên loại (Nghị định 30/2020)
    "tieu_luan": "TIỂU LUẬN / BÁO CÁO NGHIÊN CỨU",
    "de_cuong": "ĐỀ CƯƠNG NGHIÊN CỨU",
}


def _academic_cover(tpl: dict, fallback_title: str, today: date) -> str:
    """Trang bìa tiểu luận / báo cáo học thuật đóng khung 2 nét chuẩn Việt Nam."""
    org = (tpl.get("org") or "TRƯỜNG ĐẠI HỌC").strip().upper()
    unit = (tpl.get("unit") or "KHOA / ĐƠN VỊ CHUYÊN MÔN").strip().upper()
    kind_label = DOC_KINDS.get(tpl.get("kind") or "tieu_luan", "TIỂU LUẬN / BÁO CÁO NGHIÊN CỨU")
    title = (tpl.get("title") or fallback_title or "BÁO CÁO TỔNG HỢP").strip().upper()
    advisor = (tpl.get("advisor") or "").strip()
    signer = (tpl.get("signer") or "").strip()
    place = (tpl.get("place") or "Đà Nẵng").strip()

    def c_line(text: str, *, bold: bool = False, italic: bool = False, size: int = 26, color: str = "111827", before: int = 0, after: int = 80) -> str:
        rpr = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + f'<w:color w:val="{color}"/><w:sz w:val="{size}"/>'
        return f'<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:before="{before}" w:after="{after}"/></w:pPr><w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(_CTRL.sub("", text))}</w:t></w:r></w:p>'

    def meta_line(label: str, value: str) -> str:
        return (
            '<w:p><w:pPr><w:ind w:left="1400"/><w:spacing w:before="60" w:after="60"/></w:pPr>'
            f'<w:r><w:rPr><w:b/><w:sz w:val="26"/></w:rPr><w:t xml:space="preserve">{escape(label)}: </w:t></w:r>'
            f'<w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:t xml:space="preserve">{escape(_CTRL.sub("", value))}</w:t></w:r></w:p>'
        )

    inner = (
        c_line(org, bold=True, size=28, before=240, after=60)
        + c_line(unit, bold=True, size=26, after=80)
        + c_line("───────────────", size=22, color="1B3B6F", after=900)
        + c_line(kind_label, bold=True, size=32, color="1B3B6F", after=260)
        + c_line(title, bold=True, size=36, color="0F294A", before=120, after=1100)
        + (meta_line("Giảng viên hướng dẫn", advisor) if advisor else "")
        + (meta_line("Sinh viên / Nhóm thực hiện", signer) if signer else "")
        + "<w:p/><w:p/><w:p/><w:p/><w:p/>"
        + c_line(f"{place}, tháng {today.month:02d} năm {today.year}", italic=True, size=26, before=1200, after=220)
    )
    frame_bdr = "".join(
        f'<w:{s} w:val="double" w:sz="12" w:space="0" w:color="1B3B6F"/>'
        for s in ("top", "left", "bottom", "right")
    )
    frame_mar = '<w:tblCellMar><w:top w:w="360" w:type="dxa"/><w:left w:w="420" w:type="dxa"/><w:bottom w:w="360" w:type="dxa"/><w:right w:w="420" w:type="dxa"/></w:tblCellMar>'
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{frame_bdr}</w:tblBorders>{frame_mar}</w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="9000"/></w:tblGrid>'
        f'<w:tr><w:trPr><w:trHeight w:val="13400" w:hRule="atLeast"/></w:trPr>'
        f'<w:tc><w:tcPr><w:tcW w:w="9000" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>{inner}</w:tc></w:tr></w:tbl>'
        '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
    )


def _academic_toc(headings: list[tuple[int, str]]) -> str:
    """Trang Mục lục tự động (Word TOC field + danh sách mục xem trước)."""
    head = (
        '<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:before="120" w:after="240"/></w:pPr>'
        '<w:r><w:rPr><w:b/><w:color w:val="1B3B6F"/><w:sz w:val="30"/></w:rPr>'
        '<w:t xml:space="preserve">MỤC LỤC</w:t></w:r></w:p>'
    )
    toc_field = (
        '<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        '<w:r><w:rPr><w:i/><w:color w:val="64748B"/><w:sz w:val="22"/></w:rPr>'
        '<w:t xml:space="preserve">(Trong Microsoft Word: nhấn chuột phải → Update Field để cập nhật số trang tự động)</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
    )
    preview = "".join(
        f'<w:p><w:pPr><w:ind w:left="{max(0, lvl - 2) * 360}"/><w:spacing w:before="40" w:after="40"/></w:pPr>'
        f'<w:r><w:rPr>{"<w:b/>" if lvl <= 2 else ""}<w:sz w:val="26"/></w:rPr>'
        f'<w:t xml:space="preserve">{escape(_CTRL.sub("", title))}</w:t></w:r></w:p>'
        for lvl, title in headings
    )
    return head + toc_field + preview + '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def _center(text: str, bold: bool = False, italic: bool = False, size: int | None = None) -> str:
    props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + (f'<w:sz w:val="{size}"/>' if size else "")
    return (f'<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:after="0"/></w:pPr>'
            f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{escape(_CTRL.sub("", text))}</w:t></w:r></w:p>')


def _admin_header(org: str, place: str, kind: str, title: str, today: date) -> str:
    """Thể thức văn bản hành chính (Nghị định 30/2020): cơ quan | quốc hiệu, tiêu ngữ; địa danh, ngày; tên loại và trích yếu."""
    cell = lambda inner, w: f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/></w:tcPr>{inner}</w:tc>'
    left = _center(org.upper(), bold=True, size=24) + _center("———", size=20)
    right = (_center("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", bold=True, size=24)
             + _center("Độc lập - Tự do - Hạnh phúc", bold=True, size=26) + _center("———", size=20))
    none = "".join(f'<w:{s} w:val="nil"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    table = (f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{none}</w:tblBorders></w:tblPr>'
             f'<w:tblGrid><w:gridCol w:w="3800"/><w:gridCol w:w="5800"/></w:tblGrid><w:tr>{cell(left, 3800)}{cell(right, 5800)}</w:tr></w:tbl>')
    dated = (f'<w:p><w:pPr><w:jc w:val="right"/><w:spacing w:before="120" w:after="240"/></w:pPr><w:r><w:rPr><w:i/></w:rPr>'
             f'<w:t xml:space="preserve">{escape(place or "……")}, ngày {today.day:02d} tháng {today.month:02d} năm {today.year}</w:t></w:r></w:p>')
    return table + dated + _center(DOC_KINDS.get(kind, kind.upper()), bold=True, size=28) + (_center(title, bold=True) if title else "") + "<w:p/>"


def _signature(signer: str) -> str:
    line = lambda t, b=False, i=False: (f'<w:p><w:pPr><w:ind w:left="5200"/><w:jc w:val="center"/><w:spacing w:after="0"/></w:pPr>'
                                        f'<w:r><w:rPr>{"<w:b/>" if b else ""}{"<w:i/>" if i else ""}</w:rPr><w:t xml:space="preserve">{escape(t)}</w:t></w:r></w:p>')
    return "<w:p/>" + line("NGƯỜI LẬP", b=True) + line("(Ký, ghi rõ họ tên)", i=True) + "<w:p/><w:p/><w:p/>" + line(signer or "", b=True)


def _line(text: str, *, align: str = "left", bold: bool = False, italic: bool = False, size: int | None = None, left: int = 0, before: int = 0, after: int = 60,
          keep: bool = False) -> str:
    """Một dòng của khung thư, đơn. keep: không tách khỏi dòng sau (khối chữ ký luôn nằm trọn một trang)."""
    props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + (f'<w:sz w:val="{size}"/>' if size else "")
    return (f'<w:p><w:pPr>{"<w:keepNext/><w:keepLines/>" if keep else ""}<w:spacing w:before="{before}" w:after="{after}"/>'
            f'{f"""<w:ind w:left="{left}"/>""" if left else ""}<w:jc w:val="{align}"/></w:pPr>'
            f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{escape(_CTRL.sub("", text))}</w:t></w:r></w:p>')


def letter_frame(template: dict, today: date) -> tuple[list[str], list[str]]:
    """15/12: phần đầu và phần ký của thư (mode "letter") và đơn (mode "petition"), để tệp xuất ra là nộp được ngay.
    Ô nào người dùng chưa điền thì bỏ dòng đó; riêng tên người làm đơn để dấu chấm cho điền tay."""
    d = {k: str(v).strip() for k, v in (template.get("details") or {}).items() if str(v or "").strip()}
    title, signer = str(template.get("title") or "").strip(), d.get("signer", "")
    when = d.get("date") or f"ngày {today.day:02d} tháng {today.month:02d} năm {today.year}"
    dated = f"{d['place']}, {when}" if d.get("place") else when[:1].upper() + when[1:]
    contact = lambda sep, tel, mail: sep.join(x for x in (f"{tel}: {d['phone']}" if d.get("phone") else "", f"{mail}: {d['email']}" if d.get("email") else "") if x)  # noqa: E731
    if template.get("mode") == "petition":
        me = "Em" if d.get("pronoun", "").casefold() == "em" else "Tôi"
        head = [_line("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", align="center", bold=True, size=26, after=0),
                _line("Độc lập - Tự do - Hạnh phúc", align="center", bold=True, size=28, after=0),
                _line("———————", align="center", size=20, after=240),
                _line(title.upper(), align="center", bold=True, size=32, after=200)]
        if d.get("recipient"):
            head.append(_line(f"Kính gửi: {d['recipient']}", align="center", bold=True, after=200))
        head.append(_line(f"{me} tên là: {signer or '…' * 14}"))
        head += [_line(f"{name}: {d[k]}") for k, name in (("birthday", "Ngày sinh"), ("study", "Hiện là")) if d.get(k)]
        if reach := contact("          ", "Điện thoại", "Email"):
            head.append(_line(reach, after=160))
        tail = [_line(dated, align="center", italic=True, left=4300, before=240, after=0, keep=True),
                _line("NGƯỜI LÀM ĐƠN", align="center", bold=True, left=4300, after=0, keep=True),
                _line("(Ký, ghi rõ họ tên)", align="center", italic=True, left=4300, after=1100, keep=True),
                _line(signer, align="center", bold=True, left=4300)]
        return head, tail
    english = template.get("lang") == "en"
    head = []
    if signer and (d.get("phone") or d.get("email")):
        head += [_line(signer, bold=True, size=30, after=20)]
        head += [_line(x, after=20) for x in (d.get("study", ""), contact("   |   ", "Phone" if english else "Điện thoại", "Email")) if x]
    if english:
        head.append(_line(d.get("date") or f"{today:%B} {today.day}, {today.year}", before=200, after=160))
        head += [_line(x.strip(), after=0) for x in d.get("recipient", "").split(", ", 1) if x.strip()]
        if title:
            head.append(_line(f"Re: {title}", bold=True, before=200, after=160))
        head.append(_line("Dear Hiring Manager," if d.get("position") else "Dear Sir or Madam,", after=140))
        return head, [_line("Yours sincerely,", before=200, after=700, keep=True), _line(signer, bold=True)]
    if not d.get("no_date"):  # email không ghi địa danh, ngày ở đầu thư
        head.append(_line(dated, align="right", italic=True, before=120 if head else 0, after=200))
    if title:
        head.append(_line(title, align="center", bold=True, size=30, after=200))
    if d.get("recipient"):
        head.append(_line(f"Kính gửi: {d['recipient']}", bold=True, after=140))
    return head, [_line("Trân trọng,", align="center", left=4800, before=200, after=800, keep=True), _line(signer, align="center", bold=True, left=4800)]


def markdown_to_docx(markdown: str, template: dict | None = None, *, include_charts: bool = True) -> bytes:
    """Markdown (đề mục, đoạn, danh sách, bảng kẻ chuẩn, biểu đồ OOXML thật) thành tệp .docx mở được bằng Word."""
    is_academic = bool(template and template.get("mode") == "academic")
    is_letter = bool(template and template.get("mode") in ("letter", "petition"))
    is_admin = bool(template and not is_academic and not is_letter)
    even = is_academic or is_letter  # canh đều hai bên
    blocks: list[str] = []
    para: list[str] = []
    table: list[list[str]] = []
    charts: list[tuple[str, str]] = []  # (rel_id, chart_xml)
    toc_headings: list[tuple[int, str]] = []
    doc_h1_title = ""
    first_heading = True
    table_count = 0

    def emit_table() -> None:
        nonlocal table_count
        if not table:
            return
        table_count += 1
        blocks.append(_table(table, table_idx=table_count, academic=is_academic))
        if include_charts:
            spec = _extract_table_chart(table)
            if spec is not None:
                c_idx = len(charts) + 1
                rel_id = f"rIdChart{c_idx}"
                charts.append((rel_id, _chart_xml(spec["title"], spec["categories"], spec["values"])))
                blocks.append(_chart_drawing(rel_id, c_idx, spec["title"]))
        table.clear()

    def flush() -> None:
        if para:
            blocks.append(_para(" ".join(para), justify=even, first=0 if not is_letter or template.get("lang") == "en" else 567))
            para.clear()
        emit_table()

    for raw in markdown.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("|") and line.endswith("|"):
            if para:
                blocks.append(_para(" ".join(para), justify=even)); para.clear()
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                table.append(cells)
            continue
        if table:
            emit_table()
        heading = _HEADING.match(line)
        quote = re.match(r"^>\s*(.*)$", line)
        if quote:
            flush()
            if quote.group(1):
                blocks.append(_para(quote.group(1), indent=260))
            continue
        bullet = re.match(r"^[-*+]\s+(.+)$", line)
        number = re.match(r"^(\d+[.)])\s+(.+)$", line)
        if not line or re.fullmatch(r"-{3,}|\*{3,}", line):
            flush()
        elif heading:
            flush()
            level = len(heading.group(1))
            h_text = heading.group(2).strip()
            if level == 1 and first_heading:
                doc_h1_title = h_text
                first_heading = False
                # tên văn bản đã in ở phần thể thức thì không lặp lại bên dưới
                if not is_academic and not ((is_admin or is_letter) and _fold(h_text) == _fold(template.get("title") or "")):
                    blocks.append(_para(h_text, "Title"))
            else:
                first_heading = False
                style = f"Heading{min(3, max(1, level - 1))}"
                toc_headings.append((level, h_text))
                blocks.append(_para(h_text, style))
        elif bullet:
            flush()
            blocks.append(_para("•\t" + bullet.group(1), indent=520, justify=even))
        elif number:
            flush()
            blocks.append(_para(f"{number.group(1)}\t{number.group(2)}", indent=520, justify=even))
        else:
            para.append(line)
    flush()

    if is_academic and template is not None:
        blocks = [_academic_cover(template, doc_h1_title, date.today()), _academic_toc(toc_headings), *blocks]
    elif is_letter and template is not None:
        head, tail = letter_frame(template, date.today())
        blocks = [*head, *blocks, *tail]
    elif is_admin and template is not None:
        blocks = [
            _admin_header(
                template.get("org") or "",
                template.get("place") or "",
                template.get("kind") or "bao_cao",
                template.get("title") or "",
                date.today(),
            ),
            *blocks,
            _signature(template.get("signer") or ""),
        ]

    ns = (
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    )
    if is_academic:
        # Khổ A4 · Lề trái 3.0cm (1701 dxa), Phải 2.0cm (1134), Trên/Dưới 2.5cm (1417), đánh số trang bỏ trang bìa
        sect_pr = (
            '<w:sectPr>'
            '<w:footerReference w:type="default" r:id="rIdFooter1"/>'
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1417" w:right="1134" w:bottom="1417" w:left="1701" w:header="708" w:footer="708" w:gutter="0"/>'
            '<w:titlePg/>'
            '</w:sectPr>'
        )
    else:
        sect_pr = (
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            f'<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="{1701 if is_letter or is_admin else 1134}" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
        )

    document = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}><w:body>{"".join(blocks)}{sect_pr}</w:body></w:document>'

    def style(sid: str, name: str, size: int, color: str = "1F2933", bold: bool = True, before: int = 240) -> str:
        return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
                f'<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="{before}" w:after="120"/></w:pPr>'
                f'<w:rPr>{"<w:b/>" if bold else ""}<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr></w:style>')

    font, size, line_sp = ("Times New Roman", 26, 312) if is_academic else (("Times New Roman", 26, 288) if is_admin or is_letter else ("Calibri", 22, 288))
    h1_color = "1B3B6F" if is_academic else "000000" if is_admin or is_letter else "0E5E6F"
    styles = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {ns}><w:docDefaults><w:rPrDefault><w:rPr>'
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{font}" w:cs="{font}"/><w:sz w:val="{size}"/><w:lang w:val="vi-VN"/>'
        f'</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="{line_sp}" w:lineRule="auto"/></w:pPr>'
        '</w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        '<w:qFormat/></w:style>' + style("Title", "Title", 36, h1_color, before=0) + style("Heading1", "heading 1", 28, h1_color)
        + style("Heading2", "heading 2", 26, "1F2933") + style("Heading3", "heading 3", 24, "334155") + "</w:styles>"
    )

    chart_overrides = "".join(
        f'<Override PartName="/word/charts/chart{idx + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
        for idx in range(len(charts))
    )
    academic_overrides = (
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
        if is_academic else ""
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        f'{academic_overrides}{chart_overrides}</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    )
    doc_rel_items = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    ]
    if is_academic:
        doc_rel_items.append('<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>')
        doc_rel_items.append('<Relationship Id="rIdSettings1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>')
    for idx, (rel_id, _) in enumerate(charts):
        doc_rel_items.append(
            f'<Relationship Id="{rel_id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="charts/chart{idx + 1}.xml"/>'
        )
    doc_rels = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(doc_rel_items)}</Relationships>'

    footer_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {ns}>'
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
        '<w:r><w:rPr><w:sz w:val="22"/><w:color w:val="64748B"/></w:rPr><w:t xml:space="preserve">Trang </w:t></w:r>'
        '<w:fldSimple w:instr="PAGE"><w:r><w:rPr><w:sz w:val="22"/><w:color w:val="64748B"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>'
        '</w:p></w:ftr>'
    )
    settings_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings {ns}>'
        '<w:updateFields w:val="true"/></w:settings>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
        z.writestr("word/_rels/document.xml.rels", doc_rels)
        z.writestr("word/styles.xml", styles)
        if is_academic:
            z.writestr("word/footer1.xml", footer_xml)
            z.writestr("word/settings.xml", settings_xml)
        for idx, (_, cxml) in enumerate(charts):
            z.writestr(f"word/charts/chart{idx + 1}.xml", cxml)
    return buf.getvalue()


# ---------------- Kiểm tra cả kho tài liệu
def _vector(chunks) -> Counter:
    return Counter(t for t in _content_tokens(_doc_text(chunks)) if len(t) > 2)


def library_quality(sources: list[dict], chunks_by_source: dict[str, list], duplicate_at: float = 0.9,
                    versions: set[frozenset[str]] | frozenset = frozenset()) -> dict:
    """Từng tài liệu: điểm chất lượng và vấn đề; cả kho: các cặp tài liệu gần như trùng nhau.
    versions: cặp bản cũ/bản mới đã xác nhận (bản mới nêu "thay thế <số hiệu>"): giống nhau là đúng, không báo trùng."""
    names = {s["source_id"]: s["source_name"] for s in sources}
    vectors = {sid: _vector(ch) for sid, ch in chunks_by_source.items() if ch}
    norms = {sid: (sum(v * v for v in vec.values()) ** 0.5) or 1.0 for sid, vec in vectors.items()}
    sids = sorted(vectors)
    pairs = []

    def numbers(sid: str) -> set[str]:
        return {n for c in chunks_by_source[sid] for n in re.findall(r"[0-9]+(?:[.,][0-9]+)*", c.text)}

    for i, a in enumerate(sids):
        for b in sids[i + 1:]:
            score = sum(vectors[a][t] * vectors[b][t] for t in set(vectors[a]) & set(vectors[b])) / (norms[a] * norms[b])
            if score >= duplicate_at and frozenset((a, b)) not in versions:
                pairs.append({"a": names.get(a, a), "b": names.get(b, b), "a_id": a, "b_id": b, "score": round(score, 3),
                              # vector bỏ qua con số: hai báo giá cùng mẫu khác giá không phải bản trùng
                              "numbers_differ": numbers(a) != numbers(b)})
    twin = {}
    for p in pairs:
        if p["numbers_differ"]:
            continue
        twin.setdefault(p["a_id"], []).append(p["b"]); twin.setdefault(p["b_id"], []).append(p["a"])
    docs = []
    for s in sources:
        sid, chunks = s["source_id"], chunks_by_source.get(s["source_id"]) or []
        if not chunks:
            docs.append({"source_id": sid, "source_name": s["source_name"], "score": 0, "words": 0, "chunks": 0,
                         "issues": [{"level": "high", "code": "no_text", "message": "Không trích được chữ nào; có thể là bản scan (ảnh) hoặc tệp hỏng. Hãy nạp bản có chữ chọn được."}]})
            continue
        # shortcut: so từng đoạn với mọi đoạn khác (bình phương số đoạn); kho vài nghìn đoạn thì cần chỉ mục MinHash
        others = [c for oid, och in chunks_by_source.items() if oid != sid and frozenset((sid, oid)) not in versions for c in och]
        q = quality_report(chunks, others)
        if sid in twin:
            q["issues"].insert(0, {"level": "high", "code": "duplicate_doc", "message": "Gần như trùng hoàn toàn với: " + ", ".join(sorted(twin[sid]))})
            q["score"] = max(0, q["score"] - 35)
        docs.append({"source_id": sid, "source_name": s["source_name"], "score": q["score"], "words": q["words"],
                     "chunks": q["chunks"], "issues": q["issues"]})
    docs.sort(key=lambda d: (d["score"], d["source_name"]))
    return {"documents": len(docs), "with_issues": sum(bool(d["issues"]) for d in docs), "duplicates": pairs, "docs": docs}


# ---------------- Chủ đề được hỏi nhiều
_ASK_STOP = {_fold(w) for w in """gì nào sao làm thế bao nhiêu ai đâu hãy giúp tôi bạn ở là những cách có được không hỏi nói biết
vậy thì khi như cái các và của cho với trong về từ theo nếu này đó kia một mình chúng ta em anh chị xin vui lòng ra sử dụng dùng
phải cần nên bị đã sẽ đang thể nhiều rất mỗi mọi nào cũng
the what how why when which who is are do does a an of to in for on and or""".split()}


def bigram_vocabulary(texts) -> Counter:
    """Tần suất cặp chữ liền nhau trong kho tài liệu; dùng để tách từ ghép tiếng Việt (thanh toán, hoàn tiền)."""
    vocab: Counter = Counter()
    for text in texts:
        folded = re.findall(r"\w+", _fold(text))
        vocab.update(f"{a} {b}" for a, b in zip(folded, folded[1:]))
    return vocab


def _query_terms(query: str, display: dict, vocabulary: Counter | None = None) -> set[str]:
    words = re.findall(r"\w+", query)
    keep = [(w, _fold(w)) for w in words]
    candidates = []
    for i in range(len(keep) - 1):
        (w1, f1), (w2, f2) = keep[i], keep[i + 1]
        if f1 in _ASK_STOP or f2 in _ASK_STOP or f1.isdigit() or f2.isdigit() or len(f1) < 2 or len(f2) < 2:
            continue
        candidates.append((i, f"{f1} {f2}", f"{w1.lower()} {w2.lower()}"))
    if vocabulary is not None:  # chọn cặp không chồng nhau, ưu tiên cặp gặp nhiều trong tài liệu ("trình thanh" bị loại)
        candidates.sort(key=lambda c: -vocabulary[c[1]])
    used, terms = set(), set()
    for i, key, shown in candidates:
        if vocabulary is not None and (vocabulary[key] < 2 or i in used or i + 1 in used):
            continue
        used.update((i, i + 1))
        terms.add(key)
        display.setdefault(key, shown)
    for w, f in keep:  # từ kỹ thuật một chữ: viết tắt (API, OTP) hoặc từ tiếng Anh dài
        if (w.isupper() and 2 < len(w) <= 8) or (w == f and len(w) >= 6 and not w.isdigit()):
            terms.add(f)
            display.setdefault(f, w if w.isupper() else w.lower())
    return terms


def _when(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def question_topics(runs: list[dict], vocabulary: Counter | None = None, now: datetime | None = None, days: int = 7, limit: int = 8) -> dict:
    """Cụm từ xuất hiện trong câu hỏi 7 ngày qua so với 7 ngày trước đó, và số lượt hỏi mỗi ngày trong 14 ngày."""
    now = now or datetime.now(timezone.utc)
    current, previous, daily, display = Counter(), Counter(), Counter(), {}
    for run in runs:
        when = _when(run.get("created_at"))
        if not when:
            continue
        age = (now - when).total_seconds() / 86400
        if age < 0 or age >= 2 * days:
            continue
        terms = _query_terms(run.get("query") or "", display, vocabulary)
        (current if age < days else previous).update(terms)
        daily[when.date().isoformat()] += 1
    # cụm hai chữ đã chứa từ đơn thì bỏ từ đơn trùng
    top = [k for k, _ in current.most_common(limit * 3)]
    top = [k for k in top if " " in k or not any(k in other.split() for other in top if " " in other)][:limit]
    start = (now - timedelta(days=2 * days - 1)).date()
    return {
        "topics": [{"term": display[k], "count": current[k], "previous": previous[k]} for k in top if current[k] > 0],
        "daily": [{"date": (start + timedelta(days=i)).isoformat(), "runs": daily[(start + timedelta(days=i)).isoformat()]} for i in range(2 * days)],
        "window_days": days,
    }


STATUSES = ("COMPLETE", "PARTIAL", "NO_EVIDENCE", "FAILED")


def _pct(sorted_values: list[int], q: float) -> int | None:
    if not sorted_values:
        return None
    # phân vị kiểu nearest-rank: phần tử thứ ceil(q*n), luôn là một giá trị đo thật
    return sorted_values[max(0, math.ceil(q * len(sorted_values)) - 1)]


def usage_patterns(runs: list[dict], now: datetime | None = None, days: int = 14) -> dict:
    """Số liệu cho các biểu đồ Tổng quan, tính từ lượt chạy đã lưu (không ước lượng):
    lượt mỗi ngày tách theo kết quả, giờ cao điểm (thứ x giờ, theo giờ máy chủ), và theo từng cách trả lời:
    số lượt, số lượt đủ bằng chứng, thời gian và token trung bình (chỉ tính lượt có số đo)."""
    now = now or datetime.now(timezone.utc)
    start = (now - timedelta(days=days - 1)).date()
    daily: dict[str, Counter] = {}
    heat = [[0] * 24 for _ in range(7)]
    cond: dict[str, dict] = {}
    modes: dict[str, dict] = {}  # hai chế độ của ô chat; lượt thực nghiệm không ghi mode_requested nên không vào đây
    latencies: list[int] = []
    for run in runs:
        status = str(run.get("status") or "?").upper()
        when = _when(run.get("created_at"))
        if when:
            local = when.astimezone()
            heat[local.weekday()][local.hour] += 1
            if when.date() >= start:
                daily.setdefault(when.date().isoformat(), Counter())[status if status in STATUSES else "OTHER"] += 1
        new = {"runs": 0, "complete": 0, "lat": [], "tok": []}
        groups = [cond.setdefault(str(run.get("condition") or "?"), new)]
        if run.get("mode_requested") in ("quick", "orchestrate"):
            groups.append(modes.setdefault(run["mode_requested"], {**new, "lat": [], "tok": []}))
        for g in groups:
            g["runs"] += 1
            g["complete"] += status == "COMPLETE"
        m = run.get("metrics") or {}
        if m.get("latency_ms"):
            for g in groups:
                g["lat"].append(int(m["latency_ms"]))
            latencies.append(int(m["latency_ms"]))
        if m.get("input_tokens") is not None:
            for g in groups:
                g["tok"].append(int(m.get("input_tokens") or 0) + int(m.get("output_tokens") or 0))
    latencies.sort()

    def rows(field: str, found: dict[str, dict]) -> list[dict]:
        return [{field: k, "runs": v["runs"], "complete": v["complete"],
                 "latency_avg_ms": round(sum(v["lat"]) / len(v["lat"])) if v["lat"] else None,
                 "tokens_avg": round(sum(v["tok"]) / len(v["tok"])) if v["tok"] else None}
                for k, v in sorted(found.items(), key=lambda kv: -kv[1]["runs"])]
    return {
        "daily_status": [{"date": d, **{s: daily.get(d, Counter())[s] for s in (*STATUSES, "OTHER")}}
                         for d in ((start + timedelta(days=i)).isoformat() for i in range(days))],
        "heatmap": heat,
        "by_condition": rows("condition", cond),
        "by_mode": rows("mode", modes),
        "latency_p50_ms": _pct(latencies, 0.5), "latency_p95_ms": _pct(latencies, 0.95),
    }
