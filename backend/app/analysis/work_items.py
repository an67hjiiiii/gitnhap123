"""Việc cần xem xét (Đợt 1, 30/11): tính từ TÌNH TRẠNG THẬT của kho ngay lúc mở trang, không theo thông báo đã đọc hay chưa.

Trước đây mục này lấy từ thông báo chưa đọc: mở trang Thông báo là việc biến mất dù chưa làm, xóa tài liệu thì việc vẫn còn.
Chỉ dùng luật cố định có sẵn, không gọi mô hình. Khóa việc gồm mã tài liệu: tài liệu đổi nội dung thì mã đổi, việc hiện lại.
"""
from __future__ import annotations

import hashlib
from dataclasses import replace

from app.analysis.consistency import candidate_pairs, extract_statements
from app.core.types import SourceChunk

MAX_STATEMENTS = 600  # so cặp là O(n²); chia đều cho các tài liệu
# source_id là mã băm của nội dung nên cùng bộ tài liệu thì kết quả không đổi: chỉ so cặp một lần
_cache: dict[tuple, dict[tuple[str, str], int]] = {}


def _key(kind: str, *parts: str) -> str:
    raw = ":".join(parts)
    return f"{kind}:{raw}" if len(raw) < 180 else f"{kind}:{hashlib.sha256(raw.encode()).hexdigest()[:40]}"


def conflict_groups(by_source: dict[str, list[SourceChunk]], replaced: set[frozenset[str]]) -> dict[tuple[str, str], int]:
    """Số cặp câu nghi mâu thuẫn giữa từng hai tài liệu; văn bản thay thế nhau thì khác số là hợp lệ, bỏ qua."""
    key = (frozenset(by_source), frozenset(replaced))
    if key in _cache:
        return _cache[key]
    statements = []
    share = max(6, MAX_STATEMENTS // max(1, len(by_source)))
    for sid in sorted(by_source):
        statements += extract_statements(sorted(by_source[sid], key=lambda c: c.index), share)
        if len(statements) >= MAX_STATEMENTS:  # shortcut: kho trên 100 tài liệu chỉ xét 100 tài liệu đầu, cần chỉ mục riêng nếu kho lớn hơn
            break
    if len({s.source_id for s in statements}) < 2:
        return {}
    statements = [replace(s, sid=f"S{i}") for i, s in enumerate(statements, 1)]  # extract_statements đánh số lại từ đầu cho mỗi tài liệu
    out: dict[tuple[str, str], int] = {}
    for p in candidate_pairs(statements, max_pairs=200):
        a, b = sorted((p["a"]["source_id"], p["b"]["source_id"]))
        if frozenset((a, b)) not in replaced:
            out[a, b] = out.get((a, b), 0) + 1
    if len(_cache) >= 64:
        _cache.pop(next(iter(_cache)))
    _cache[key] = out
    return out


def work_items(quality: dict, by_source: dict[str, list[SourceChunk]], names: dict[str, str], validity: list[dict]) -> list[dict]:
    items: list[dict] = []
    replaced: set[frozenset[str]] = set()
    for new in validity:
        for old in validity:
            if old is not new and old.get("number") and old["number"] in (new.get("replaces") or []):
                a, b = old["source_id"], new["source_id"]
                replaced.add(frozenset((a, b)))
                items.append({"key": _key("replace", a, b), "kind": "replace", "source_ids": [a, b],
                              "title": names.get(b, b), "detail": f"Thay thế {names.get(a, a)}"})
    for (a, b), n in sorted(conflict_groups(by_source, replaced).items(), key=lambda x: -x[1]):
        items.append({"key": _key("conflict", a, b), "kind": "conflict", "source_ids": [a, b],
                      "title": f"{names.get(a, a)} và {names.get(b, b)}", "detail": f"{n} cặp câu có thể mâu thuẫn", "count": n})
    dups = [d for d in quality.get("duplicates", []) if not d.get("numbers_differ")]
    paired = {x for d in quality.get("duplicates", []) for x in (d["a_id"], d["b_id"])}
    for d in dups:
        a, b = sorted((d["a_id"], d["b_id"]))
        items.append({"key": _key("duplicate", a, b), "kind": "duplicate", "source_ids": [a, b],
                      "title": f"{names.get(a, a)} và {names.get(b, b)}", "detail": f"Giống nhau {round(d['score'] * 100)}%"})
    in_replace = {x for pair in replaced for x in pair}
    for doc in quality.get("docs", []):
        sid = doc["source_id"]
        real = [i for i in doc["issues"] if i["level"] != "low"
                and not (sid in paired and i["code"].startswith(("duplicate_doc", "near_duplicate_doc")))
                and not (i["code"] == "replaced" and sid in in_replace)]  # đã có việc "thay thế" nêu đủ hai tệp
        if real:
            items.append({"key": _key("quality", sid, *sorted({i["code"] for i in real})), "kind": "quality", "source_ids": [sid],
                          "title": names.get(sid, sid), "detail": " ".join(i["message"] for i in real[:2])})
    return items


def split_handled(items: list[dict], states: dict[str, str]) -> dict:
    """Việc còn mở và việc đã xử lý/bỏ qua. Trạng thái của việc không còn tồn tại thì không hiện."""
    return {"open": [i for i in items if i["key"] not in states],
            "handled": [{**i, "state": states[i["key"]]} for i in items if i["key"] in states]}


__all__ = ["conflict_groups", "split_handled", "work_items"]
