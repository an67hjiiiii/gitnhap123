"""Truy xuất lai cho chế độ sản phẩm (Đợt 3, 20/11): gộp vector với từ khóa BM25, cộng điểm cho tiêu đề mục khớp câu hỏi.

Chỉ dùng khi pipeline chạy với product_mode=True. Thực nghiệm A/B/C (product_mode=False) giữ truy xuất cũ để số liệu
nghiên cứu tái lập được (kiểm thử test_hybrid_retrieval.py chứng minh).

Lý do: câu hỏi liệt kê ("CSDL gồm những bảng nào?") khớp ý nghĩa với phần mở đầu của mọi tài liệu, nên vector đưa đoạn
đầu lên trước đoạn "Danh sách bảng chính". Từ khóa và tiêu đề mục kéo đúng đoạn lên. Không gọi mô hình sinh.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from app.core.types import SourceChunk

HYBRID_VERSION = "product-hybrid-bm25-rrf-v3"
RRF_K = 60           # hằng số chuẩn của Reciprocal Rank Fusion
HEADING_WEIGHT = 1.0  # điểm cộng tối đa cho tiêu đề mục, tính bằng đơn vị 1/RRF_K
BM25_STRENGTH_WEIGHT = 1.25  # giữ lợi thế cho đoạn khớp từ khóa hiếm (Uptime, P95, TLS) không bị tiêu đề chung đè
TITLE_WEIGHT = 0.5    # từ của câu hỏi có trong tên tài liệu ("CSDL" ↔ "02_Thiet_ke_CSDL...")
LIST_WEIGHT = 0.5     # câu hỏi liệt kê ("gồm những … nào") ưu tiên mục "Danh sách …", "Các …"
_LIST_Q = re.compile(r"\b(gom|bao gom|liet ke|danh sach|co nhung|nhung .* nao|cac .* nao)\b")
_LIST_H = re.compile(r"\b(danh sach|gom|bao gom)")
DEF_HEADING_WEIGHT = 2.0  # ưu tiên mục "Giải thích từ ngữ" / "Định nghĩa" khi hỏi định nghĩa
DEF_EXACT_WEIGHT = 4.5    # ưu tiên rất cao đoạn chứa đúng mẫu "<chủ thể> là / bao gồm / được hiểu..."
_DEF_Q = re.compile(
    r"\b(dinh nghia|la gi|khai niem|duoc hieu|hieu nhu the nao|the nao la|giai thich tu ngu|de cap(?:\s+den)?\s+.+\s+nhu the nao|xac dinh la|coi la)\b"
)
_DEF_H = re.compile(r"\b(giai thich tu ngu|dinh nghia|khai niem|duoc hieu nhu sau)\b")
_DEF_META_TOKENS = frozenset({"dinh", "nghia", "khai", "niem", "hieu", "de", "cap", "xac", "coi"})
_DEF_SUBJECT_PATS = (
    re.compile(r"(?:^|[,.?:;]\s*)(?:khai niem\s+|dinh nghia\s+)?(.+?)\s+(?:duoc dinh nghia|duoc hieu|la gi|la nhu the nao)\b"),
    re.compile(r"\b(?:the nao la|dinh nghia(?:\s+ve|\s+cua)?|khai niem(?:\s+ve|\s+cua)?|de cap(?:\s+den)?|xac dinh la|coi la)\s+(.+?)(?:\s+nhu the nao|\s+la gi|\s+khong\b|\s+trong\b|[?.!,;]|$)"),
)
# Mở rộng từ đồng nghĩa giữa cách hỏi đời thường và thuật ngữ văn bản (chỉ dùng trong product hybrid)
_PRODUCT_SYNONYM_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(scan|chup|so hoa)\b.{0,50}\b(giay|pdf)\b|\b(giay)\b.{0,30}\b(pdf|dien tu)\b"), "chuyen doi van ban giay thong diep du lieu"),
    (re.compile(r"\b(cong tac vien|ctv|freelancer|hop dong dich vu)\b"), "ten goi khac hop dong lao dong"),
    (re.compile(r"\b(xam nhap|bi lo|lo du lieu|ro ri|su co du lieu)\b"), "vi pham quy dinh bao ve du lieu ca nhan thong bao"),
    (re.compile(r"\b(may chu nuoc ngoai|luu tru o nuoc ngoai|cong ty nuoc ngoai)\b"), "chuyen du lieu ca nhan ra nuoc ngoai ho so danh gia tac dong"),
    (re.compile(r"\bgps\b"), "vi tri dich vu dinh vi"),
    # 09/12: bài báo gọi các "biến thể" là "models"/"approach" ("We propose two models … In one approach, RAG-Sequence …")
    (re.compile(r"\b(variants?|formulations?)\b"), "propose two models approach"),
    # 12/12 (demo A3/A4): khách "xin giảm 8%" trong khi quy trình viết "giá đặc biệt", "ưu đãi" → đoạn quy trình xếp hạng 15
    (re.compile(r"\b(giam gia|xin giam|giam \d+|bot gia|chiet khau|khuyen mai)\b"), "uu dai gia dac biet chiet khau"),
)
_DEF_SUBJ_PREFIX = re.compile(r"^(?:theo\s+[^,]+,\s*|trong\s+[^,]+,\s*|cho\s+biet\s+|hay\s+|vui\s+long\s+|ho\s+|van\s+ban\s+|luat\s+|bo\s+luat\s+)+")
_DEF_SUBJ_SUFFIX = re.compile(r"\s+(?:duoc|nhu|the|nao|la|gi|trong|theo|cua|tai|o)+$")
BM25_K1, BM25_B = 1.4, 0.75
STRONG_BM25 = 4       # số đoạn khớp từ khóa mạnh luôn được giữ (RET-01)
STRONG_RATIO = 0.6    # "mạnh" = điểm BM25 >= 60% điểm cao nhất
POOL = 3              # lấy vector và BM25 mỗi bên top_k * POOL ứng viên trước khi gộp

# từ chức năng tiếng Việt và tiếng Anh (đã bỏ dấu); không mang nội dung để so khớp
_STOP = {"la", "gi", "nao", "nhung", "cac", "co", "khong", "the", "cua", "cho", "trong", "ve", "va", "duoc", "nay", "mot",
         "bao", "nhieu", "hay", "voi", "khi", "thi", "de", "ai", "o", "dau", "ra", "sao", "nhu", "lam", "gom", "phai", "can",
         "theo", "tu", "den", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "what", "which", "how"}


_NON_LATIN_SEP = re.compile(r"[^\x00-\x7f\u00c0-\u024f\u1e00-\u1eff\u0300-\u036f]+")


def fold(text: str) -> str:
    text = (text or "").replace("đ", "d").replace("Đ", "D")
    # Chèn khoảng trắng thay ký tự CJK/dấu ngoặc toàn chiều rộng trước khi bỏ non-ASCII để tránh dính token (vd. '2026年のSLA（Uptime）' -> '2026 sla uptime')
    text = _NON_LATIN_SEP.sub(" ", text)
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().lower()


_CAMEL = re.compile(r"([a-z])([A-Z])")


def tokens(text: str) -> list[str]:
    """Âm tiết đã bỏ dấu (bỏ từ chức năng) cộng cặp âm tiết liền nhau; tách cả tên tệp/sheet snake_case và CamelCase (V9)."""
    raw_text = text or ""
    folded = fold(raw_text)
    camel_folded = fold(_CAMEL.sub(r"\1 \2", raw_text))
    raw = re.findall(r"[a-z0-9_]+", camel_folded)
    # Tách thêm các từ con trong định danh có '_' (vd. '02_Bao_Cao_Tai_Chinh_Q4_2025' -> 'bao', 'cao', 'tai', 'chinh'...)
    # đồng thời vẫn giữ nguyên định danh gốc (vd. 'user_id') cho đặc tả phần mềm/SQL.
    words: list[str] = []
    for tok in raw:
        if "_" in tok:
            parts = [p for p in tok.split("_") if p]
            words.extend(parts)
            if len(parts) <= 3:
                words.append(tok)
        else:
            words.append(tok)
    # Giữ thêm token liền gốc nếu CamelCase bị tách (vd. 'vietcore' vẫn còn bên cạnh 'viet', 'core')
    for tok in re.findall(r"[a-z0-9]+", folded):
        if tok not in words and len(tok) >= 4:
            words.append(tok)
    out = [w for w in words if len(w) >= 2 and w not in _STOP]
    plain = [w for w in words if "_" not in w]
    out += [f"{a}_{b}" for a, b in zip(plain, plain[1:]) if a not in _STOP or b not in _STOP]
    # Bảo toàn các locator số (kể cả 1 chữ số như Slide 6, Điều 3, Trang 5) cho BM25 chính xác
    for m in re.finditer(r"\b(?:slide|slides|trang|page)\s+(\d{1,3})\b", folded):
        out.append(f"page_{int(m.group(1))}")
    for m in re.finditer(r"\b(?:dieu|article)\s+(\d{1,3})\b", folded):
        out.append(f"article_{int(m.group(1))}")
    return out


def headings(text: str) -> str:
    """Dòng tiêu đề trong đoạn: dòng Markdown '#', marker [Slide N]/[Page N], hoặc dòng ngắn đánh số."""
    keep = []
    lines = (text or "").splitlines()
    for idx, line in enumerate(lines):
        s = line.strip()
        if re.match(r"^(?:\[(?:Slide|Page|Trang)\s+\d+\]|##\s*Trang\s+\d+)$", s, re.I):
            keep.append(s.strip("[]# "))
            if idx + 1 < len(lines):
                nxt = lines[idx + 1].strip()
                if nxt and len(nxt) <= 90 and "|" not in nxt:
                    keep.append(nxt.lstrip("# "))
        elif s.startswith("#") or (len(s) <= 90 and re.match(r"^((\d+(\.\d+)*)|(dieu|chuong|muc|khoan)\s+\d+)[.)\s]", fold(s))):
            keep.append(s.lstrip("# "))
    return "\n".join(keep)


_LOCATOR_PAGE_RE = re.compile(
    r"\b(?:slide|slides|trang|page|tr\.|p\.)\s*(\d{1,3}(?:\s*(?:[-–—,&]|và|to|and)\s*\d{1,3})*)",
    re.IGNORECASE,
)
_LOCATOR_STRUCT_PATS = (
    ("article", re.compile(r"\b(?:điều|article)\s+(\d{1,3})\b", re.IGNORECASE)),
    ("section", re.compile(r"\b(?:mục|section)\s+(\d+(?:\.\d+)*)\b", re.IGNORECASE)),
    ("chapter", re.compile(r"\b(?:chương|chapter)\s+([IVXLCDM]+|\d{1,3})\b", re.IGNORECASE)),
    ("appendix", re.compile(r"\b(?:phụ\s*lục|appendix)\s+([IVXLCDM]+|\d{1,3})\b", re.IGNORECASE)),
    ("table", re.compile(r"\b(?:bảng|table)\s+(\d+(?:\.\d+)*)\b", re.IGNORECASE)),
)


def extract_query_locators(query: str) -> list[tuple[str, str]]:
    """Trích các locator tường minh từ câu hỏi (Slide N, Trang N, Điều N, Mục X, Bảng N...) theo thứ tự xuất hiện."""
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(kind: str, val: str) -> None:
        item = (kind, val.lower())
        if item not in seen:
            seen.add(item)
            out.append(item)

    for m in _LOCATOR_PAGE_RE.finditer(query or ""):
        span_txt = m.group(1)
        # Khoảng liên tiếp nhỏ (vd. "4-8", "35-36", tối đa 6 trang/khoảng để tránh nổ pool)
        for rm in re.finditer(r"(\d{1,3})\s*(?:[-–—]|to)\s*(\d{1,3})", span_txt, re.I):
            a, b = int(rm.group(1)), int(rm.group(2))
            if 1 <= a <= b and (b - a) <= 6:
                for p in range(a, b + 1):
                    _add("page", str(p))
        # Các số liệt kê riêng lẻ
        for nm in re.finditer(r"\d{1,3}", span_txt):
            p = int(nm.group(0))
            if 1 <= p <= 999:
                _add("page", str(p))
        if len(out) >= 12:
            break

    for kind, pat in _LOCATOR_STRUCT_PATS:
        for m in pat.finditer(query or ""):
            _add(kind, m.group(1))
    return out[:12]


def match_chunk_locators(chunk: SourceChunk, locators: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Kiểm tra chunk có khớp các locator (qua provenance hoặc fallback trực tiếp trên text)."""
    if not locators:
        return []
    prov = chunk.provenance or {}
    prov_pages = {str(p) for p in (prov.get("page_numbers") or [])}
    prov_tags = {str(t).lower() for t in (prov.get("locator_tags") or [])}
    txt = chunk.text or ""
    matched: list[tuple[str, str]] = []
    for kind, val in locators:
        tag = f"{kind}:{val}"
        if tag in prov_tags or (kind == "page" and val in prov_pages):
            matched.append((kind, val))
            continue
        if kind == "page":
            if re.search(
                rf"(?im)(?:^\[(?:Slide|Page|Trang)\s+{re.escape(val)}\]|^##\s*Trang\s+{re.escape(val)}\b|^\s*{re.escape(val)}\s*(?:\||$))",
                txt,
            ):
                matched.append((kind, val))
        elif kind == "article":
            if re.search(rf"(?im)\b(?:điều|article)\s+{re.escape(val)}\b", txt):
                matched.append((kind, val))
        elif kind == "section":
            if re.search(rf"(?im)\b(?:mục|section)\s+{re.escape(val)}\b", txt):
                matched.append((kind, val))
        elif kind == "chapter":
            if re.search(rf"(?im)\b(?:chương|chapter)\s+{re.escape(val)}\b", txt):
                matched.append((kind, val))
        elif kind == "appendix":
            if re.search(rf"(?im)\b(?:phụ\s*lục|appendix)\s+{re.escape(val)}\b", txt):
                matched.append((kind, val))
        elif kind == "table":
            if re.search(rf"(?im)\b(?:bảng|table)\s+{re.escape(val)}\b", txt):
                matched.append((kind, val))
    return matched


