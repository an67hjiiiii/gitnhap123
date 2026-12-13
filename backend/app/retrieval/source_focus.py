"""Đợt 8 Văn phòng 3D (23/11): câu hỏi nêu tên tài liệu thì chỉ tìm trong tài liệu đó.

Vòng đo 1 (office-eval-v1): "theo nội quy…" lại lấy số của quy chế 2024 hoặc đặc tả PayNhanh vì cả kho được tìm chung.
So cụm hai từ của tiêu đề và tên tệp với câu hỏi (bỏ dấu); cụm có ở nhiều tài liệu được tính nhẹ hơn.
Câu có năm (2024, 2026) loại tài liệu mang năm khác. Không chắc thì trả None (tìm cả kho như cũ).
"""
from __future__ import annotations

import re
from collections import defaultdict

from app.analysis.skill_router import is_multi_part
from app.ingestion.doc_type import _fold

_DROP = {"tai", "lieu", "mau", "cong", "ty", "co", "phan", "cua", "va", "md", "docx", "pdf", "txt", "xlsx", "csv", "xls"}
# cụm thường gặp trong câu hỏi, không đủ để biết người hỏi nói tới tài liệu nào
_COMMON = {"thanh toan", "bao cao", "ke hoach", "du toan", "chi phi", "doanh thu", "hop dong", "co so", "quy dinh"}
_COMMON_UNI = frozenset({
    "context", "introduction", "drivers", "structures", "architecture", "architectures",
    "organizational", "modifiability", "availability", "performance", "fundamentals",
    "scalability", "security", "database", "databases", "software", "systems",
    "management", "document", "documents", "overview", "analysis", "planning",
    "process", "service", "services", "general", "summary", "project",
    "chapter", "section", "lecture", "lectures",
})
_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_LECTURE_NAME_NUM_RE = re.compile(r"\b(?:lecture|bai(?:\s+giang)?)\s*(\d{1,2})\b")
_LECTURE_QUERY_NUM_RE = re.compile(r"\b(?:lecture|bai(?:\s+giang)?|l)\s*(\d{1,2})\b")
_WHOLE_CORPUS_SLIDE_RE = re.compile(
    r"\b(?:toan bo|tat ca)\s+(?:\d+\s+)?(?:slide|bai giang)|9\s+slide\s+bai\s+giang|"
    r"lecture\s*1\s*(?:den|toi|-|to)\s*lecture\s*9"
)


def _lecture_focus(query: str, chunks, source_ids: list[str] | None) -> list[str] | None:
    """Khi kho có nhiều tệp 'Lecture N' và câu hỏi nêu tên cụ thể một hoặc nhiều Lecture (kể cả L3, L9),
    giữ đủ tất cả các Lecture được nêu tên thay vì bỏ sót do ngưỡng 0.6 * top."""
    folded_q = _fold(query or "")
    if _WHOLE_CORPUS_SLIDE_RE.search(folded_q):
        return None
    mentioned = {int(m.group(1)) for m in _LECTURE_QUERY_NUM_RE.finditer(folded_q)}
    if not mentioned:
        return None
    lec_map: dict[int, list[str]] = defaultdict(list)
    seen_sids: set[str] = set()
    for c in chunks:
        if source_ids is not None and c.source_id not in source_ids:
            continue
        if c.source_id in seen_sids:
            continue
        seen_sids.add(c.source_id)
        m = _LECTURE_NAME_NUM_RE.search(_fold(c.source_name or ""))
        if m:
            lec_map[int(m.group(1))].append(c.source_id)
    if len(lec_map) < 2:
        return None
    picked: list[str] = []
    for num in sorted(mentioned):
        picked.extend(lec_map.get(num, ()))
    if picked and len(picked) < len(seen_sids):
        return picked
    return None


