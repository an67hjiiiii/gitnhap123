"""Ô chat: câu hỏi "bản mới thay đổi gì so với bản cũ" trả lời bằng công cụ So sánh phiên bản (mã tính, 28/11).

Mô hình nhỏ hay viết sai danh sách thay đổi (ví dụ nói "nghỉ phép không đổi" khi 12 → 14 ngày). Công cụ
versions.compare_versions đã đúng nên ô chat gọi thẳng công cụ khi nhận ra cặp bản cũ/bản mới trong phạm vi hỏi.
"""
from __future__ import annotations

import re
import unicodedata

from app.analysis import versions
from app.analysis.domain_tools import document_validity
from app.core.types import SourceChunk

_COMPARE = re.compile(
    r"\b(thay doi|khac (?:gi|nhau|biet|nhu the nao|o dau|cho nao)|diem moi|so voi|so sanh|sua doi gi|bo sung gi|cap nhat gi)\b"
)
# câu giao việc khác ("rà soát hợp đồng, đối chiếu với quy chế 2026") không phải câu hỏi so hai bản: để pipeline làm
_OTHER_TASK = re.compile(r"\b(ra soat|de xuat|soan|viet|lap|phan tich|danh gia|tinh|hop dong|kiem tra)\b")
_VERSION_HINT = re.compile(r"\b(phien ban|ban cu|ban moi|so voi|truoc day|thay the|(?:19|20)\d{2})\b")
_YEAR = re.compile(r"\b((?:19|20)\d{2})\b")


def _fold(s: str) -> str:
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()).strip()


def is_version_compare_question(query: str, *, strict: bool = True) -> bool:
    """strict (ô chat): chỉ câu hỏi thuần về khác biệt. Soạn thảo dùng strict=False vì yêu cầu luôn là "soạn …"."""
    q = _fold(query)
    return bool(_COMPARE.search(q) and _VERSION_HINT.search(q) and not (strict and _OTHER_TASK.search(q)))


def pick_pair(docs: list[tuple[str, str, str]], query: str) -> tuple[tuple[str, str, str], tuple[str, str, str]] | None:
    """docs: (source_id, tên, nội dung). Trả (bản cũ, bản mới) hoặc None khi không chắc chắn."""
    if len(docs) < 2:
        return None
    by_id = {d[0]: d for d in docs}
    years = _YEAR.findall(query)
    pairs = []
    validity = document_validity(docs)["documents"]
    for new in validity:
        for old in validity:
            if old is not new and old["number"] and old["number"] in new["replaces"]:
                pairs.append((by_id[old["source_id"]], by_id[new["source_id"]]))
    if years:
        pairs = [p for p in pairs if all(any(y in (d[1] + " " + d[2][:400]) for d in p) for y in set(years))]
    if len(pairs) == 1:
        return pairs[0]
    if not pairs and len(set(years)) == 2:
        # không có câu "thay thế": ghép theo năm trong tên tệp (năm nhỏ là bản cũ), chỉ khi mỗi năm khớp đúng một tệp
        a, b = sorted(set(years))
        da = [d for d in docs if a in d[1]]
        db = [d for d in docs if b in d[1]]
        if len(da) == 1 and len(db) == 1 and da[0][0] != db[0][0]:
            return da[0], db[0]
    return None


_IMPACT = re.compile(r"\b(anh huong|tac dong|lien quan (?:den|toi) ai|ai (?:bi|phai|chiu))")
_WHO = re.compile(r"(?i)\b(sinh viên|học sinh|giáo viên|giảng viên|người lao động|nhân viên|nhà thầu|khách hàng|thủ kho|bảo vệ|kế toán|trưởng phòng|"
                  r"phó giám đốc|giám đốc(?: tài chính)?|hiệu trưởng|phòng [A-ZĐ][\wÀ-ỹ]+(?: [a-zà-ỹ]+)?|bộ phận [\wÀ-ỹ]+)\b")
_WHAT = (("Mức tiền", re.compile(r"\d[\d.,]*\s*(?:đồng|triệu|nghìn|vnđ)", re.I)), ("Thời hạn, thời gian", re.compile(r"\d+\s*(?:ngày|giờ|tháng|tuần|năm|phút)", re.I)),
         ("Tỷ lệ", re.compile(r"\d[\d.,]*\s*%")), ("Hồ sơ, giấy tờ", re.compile(r"\b(?:hồ sơ|đơn|giấy|chứng chỉ|biên bản)\b", re.I)),
         ("Cấp duyệt", re.compile(r"\b(?:duyệt|phê duyệt|ký)\b", re.I)))