def _extract_definition_subject(query: str) -> str:
    """Trích cụm chủ thể cần định nghĩa từ câu hỏi đã bỏ dấu (vd. 'nguoi lao dong', 'chu ky so')."""
    fq = fold(query)
    for pat in _DEF_SUBJECT_PATS:
        m = pat.search(fq)
        if not m:
            continue
        subj = re.sub(r"[^a-z0-9\s]", " ", m.group(1)).strip()
        subj = re.sub(r"\s+", " ", subj)
        subj = _DEF_SUBJ_PREFIX.sub("", subj).strip()
        subj = _DEF_SUBJ_SUFFIX.sub("", subj).strip()
        words = [w for w in subj.split() if len(w) >= 2]
        if 1 <= len(words) <= 8:
            return " ".join(words)
    return ""


def _matches_exact_definition(folded_text: str, subject: str) -> bool:
    """True nếu đoạn chứa mẫu câu định nghĩa trực tiếp '<subject> là / bao gồm / được hiểu...' ở đầu dòng/khoản."""
    if not subject or not folded_text:
        return False
    subj_re = r"\s+".join(re.escape(w) for w in subject.split())
    return bool(
        re.search(
            rf"(?m)(?:^|\n)\s*(?:\d+[.)]\s*|[a-z][.)]\s*)?{subj_re}\s+(?:la\b|bao\s+gom\b|duoc\s+hieu\b)",
            folded_text,
        )
    )


