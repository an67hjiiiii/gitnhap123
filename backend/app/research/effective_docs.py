"""Ưu tiên văn bản đang áp dụng (13/12).

Kho có hai bản của cùng một quy chế (chiết khấu tối đa 7% áp dụng từ 01/12, 8% áp dụng từ 12/12) thì mô hình lưỡng lự và lấy bản cũ.
Ở đây mã đọc kỳ áp dụng ghi trong văn bản, chỉ giữ bản đang áp dụng vào ngày được hỏi (không nêu ngày: hôm nay) và báo cho
người hỏi biết bản nào đã bị thay. Chỉ xét các tài liệu người hỏi được xem; không dùng mô hình."""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from app.analysis.domain_tools import _EFFECTIVE, _date, document_validity
from app.core.types import SourceChunk
from app.research.version_answer import _fold, is_version_compare_question

_D = r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})"
_CODE = re.compile(r"(?im)^\W*mã (?:văn bản|tài liệu|hiệu)[^|:\n]*[|:]\s*([A-ZĐ]{1,8}[ _-]?\d{1,4})\b")
_APPLY = re.compile(r"(?im)^.*\b(?:kỳ|thời gian|ngày|có hiệu lực|hiệu lực) áp dụng\b.*$|^.*\báp dụng (?:kể )?từ\b.*$")
_MADE = re.compile(r"(?i)ngày (?:lập|ban hành|ký)\D{0,40}" + _D)
# chỉ văn bản mang tính quy định; hai hợp đồng hay báo cáo cùng mẫu là hai việc khác nhau, không phải bản cũ và bản mới
_RULE = re.compile(r"^(quy che|quy dinh|quy trinh|quy tac|chinh sach|noi quy|dieu le|huong dan|bang gia|bieu phi|catalogue)\b")
# người hỏi muốn bản cũ hoặc muốn xem cả hai
_WANT_OLD = re.compile(r"\b(ban cu|ban truoc|phien ban|cu va moi|truoc day|truoc khi (?:sua|thay)|so sanh|doi chieu|khac nhau|thay doi|het hieu luc|lich su|mau thuan|xung dot)\b")


