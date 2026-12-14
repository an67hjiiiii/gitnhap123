"""Kiểm tra mâu thuẫn giữa các tài liệu của cùng một dự án.

Bước 1 (không dùng mô hình): tách câu có tính quy định (có con số hoặc từ như "phải", "tối đa") ở mỗi tài liệu,
ghép cặp câu ở hai tài liệu khác nhau cùng nói về một chủ đề nhưng khác con số hoặc khác phủ định.
Bước 2: tác tử xét từng cặp nghi vấn: mâu thuẫn, nhất quán hay không liên quan. Nhờ bước 1, số lần gọi mô hình
tỷ lệ với số cặp nghi vấn chứ không với bình phương số câu.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from app.analysis.design import _call, _obj, _text
from app.analysis.evaluation import _content_tokens
from app.analysis.traceability import _numbers
from app.core.types import SourceChunk
from app.research.registry import active_pack, profile

_NORMATIVE = re.compile(r"\b(phải|được|bắt buộc|tối đa|tối thiểu|chỉ|cấm|luôn|must|shall|never|only|at least|at most)\b", re.I)
_NEGATION = re.compile(r"\b(không|cấm|chưa|never|not|no)\b", re.I)
# Dòng thông tin tài liệu và tham chiếu mục/mã tài liệu không phải giá trị quy định để so sánh.
_METADATA = re.compile(r"^(mã tài liệu|phiên bản|version|ngày|date|người phê duyệt|đơn vị soạn thảo|áp dụng cho|dành cho|căn cứ|hệ quản trị|địa chỉ gốc|nguồn)\b|^[^,.;]{2,30},\s*ngày\s", re.I)
_REFERENCE = re.compile(r"\b(?:mục|section|phần|điều|khoản|chương|bước)\s*\d+(?:\.\d+)*|\bngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4}|\b\d+/\d{4}/[\w-]+|\bPN-[A-Z]+-\d+\b|^\d+(?:\.\d+)+\s+", re.I)
# Dòng mã/JSON ví dụ (kể cả dấu ngoặc kép cong từ Word/DOCX), mã lỗi HTTP, định nghĩa cột SQL, dòng ví dụ không phải quy định.
_CODE_OR_EXAMPLE = re.compile(
    r'^[{}\[\]"`\'“”‘’]'
    r'|["“”\'‘’][A-Za-z0-9_.-]+["“”\'‘’]\s*:'
    r'|^\d{3}\s*·\s*[A-Z][A-Z0-9_]{2,}\b'
    r'|\b[2-5]\d{2}\s+[A-Z][A-Z0-9_]{3,}\b'
    r'|^(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(?:https?://|/|·\s*/)'
    r'|^(?:X-[A-Za-z0-9-]+|Content-Type|Authorization|Idempotency-Key)\s*:'
    r'|\b(?:VARCHAR|NVARCHAR|CHAR|INT|BIGINT|SMALLINT|DECIMAL|NUMERIC|BOOLEAN|TIMESTAMP|UUID|TEXT|JSONB)\s*(?:\(\d+(?:,\s*\d+)?\)|·)'
    r'|^ví dụ\b|^example\b|\bví dụ\s*:',
    re.I,
)
VERDICTS = ("CONTRADICTION", "CONSISTENT", "UNRELATED")


@dataclass(frozen=True)
class Statement:
    sid: str
    source_id: str
    source_name: str
    chunk_id: str
    text: str


def _lines(text: str) -> list[str]:
    out = []
    in_code = False
    # PDF ngắt dòng giữa câu: dòng bắt đầu bằng chữ thường nối vào dòng trước chưa kết câu
    for raw in re.sub(r"(?<![.;:!?|\n])\n(?=[a-zà-ỹ][^)\n]{3})(?!\w[.)]\s)", " ", text).splitlines():
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_code = not in_code
            continue
        if in_code or not line or line.startswith("#"):
            continue  # bỏ khối mã và tiêu đề mục, không phải câu quy định
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            line = " · ".join(c for c in cells if c)
        line = re.sub(r"^(#{1,6}|[-*+]|\d+[.)])\s+", "", line)
        out += [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-ZÀ-Ỹ])", line) if s.strip()]
    return out


def extract_statements(chunks: list[SourceChunk], limit: int = 400) -> list[Statement]:
    """Câu có con số hoặc từ quy định, dài 25–320 ký tự, không trùng nội dung trong cùng tài liệu."""
    seen: set[tuple[str, str]] = set()
    out: list[Statement] = []
    share = max(60, limit // max(1, len({c.source_id for c in chunks})))  # chia đều: tài liệu dài đứng đầu không chiếm hết chỗ
    taken: dict[str, int] = {}
    for chunk in chunks:
        for line in _lines(chunk.text):
            if not 25 <= len(line) <= 320 or _METADATA.match(line) or _CODE_OR_EXAMPLE.search(line) \
                    or not (re.search(r"\d", _REFERENCE.sub(" ", line)) or _NORMATIVE.search(line)):
                continue
            mark = (chunk.source_id, line.casefold())
            if mark in seen or taken.get(chunk.source_id, 0) >= share:
                continue
            seen.add(mark)
            taken[chunk.source_id] = taken.get(chunk.source_id, 0) + 1
            out.append(Statement(f"S{len(out) + 1}", chunk.source_id, chunk.source_name, chunk.chunk_id, line))
    return out


def _topic(text: str) -> set[str]:
    return {t for t in _content_tokens(text) if not any(ch.isdigit() for ch in t) and len(t) > 1}


def candidate_pairs(statements: list[Statement], max_pairs: int = 15, min_overlap: float = 0.3, min_shared: int = 3) -> list[dict]:
    """Cặp câu cùng chủ đề (trùng từ nội dung) nhưng khác con số hoặc khác phủ định.

    Mặc định so cặp giữa 2 tài liệu khác nhau; khi toàn bộ phát biểu đến từ duy nhất 1 tài liệu,
    hỗ trợ kiểm tra mâu thuẫn nội bộ giữa các mục/câu khác nhau trong chính tài liệu đó.
    Độ trùng = Jaccard trên từ nội dung; khác phủ định dễ nhiễu hơn nên cần trùng gấp đôi ngưỡng.
    """
    single_source = len({s.source_id for s in statements}) == 1
    eff_overlap = max(min_overlap, 0.35) if single_source else min_overlap
    info = [(s, _topic(s.text), _numbers(_REFERENCE.sub(" ", s.text)), bool(_NEGATION.search(s.text))) for s in statements]
    pairs = []
    for i, (a, ta, na, nega) in enumerate(info):
        for b, tb, nb, negb in info[i + 1:]:
            if not single_source and a.source_id == b.source_id:
                continue
            shared = ta & tb
            if len(shared) < min_shared:
                continue
            overlap = len(shared) / len(ta | tb)
            reason = ("numbers_differ" if na and nb and na != nb and overlap >= eff_overlap
                      else "negation_differs" if nega != negb and overlap >= eff_overlap * 2 else None)
            if reason:
                pairs.append({"a": asdict(a), "b": asdict(b), "overlap": round(overlap, 3), "reason": reason, "shared_terms": sorted(shared)[:12]})
    pairs.sort(key=lambda p: -p["overlap"])
    picked, per_statement = [], {}
    for p in pairs:  # mỗi câu xuất hiện tối đa 2 lần để danh sách đa dạng
        ids = (p["a"]["sid"], p["b"]["sid"])
        if any(per_statement.get(x, 0) >= 2 for x in ids):
            continue
        for x in ids:
            per_statement[x] = per_statement.get(x, 0) + 1
        picked.append({**p, "pair_id": f"P{len(picked) + 1}"})
        if len(picked) >= max_pairs:
            break
    return picked


# Phạm vi theo từng đối tượng ("cho mỗi merchant", "per user"): khác phạm vi thì khác con số không phải mâu thuẫn.
_SCOPE = re.compile(r"\b(?:cho|trên)\s+mỗi\b|\bmỗi\s+(?:merchant|người|user|tài khoản|khách|kỹ sư|nhân viên)\b|\bper\s+(?:user|merchant|account|customer)\b", re.I)


_BANNED = re.compile(r"\b(?:không được(?: phép)?|cấm|nghiêm cấm)\b", re.I)
_ALLOWED = re.compile(r"\bđược\b", re.I)


def _permission_conflict(a_text: str, b_text: str) -> bool:
    """"Không được mang máy tính về nhà" / "được mang máy tính về nhà khi có việc gấp": một bên cấm, một bên cho phép đúng một việc."""
    if bool(_BANNED.search(a_text)) == bool(_BANNED.search(b_text)) or not (_ALLOWED.search(a_text) and _ALLOWED.search(b_text) or "cấm" in (a_text + b_text).lower()):
        return False
    ta, tb = _topic(a_text), _topic(b_text)
    return len(ta & tb) >= 4 and len(ta & tb) >= 0.8 * min(len(ta), len(tb))


def unconfirmed_reason(value_a: str, value_b: str, a_text: str, b_text: str) -> str | None:
    """Lý do chưa thể xác nhận một kết luận "mâu thuẫn"; None khi xác nhận được.

    Chỉ tự xác nhận xung đột con số: hai giá trị có thật trong hai câu, khác nhau, và cùng phạm vi.
    Mâu thuẫn không dựa trên con số vẫn hiện cho người duyệt nhưng không được hệ thống tự khẳng định.
    """
    na, nb = _numbers(value_a), _numbers(value_b)
    if not (na and nb):
        return None if _permission_conflict(a_text, b_text) else "non_numeric_unverified"
    if not (na <= _numbers(a_text) and nb <= _numbers(b_text)) or na == nb:
        return "unverified_values"
    if bool(_SCOPE.search(a_text)) != bool(_SCOPE.search(b_text)):
        return "different_scope"
    return None


async def judge_pair(provider, a: dict, b: dict) -> dict:
    agents = active_pack()["agents"]
    agent = profile("general") if "general" in agents else profile(active_pack()["default_domain"])
    schema = _obj({"verdict": {"type": "string", "enum": list(VERDICTS)}, "severity": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
                   "same_subject": {"type": "boolean"}, "value_a": {"type": "string"}, "value_b": {"type": "string"},
                   "explanation": {"type": "string"}})
    system = (
        f"CONSISTENCY_CHECKER. Role={agent['name']}. Two statements come from different documents of the same organization or project. "
        "CONTRADICTION only when both statements set a rule or value for exactly the same subject and scope, and the values "
        "or rules cannot both hold. Different numbers are NOT a contradiction when they describe different things: a target "
        "versus an alert threshold, a per-user limit versus a system total, an example versus a rule, a whole versus a part. "
        "Examples: 'logs are kept 90 days' vs 'logs are kept 30 days' -> CONTRADICTION; 'response under 2 s (target)' vs "
        "'alert when over 5 s' -> CONSISTENT; 'max 50 files per user' vs 'system stores max 10000 files' -> CONSISTENT. "
        "UNRELATED: different subjects. For a CONTRADICTION copy the conflicting value from each statement into value_a and "
        "value_b. Return JSON only."
    )
    user = (f"Tài liệu A ({a['source_name']}):\n{a['text']}\n\nTài liệu B ({b['source_name']}):\n{b['text']}\n\n"
            'Schema: {"verdict":"CONTRADICTION|CONSISTENT|UNRELATED","severity":"HIGH|MEDIUM|LOW","same_subject":true,'
            '"value_a":"giá trị trong A","value_b":"giá trị trong B","explanation":"..."}\n'
            "NGÔN NGỮ: explanation viết hoàn toàn bằng tiếng Việt tự nhiên trong một hai câu (gọi là Tài liệu A, Tài liệu B; không dùng từ tiếng Anh như STATEMENT A/B).")
    obj, measured = await _call(provider, system, user, schema, 350)
    verdict = str(obj.get("verdict") or "").upper()
    flags = []
    if verdict not in VERDICTS:
        verdict, flags = "UNRELATED", ["invalid_model_output"]
    if verdict == "CONTRADICTION" and obj.get("same_subject") is False:
        verdict, flags = "UNRELATED", ["different_subject"]
    elif verdict == "CONTRADICTION" and (reason := unconfirmed_reason(str(obj.get("value_a") or ""), str(obj.get("value_b") or ""), a["text"], b["text"])):
        verdict, flags = "UNRELATED", [reason]
    severity = str(obj.get("severity") or "").upper()
    return {"verdict": verdict, "severity": severity if severity in ("HIGH", "MEDIUM", "LOW") else "LOW",
            "value_a": _text(obj.get("value_a"), 120), "value_b": _text(obj.get("value_b"), 120),
            "explanation": _text(obj.get("explanation"), 400), "flags": flags, **measured}