def _impact(items: list[dict]) -> str:
    """Đối tượng và loại việc có mặt ở chỗ thay đổi. Không dùng mô hình; chỉ nêu điều có chữ trong văn bản."""
    lines, unclear = [], []
    for it in items:
        if it["change"] in ("UNCHANGED", "MOVED"):
            continue
        u = it["new"] or it["old"]
        texts = [t for c in it.get("clauses", []) if c["change"] != "UNCHANGED" for t in (c.get("old"), c.get("new")) if t] or [
            x["body"] for x in (it["old"], it["new"]) if x]
        blob = "\n".join(texts)
        who = list(dict.fromkeys(m.group(1).lower() for m in _WHO.finditer(blob)))
        what = [label for label, rx in _WHAT if rx.search(blob)]
        (lines if who or what else unclear).append(
            f"- {u['key']}: đối tượng {', '.join(who) if who else 'văn bản không nêu tại chỗ thay đổi'}" + (f"; liên quan {', '.join(what).lower()}" if what else "")
            if who or what else u["key"])
    out = "\n\n**Có thể ảnh hưởng** (suy ra từ chữ ở chỗ thay đổi, không phải quy định; cần người phụ trách xác nhận):\n" + ("\n".join(lines) or "- Không xác định được đối tượng từ chữ ở chỗ thay đổi.")
    return out + (f"\n- Chưa xác định: {', '.join(unclear)}." if unclear else "")


def _cite(chunks: list[SourceChunk], key: str) -> str:
    c = next((c for c in chunks if key and re.search(rf"(?m)^\s*(?:#+\s*)?{re.escape(key)}\b", c.text)), None)
    return f" [{c.chunk_id}]" if c else ""


def _short(s: str, n: int = 160) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def answer(old: tuple[str, str, str], new: tuple[str, str, str], chunks: dict[str, list[SourceChunk]], query: str = "") -> tuple[str, list[str]] | None:
    """Câu trả lời Markdown và danh sách mã đoạn đã trích; None khi không tách được Điều/mục."""
    res = versions.compare_versions(old[2], new[2])
    if not res["old_units"] or not res["new_units"]:
        return None
    oc, nc = chunks.get(old[0], []), chunks.get(new[0], [])
    lines: list[str] = []
    kept: list[str] = []
    for it in res["items"]:
        o, n = it["old"], it["new"]
        ch = it["change"]
        if ch == "UNCHANGED":
            kept.append(n["key"])
            continue
        if ch == "ADDED":
            lines.append(f"- **Thêm {n['key']}. {n['title']}**: {_short(n['body'])}{_cite(nc, n['key'])}")
        elif ch == "REMOVED":
            lines.append(f"- **Bỏ {o['key']}. {o['title']}** (bản cũ: {_short(o['body'])}){_cite(oc, o['key'])}")
        else:
            head = f"{o['key']} → {n['key']}. {n['title']}" if o["key"] != n["key"] else f"{n['key']}. {n['title']}"
            parts = []
            for cl in it.get("clauses", []):
                if cl["change"] == "MODIFIED":
                    parts.append(f"khoản {cl['clause']}: “{_short(cl['old'], 110)}” → “{_short(cl['new'], 110)}”")
                elif cl["change"] == "ADDED":
                    parts.append(f"thêm khoản {cl['clause']}: “{_short(cl['new'], 110)}”")
                elif cl["change"] == "REMOVED":
                    parts.append(f"bỏ khoản {cl['clause']}: “{_short(cl['old'], 110)}”")
            if not parts:
                parts.append(f"“{_short(o['body'], 120)}” → “{_short(n['body'], 120)}”")
            verb = "Chuyển và sửa" if ch == "MOVED_MODIFIED" else ("Chuyển" if ch == "MOVED" else "Sửa")
            lines.append(f"- **{verb} {head}**: " + "; ".join(parts) + _cite(nc, n["key"]))
    if not lines:
        body = "Hai bản không khác nhau về nội dung các Điều/mục."
    else:
        body = "\n".join(lines)
    out = (f"**{new[1]}** so với **{old[1]}** có {len(lines)} thay đổi:\n\n{body}")
    if kept:
        out += f"\n\nGiữ nguyên: {', '.join(kept)}."
    if _IMPACT.search(_fold(query)):
        out += _impact(res["items"])
    out += "\n\n_Danh sách do công cụ So sánh phiên bản tính bằng mã (không do mô hình viết); phần đầu văn bản (số hiệu, ngày ký) không được so._"
    cited = re.findall(r"src_[0-9a-f]+_c\d+", out)
    return out, list(dict.fromkeys(cited))