def _day(d: str, m: str, y: str) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def _vn(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _profile(sid: str, name: str, text: str) -> dict:
    head = text[:4000]
    code = _CODE.search(head)
    row = _APPLY.search(head)
    start = end = None
    if row:
        days = [x for x in (_day(*g) for g in re.findall(_D, row.group(0))) if x]
        if days:
            # "12/12/2026 | 12/12/2026–31/12/2026": ngày lập rồi tới kỳ áp dụng
            if len(days) >= 3 or (len(days) == 2 and not re.search(r"(?i)ngày lập|ban hành", row.group(0))):
                start, end = days[-2], days[-1]
            else:
                start = days[-1]
    start = start or _date(_EFFECTIVE.search(text))
    made = _MADE.search(head)
    title = next((t for ln in head.splitlines() if _RULE.match(t := _fold(ln.strip("# *|")))), "")
    return {"id": sid, "name": name, "code": re.sub(r"[ _-]", "", code.group(1)).upper() if code else "", "title": title, "start": start, "end": end,
            "made": _day(*made.groups()) if made else None, "dated_row": bool(row and start), "words": frozenset(_fold(head).split())}


@lru_cache(maxsize=16)
def _families(docs: tuple[tuple[str, str, str], ...]) -> tuple[list[dict], ...]:
    """Các nhóm văn bản là những bản khác nhau của cùng một quy định, mỗi bản có ngày bắt đầu áp dụng."""
    groups: list[list[dict]] = []
    for p in (_profile(*d) for d in docs):
        if not p["start"] or not p["dated_row"]:
            continue
        for g in groups:
            q = g[0]
            alike = len(p["words"] & q["words"]) / max(1, len(p["words"] | q["words"]))
            if (p["code"] and p["code"] == q["code"] and alike >= .5) or (p["title"] and p["title"] == q["title"] and p["code"] == q["code"] and alike >= .75):
                g.append(p)
                break
        else:
            groups.append([p])
    return tuple(g for g in groups if len(g) > 1)


def _asked_day(query: str, today: date) -> date:
    days = {x for x in (_day(*g) for g in re.findall(_D, query or "")) if x}
    if len(days) == 1:
        return days.pop()
    years = {int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", query or "")}
    return date(min(years), 12, 31) if len(years) == 1 and min(years) < today.year else today


def _docs_of(chunks: list[SourceChunk]) -> tuple[tuple[str, str, str], ...]:
    by: dict[str, list[SourceChunk]] = {}
    for c in chunks:
        by.setdefault(c.source_id, []).append(c)
    return tuple((sid, cs[0].source_name, "\n".join(c.text for c in sorted(cs, key=lambda c: c.index))) for sid, cs in sorted(by.items()))


def current_versions(query: str, chunks: list[SourceChunk], today: date | None = None) -> dict:
    """{"dropped": [mã tài liệu không dùng], "notes": [{"keep": …, "old": […], "pending": […]}]}; rỗng khi không có bản trùng
    hoặc người hỏi gọi đúng bản cũ / muốn so hai bản."""
    out: dict = {"dropped": [], "notes": []}
    folded, today = _fold(query), today or date.today()
    if is_version_compare_question(query, strict=False) or _WANT_OLD.search(folded):
        return out
    docs = _docs_of(chunks)
    if len(docs) < 2:
        return out
    asked = _asked_day(query, today)
    squash = lambda t: re.sub(r"[^a-z0-9]", "", _fold(re.sub(r"\.[A-Za-z0-9]{2,5}$", "", t)))  # noqa: E731
    named = {sid for sid, name, _t in docs if len(squash(name)) >= 12 and squash(name) in squash(query)}
    for group in _families(docs):
        live = lambda day: [p for p in group if p["start"] <= day and (not p["end"] or p["end"] >= day)]  # noqa: E731
        usable = live(asked) or live(today)
        if not usable:
            continue
        rank = lambda p: (p["start"], p["made"] or p["start"])  # noqa: E731
        keep = max(usable, key=rank)
        old = [p for p in group if p is not keep and rank(p) < rank(keep)]
        pending = [p for p in group if p["start"] > max(asked, keep["start"])]
        if sum(rank(p) == rank(keep) for p in usable) > 1 or {p["id"] for p in old} & named:
            continue  # cùng ngày áp dụng (không biết bản nào mới hơn) hoặc người hỏi gọi đúng tên bản cũ
        if old or pending:
            out["dropped"] += [p["id"] for p in (*old, *pending)]
            brief = lambda p: {"source_id": p["id"], "name": p["name"], "start": _vn(p["start"])}  # noqa: E731
            out["notes"].append({"keep": brief(keep), "old": [brief(p) for p in old], "pending": [brief(p) for p in pending]})
    # văn bản có số hiệu, bản sau ghi rõ "thay thế … số …" (Nghị định 293 thay Nghị định 74)
    info = _validity(docs, asked)
    for it in info:
        num = it["number"]
        if it["status"] != "REPLACED" or it["source_id"] in out["dropped"] or it["source_id"] in named or not num:
            continue
        new = next((n for n in info if n is not it and num in n["replaces"] and n["effective"] and date.fromisoformat(n["effective"]) <= asked), None)
        if new is None or re.sub(r"\D+", "/", num).strip("/") in re.sub(r"[-_/]", "/", query):
            continue
        out["dropped"].append(it["source_id"])
        out["notes"].append({"keep": {"source_id": new["source_id"], "name": new["source_name"], "start": _vn(date.fromisoformat(new["effective"]))},
                             "old": [{"source_id": it["source_id"], "name": it["source_name"], "start": _vn(date.fromisoformat(it["effective"])) if it["effective"] else ""}],
                             "pending": []})
    return out


@lru_cache(maxsize=16)
def _validity(docs: tuple[tuple[str, str, str], ...], asked: date) -> tuple[dict, ...]:
    return tuple(document_validity(list(docs), asked)["documents"])


def add_version_note(answer: str, versions: dict, used_sources: set[str]) -> str:
    """Ghi dưới câu trả lời: đã dùng bản nào, bỏ bản nào. Chỉ khi câu trả lời thật sự dựa vào văn bản đó."""
    lines = []
    stem = lambda n: re.sub(r"\.[A-Za-z0-9]{2,5}$", "", n)  # noqa: E731
    for n in versions.get("notes") or []:
        if n["keep"]["source_id"] not in used_sources:
            continue
        text = f"trả lời theo bản áp dụng từ {n['keep']['start']} ({stem(n['keep']['name'])})."
        if n["old"]:
            text += " Không dùng bản cũ: " + "; ".join(stem(o["name"]) + (f", áp dụng từ {o['start']}" if o["start"] else "") for o in n["old"]) + "."
        if n["pending"]:
            text += " Từ " + "; từ ".join(f"{o['start']} áp dụng bản {stem(o['name'])}" for o in n["pending"]) + "."
        lines.append(f"> **Lưu ý hiệu lực:** {text}")
    if not lines:
        return answer
    body, mark, tail = answer.rpartition("\n\nNguồn:")
    return "\n\n".join([(body if mark else answer).rstrip(), *lines]) + (mark + tail if mark else "")