def bm25_scores(query: str, chunks: list[SourceChunk], *, drop_tokens: frozenset[str] | None = None) -> dict[str, float]:
    q = set(tokens(query))
    if drop_tokens:
        q = {t for t in q if t not in drop_tokens and not (set(t.split("_")) <= drop_tokens)}
    if not q or not chunks:
        return {}
    docs = {c.chunk_id: Counter(tokens(c.text)) for c in chunks}
    avg = sum(sum(d.values()) for d in docs.values()) / len(docs) or 1.0
    df = Counter(t for d in docs.values() for t in set(d) & q)
    n = len(docs)
    out: dict[str, float] = {}
    for cid, d in docs.items():
        length = sum(d.values()) or 1
        s = 0.0
        for t in q & set(d):
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            tf = d[t]
            w = 1.5 if ("_" in t and len(t) >= 5) else 1.0
            s += w * idf * tf * (BM25_K1 + 1) / (tf + BM25_K1 * (1 - BM25_B + BM25_B * length / avg))
        if s > 0:
            out[cid] = s
    return out


def heading_match(query: str, chunk: SourceChunk) -> float:
    """Tỷ lệ từ nội dung của câu hỏi xuất hiện trong tiêu đề mục của đoạn (0..1)."""
    q = {t for t in tokens(query) if "_" not in t}
    if not q:
        return 0.0
    h = set(tokens(headings(chunk.text)))
    return len(q & h) / len(q)