_ACRONYM = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]{2,5}(?![A-Za-z0-9])")
# 12/12 (demo P01): vế mở đầu tự giới thiệu ("Em là sinh viên K29 ngành QTKD Marketing, …") tả người hỏi, không gọi tên
# tài liệu; trước đây "K29"/"ngành …" khớp tên tệp học phí và gợi ý đề tài nên câu hỏi lịch tốt nghiệp bị khóa nhầm nguồn
_SELF_INTRO = re.compile(r"^\s*(?:em|tôi|mình|con|cháu)\s+là\s+[^,.;:?!\n]*[,.;:]?", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", _fold(text)) if t not in _DROP]


def _bigrams(tokens: list[str]) -> set[str]:
    return {f"{a} {b}" for a, b in zip(tokens, tokens[1:])} - _COMMON


def _family_stem(title: str) -> set[str]:
    """Các từ đặc trưng nhận diện cùng họ tài liệu (bỏ năm và số phiên bản) để chỉ lọc chéo phiên bản cùng loại."""
    return {t for t in _tokens(title) if not _YEAR.fullmatch(t) and not t.isdigit() and len(t) >= 2}


def has_same_family_for_years(target_title: str, all_titles: dict[str, str], q_years: set[str], *, exclude_sid: str | None = None) -> bool:
    """True khi tồn tại tài liệu khác CÙNG HỌ (vd. Quy chế 2024 vs Quy chế 2026) mang đúng năm q_years."""
    target_stem = _family_stem(target_title)
    if not target_stem or not q_years:
        return False
    for sid, other_title in all_titles.items():
        if sid == exclude_sid:
            continue
        norm_other = re.sub(r"[_\-.]", " ", other_title)
        other_years = {m.group(0) for m in _YEAR.finditer(norm_other)}
        if not (other_years & q_years):
            continue
        other_stem = _family_stem(norm_other)
        overlap = target_stem & other_stem
        if len(overlap) >= 2 and (len(overlap) / max(1, min(len(target_stem), len(other_stem)))) >= 0.45:
            return True
    return False


# 12/12 (demo P04/P06): "đợt tháng 12/2026" — KH Khoa 6-2026 cũng mang năm 2026 nên lọc theo năm không loại được
_PERIOD = re.compile(r"thang\s*(\d{1,2})(?:\s*[-/]\s*|\s+nam\s+|\s+)((?:19|20)\d{2})\b")


def _periods(text: str) -> set[tuple[int, str]]:
    return {(int(m), y) for m, y in _PERIOD.findall(_fold(text or ""))}


def has_same_family_for_period(target_title: str, all_titles: dict[str, str], q_periods: set, *, exclude_sid: str | None = None) -> bool:
    """True khi có tài liệu khác CÙNG HỌ mang đúng tháng/năm được hỏi (như has_same_family_for_years, mức tháng)."""
    target_stem = _family_stem(target_title) - {"thang"}
    for sid, other in all_titles.items():
        if sid == exclude_sid or not (_periods(other) & q_periods):
            continue
        overlap = target_stem & (_family_stem(other) - {"thang"})
        if len(overlap) >= 2 and len(overlap) / max(1, min(len(target_stem), len(_family_stem(other)))) >= 0.45:
            return True
    return False


_DOC_KIND = re.compile(r"\b(hop dong|phu luc|chinh sach|noi quy|quy che|quy dinh|quy trinh|thong tu|nghi dinh|bao cao|ke hoach|bien ban|dac ta|huong dan|thong bao|quyet dinh)\b")


def asks_other_kind(query: str, chunks, focused: list[str]) -> bool:
    """Câu hỏi còn nêu loại văn bản khác nằm ở nguồn ngoài nhóm được ưu tiên (hợp đồng + "theo chính sách"):
    không được khóa vào một nguồn."""
    kinds: dict[str, set[str]] = {}
    for c in sorted(chunks, key=lambda c: c.index):
        if c.source_id not in kinds:
            first = next((ln for ln in c.text.splitlines() if ln.strip()), "")
            kinds[c.source_id] = set(_DOC_KIND.findall(_fold(first + " " + re.sub(r"[_\-.]", " ", c.source_name))))
    inside = set().union(*(kinds.get(s, set()) for s in focused)) if focused else set()
    wanted = set(_DOC_KIND.findall(_fold(query or ""))) - inside
    return any(wanted & k for s, k in kinds.items() if s not in focused)


def focus_sources(query: str, chunks, source_ids: list[str] | None, *, allow_multi_part: bool = False) -> list[str] | None:
    query = _SELF_INTRO.sub("", query or "", count=1)
    if (lec_hits := _lecture_focus(query, chunks, source_ids)) is not None:
        return lec_hits
    titles: dict[str, str] = {}
    for c in sorted(chunks, key=lambda c: c.index):
        if c.source_id not in titles and (source_ids is None or c.source_id in source_ids):
            first = next((ln for ln in c.text.splitlines() if ln.strip()), "")
            titles[c.source_id] = re.sub(r"\(.*?\)", " ", first.lstrip("# ")) + " " + re.sub(r"[_\-.]", " ", c.source_name)
    if len(titles) < 2:
        return None
    grams = {sid: _bigrams(_tokens(t)) for sid, t in titles.items()}
    uni = {
        sid: {w for w in _tokens(t) if len(w) >= 7 and w not in _COMMON_UNI}
        for sid, t in titles.items()
    }
    df: dict[str, int] = defaultdict(int)
    for g in list(grams.values()) + list(uni.values()):
        for x in g:
            df[x] += 1
    q_tokens = _tokens(query)
    q_grams, q_words = _bigrams(q_tokens), set(q_tokens)
    q_years = set(_YEAR.findall(query)) and {m.group(0) for m in _YEAR.finditer(query)}
    # 09/12: tên tác giả bài báo ("Lewis et al. (2020)") ngắn hơn 7 ký tự nên không được tính là tên riêng
    authors = {a.lower() for a in re.findall(r"\b([A-Z][A-Za-z-]{2,})\s+et\s+al\b", query or "")}
    # 10/12: viết tắt IN HOA 3–6 ký tự ("FPT", "ESG", "NIST") ngắn hơn 7 ký tự nên trước đây không được tính là tên riêng
    q_acr = set(_ACRONYM.findall(query or ""))
    acr = {sid: set(_ACRONYM.findall(t)) & q_acr for sid, t in titles.items()} if q_acr else {}
    acr_df: dict[str, int] = defaultdict(int)
    for found in acr.values():
        for a in found:
            acr_df[a] += 1
    q_kinds = set(_DOC_KIND.findall(_fold(query or "")))
    q_periods = _periods(query)
    scores: dict[str, float] = {}
    for sid in titles:
        words = sum(1 / df[g] for g in grams[sid] & q_grams) + sum(2.0 for w in uni[sid] & q_words if df[w] == 1)  # tên riêng (PayNhanh)
        words += sum(2.0 for a in authors if a in _tokens(titles[sid]))
        # có ở đúng một tài liệu: như tên riêng; ở vài tài liệu (cùng công ty): chỉ thu hẹp về nhóm đó
        words += sum(2.0 if acr_df[a] == 1 else 1.0 if acr_df[a] < len(titles) else 0.0 for a in acr.get(sid, ()))
        years = {m.group(0) for m in _YEAR.finditer(titles[sid])}
        # 10/12 (HV11): "theo quy định 2021" — loại văn bản + năm cùng có trong tên tài liệu là dấu hiệu nhận diện mạnh;
        # "quy định" thuộc _COMMON nên trước đây tài liệu này 0 điểm và câu bị lái sang kế hoạch tốt nghiệp
        if q_kinds and q_years and (years & q_years) and q_kinds & set(_DOC_KIND.findall(_fold(titles[sid]))):
            words += 2.0
        if words <= 0:
            continue
        if q_years and years:
            if not (years & q_years):
                if has_same_family_for_years(titles[sid], titles, q_years, exclude_sid=sid):
                    continue  # chỉ loại bản cũ cùng họ (vd. Quy chế 2024 khi đã có Quy chế 2026)
            else:
                words += 1.5
        if q_periods and (periods := _periods(titles[sid])):
            if periods & q_periods:
                words += 1.5
            elif has_same_family_for_period(titles[sid], titles, q_periods, exclude_sid=sid):
                continue  # bản của đợt khác cùng họ (KH Khoa 6-2026 khi hỏi đợt 12/2026 và kho có KH 12-2026)
        scores[sid] = words
    if not scores:
        return None
    top = max(scores.values())
    if top < 1.0:
        return None
    keep = [sid for sid, v in scores.items() if v >= 0.6 * top]
    if len(keep) == 1 and not allow_multi_part and is_multi_part(_fold(query)):
        return None  # câu nhiều vế chỉ nêu một tài liệu: vế kia có thể ở tài liệu khác
    return keep if len(keep) < len(titles) else None