def fuse(query: str, chunks: list[SourceChunk], vector_ranked: list[str], top_k: int) -> tuple[list[SourceChunk], dict]:
    """Gộp thứ hạng vector (đã lọc quyền, ngưỡng) với BM25 trên cùng tập đoạn của chủ sở hữu bằng RRF + điểm tiêu đề."""
    by_id = {c.chunk_id: c for c in chunks}
    fq = fold(query)
    extra_syn = " ".join(exp for pat, exp in _PRODUCT_SYNONYM_RULES if pat.search(fq))
    bm_query = f"{query} {extra_syn}".strip() if extra_syn else query
    is_def = bool(_DEF_Q.search(fq))
    def_subject = _extract_definition_subject(query) if is_def else ""
    bm = bm25_scores(bm_query, chunks, drop_tokens=_DEF_META_TOKENS if is_def else None)
    bm_ranked = sorted(bm, key=lambda cid: (-bm[cid], cid))[: top_k * POOL]
    vec = [cid for cid in vector_ranked if cid in by_id][: top_k * POOL]
    score: dict[str, float] = {}
    for rank, cid in enumerate(vec):
        score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
    for rank, cid in enumerate(bm_ranked):
        score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
    q_words = {t for t in tokens(query) if "_" not in t}
    if is_def:
        q_words -= _DEF_META_TOKENS
    listing = bool(_LIST_Q.search(fq))
    bm_max = bm[bm_ranked[0]] if bm_ranked else 0.0
    locators = extract_query_locators(query)
    loc_hits: dict[str, list[tuple[str, str]]] = {}
    if locators:
        for cid, c in by_id.items():
            hits = match_chunk_locators(c, locators)
            if hits:
                loc_hits[cid] = hits
                if cid not in score:
                    score[cid] = 0.0
    # Khi câu hỏi hỏi định nghĩa/khái niệm, quét toàn bộ tập đoạn được phép để không bỏ sót Điều "Giải thích từ ngữ"
    def_exact_ids: list[str] = []
    def_heading_ids: set[str] = set()
    if is_def and def_subject:
        subj_re_plain = r"\s+".join(re.escape(w) for w in def_subject.split())
        for cid, c in by_id.items():
            ft = fold(c.text)
            has_subj = bool(re.search(rf"\b{subj_re_plain}\b", ft))
            if not has_subj:
                continue
            exact = _matches_exact_definition(ft, def_subject)
            has_def_hdr = bool(_DEF_H.search(fold(headings(c.text))) or _DEF_H.search(ft[:500]))
            if exact:
                def_exact_ids.append(cid)
                if cid not in score:
                    score[cid] = 0.0
            if has_def_hdr:
                def_heading_ids.add(cid)
                if cid not in score:
                    score[cid] = 0.0
    for cid in score:
        c = by_id[cid]
        bonus = HEADING_WEIGHT * heading_match(query, c)
        if bm_max > 0 and cid in bm:
            bonus += BM25_STRENGTH_WEIGHT * (bm[cid] / bm_max)
        if q_words:
            bonus += TITLE_WEIGHT * len(q_words & set(tokens(c.source_name))) / len(q_words)
        if listing and _LIST_H.search(fold(headings(c.text))):
            bonus += LIST_WEIGHT
        if cid in def_heading_ids:
            bonus += DEF_HEADING_WEIGHT
        if cid in def_exact_ids:
            bonus += DEF_EXACT_WEIGHT
        if cid in loc_hits:
            bonus += min(6.0, 3.0 * len(loc_hits[cid]))
        score[cid] += bonus / RRF_K
    ranked = sorted(score, key=lambda cid: (-score[cid], cid))[:top_k]
    # BUG-B104-01: cân bằng đa tài liệu khi truy vấn trên >= 2 nguồn (không để 1 nguồn chiếm trọn top_k)
    distinct_sources = {by_id[cid].source_id for cid in score}
    if len(distinct_sources) >= 2 and top_k >= 4:
        max_per_source = max(2, math.ceil(top_k * 0.65))
        all_sorted = sorted(score, key=lambda cid: (-score[cid], cid))
        balanced: list[str] = []
        per_src: Counter[str] = Counter()
        overflow: list[str] = []
        for cid in all_sorted:
            sid = by_id[cid].source_id
            if per_src[sid] < max_per_source:
                balanced.append(cid)
                per_src[sid] += 1
                if len(balanced) >= top_k:
                    break
            else:
                overflow.append(cid)
        if len(balanced) < top_k:
            balanced.extend(overflow[: top_k - len(balanced)])
        ranked = balanced
    # Ghim đại diện cho các locator tường minh (vd. Slide 6, Slide 36, Điều 14) và định nghĩa trực tiếp để không bị rơi ngoài top_k
    pinned_ids: list[str] = []
    if def_exact_ids:
        best_def = max(def_exact_ids, key=lambda cid: (score.get(cid, 0.0), -by_id[cid].index))
        pinned_ids.append(best_def)
    if loc_hits:
        pin_cap = max(2, top_k // 2)
        for loc in locators:
            if len(pinned_ids) >= pin_cap:
                break
            loc_cands = [cid for cid, hits in loc_hits.items() if loc in hits and cid not in pinned_ids]
            if loc_cands:
                best_cid = max(loc_cands, key=lambda cid: (score.get(cid, 0.0), -by_id[cid].index))
                pinned_ids.append(best_cid)
    if pinned_ids:
        pinned_set = set(pinned_ids)
        ranked_set = set(ranked)
        missing_pins = [cid for cid in pinned_ids if cid not in ranked_set]
        if missing_pins:
            kept = [cid for cid in ranked if cid in pinned_set]
            others = [cid for cid in ranked if cid not in pinned_set]
            keep_n = max(0, top_k - len(kept) - len(missing_pins))
            ranked = kept + missing_pins + others[:keep_n]
            ranked = sorted(ranked[:top_k], key=lambda cid: (-score[cid], cid))
    # Đoạn khớp từ khóa rất mạnh nhưng vector bỏ qua thì RRF xếp dưới đoạn "vừa vừa" ở cả hai danh sách (bỏ sót Nội quy
    # "gửi đơn trước 03 ngày", 21/11): giữ chắc tối đa STRONG_BM25 đoạn có điểm >= STRONG_RATIO * điểm BM25 cao nhất.
    if bm_ranked:
        pinned_set = set(pinned_ids)
        strong = [cid for cid in bm_ranked[:STRONG_BM25] if bm[cid] >= STRONG_RATIO * bm[bm_ranked[0]] and cid not in ranked]
        if strong:
            slots = min(len(strong), max(1, top_k // 2))
            chosen_strong = strong[:slots]
            if len(ranked) < top_k:
                need = min(len(chosen_strong), top_k - len(ranked))
                ranked.extend(chosen_strong[:need])
                chosen_strong = chosen_strong[need:]
            for cid in chosen_strong:
                replace_idx = next((idx for idx in range(len(ranked) - 1, -1, -1) if ranked[idx] not in pinned_set), None)
                if replace_idx is not None:
                    ranked[replace_idx] = cid
                    pinned_set.add(cid)
            ranked = sorted(ranked, key=lambda cid: (-score[cid], cid))
    trace = {"version": HYBRID_VERSION, "vector_candidates": len(vec), "bm25_candidates": len(bm_ranked),
             "bm25_max": round(bm_max, 4),
             "locator_pinned": pinned_ids,
             "from_bm25_only": [cid for cid in ranked if cid not in vec]}
    return [SourceChunk(**{**by_id[cid].__dict__, "score": round(score[cid], 6)}) for cid in ranked], trace


_ARTICLE = re.compile(
    r"(?m)^\s*(?:(?:#{1,4}\s+\S+)|(?:(?:#{1,4}\s*)?(?:(?:Điều|ĐIỀU|Article|Mục|MỤC)\s+\d+|(?:Chương|CHƯƠNG)\s+(?:[IVXLCDM]+|\d+))\s*[.:–-]?))"
)
ARTICLE_TAIL = 400  # Điều hoặc tiêu đề Markdown bắt đầu trong 400 ký tự cuối đoạn thì phần thân/bảng nằm ở đoạn sau


def continue_articles(found: list[SourceChunk], chunks: list[SourceChunk]) -> list[SourceChunk]:
    """Đoạn được chọn kết thúc ngay sau tiêu đề "Điều N." (thân Điều bị cắt sang đoạn sau) thì lấy kèm đoạn liền sau,
    đặt ngay sau đoạn đó. 21/11: "Điều 14. Công nhận tốt nghiệp" nằm cuối đoạn 24, các điều kiện a) b) c) ở đoạn 25,
    mô hình chỉ thấy tiêu đề nên đoán bừa. Chỉ chế độ sản phẩm (gọi trong nhánh hybrid)."""
    by_pos = {(c.source_id, c.index): c for c in chunks}
    have = {c.chunk_id for c in found}
    out: list[SourceChunk] = []
    for c in found:
        out.append(c)
        heads = list(_ARTICLE.finditer(c.text))
        nxt = by_pos.get((c.source_id, c.index + 1))
        tail_stripped = (c.text or "").rstrip()
        mid_sentence_cut = bool(
            len(tail_stripped) >= 500
            and tail_stripped[-1].isalnum()
            and "|" not in tail_stripped.splitlines()[-1]
        )
        cur_pages = set((c.provenance or {}).get("page_numbers") or ())
        nxt_pages = set((nxt.provenance or {}).get("page_numbers") or ()) if nxt else set()
        same_page_cont = bool(cur_pages and nxt_pages and (cur_pages & nxt_pages))
        nxt_first = next((ln.strip() for ln in (nxt.text or "").splitlines() if ln.strip() and not re.match(r"^\[(?:Page|Slide|Trang)\s+\d+\]$", ln.strip(), re.I)), "") if nxt else ""
        clause_cont = bool(
            nxt_first
            and not _ARTICLE.match(nxt_first)
            and re.match(r"^(?:[a-zđ]\)|\d+\.\s+\S)", nxt_first, re.I)
            and not re.match(r"^1\.\s+", nxt_first)
        )
        if nxt and nxt.chunk_id not in have and (
            (heads and len(c.text) - heads[-1].start() <= ARTICLE_TAIL)
            or mid_sentence_cut
            or same_page_cont
            or clause_cont
            or (len(tail_stripped) >= 500 and len(nxt.text) <= 300)
        ):
            out.append(SourceChunk(**{**nxt.__dict__, "score": c.score}))
            have.add(nxt.chunk_id)
    return out
