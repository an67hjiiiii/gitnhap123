"""Công cụ nghiệp vụ dùng chung cho các ngành: kiểm tra điều kiện của một tình huống, quy trình từng bước.

Mô hình chỉ trích và đối chiếu từng mục kèm mã đoạn; luật cố định ở đây lọc mục thiếu căn cứ và suy ra kết luận
tổng, để kết luận không phụ thuộc lời tự đánh giá của mô hình. Không đi qua planner nên A/B/C giữ nguyên.
"""

from __future__ import annotations

import re
import time

from app.core.citations import validate_citations
from app.core.types import SourceChunk
from app.research.registry import profile

from .quantities import bounds, check, facts, flat, match
from .traceability import _decode, _numbers, assign_agent

VERDICTS = ("MET", "NOT_MET", "UNKNOWN")
_VERDICT_VI = {"NOT_MET": "không đạt", "MET": "đạt", "UNKNOWN": "chưa xác định"}


def _summary(conditions: list[dict]) -> str:
    """Câu giải thích dưới kết luận, ghép từ các điều kiện đã xét để không trái với nhãn (lời mô hình hay lan man)."""
    def listing(verdict: str) -> str:
        return "; ".join(c["condition"].strip(" .") + (f" (tình huống nêu: {c['case_fact'].strip(' .')})" if c.get("case_fact") else "")
                         for c in conditions if c["verdict"] == verdict)
    failed, unknown = listing("NOT_MET"), listing("UNKNOWN")
    if not failed and not unknown:
        return f"Đạt cả {len(conditions)} điều kiện liên quan." if len(conditions) > 1 else "Đạt điều kiện liên quan."
    return " ".join(x for x in (failed and f"Không đạt: {failed}.", unknown and f"Chưa đủ thông tin để xét: {unknown}.") if x)

MAX_CONDITIONS = 12
MAX_STEPS = 15


# Số thứ tự cấu trúc ("Điều 10", "Mục 8", dòng "2." / "a)") không phải con số của quy định.
_STRUCTURE = re.compile(r"\b(?:điều|mục|khoản|chương|phần)\s+\d+[a-zđ]?(?:\.\d+[a-zđ]?)*\b|^\s*#*\s*(?:\d{1,2}|[a-zđ])[.)](?=\s)",
                        re.IGNORECASE | re.MULTILINE)


def _rule_text(text: str) -> str:
    return _STRUCTURE.sub(" ", text)


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def _coverage(part: str, whole: str) -> float:
    words = _words(part)
    return len(words & _words(whole)) / len(words) if words else 0.0


def overall_verdict(conditions: list[dict], removed: int = 0) -> str:
    """Không đạt một điều kiện là không đủ; còn điều kiện chưa xác định là thiếu thông tin; tất cả đạt mới đủ.

    Không còn điều kiện nào: có mục bị loại (thiếu căn cứ, chép từ tình huống) là UNRESOLVED, không có gì là NO_RULE.
    """
    if not conditions:
        return "UNRESOLVED" if removed else "NO_RULE"
    verdicts = {c["verdict"] for c in conditions}
    if "NOT_MET" in verdicts:
        return "NOT_ELIGIBLE"
    if "UNKNOWN" in verdicts:
        return "INSUFFICIENT_INFO"
    return "ELIGIBLE"


def _evidence_block(evidence: list[SourceChunk]) -> str:
    return "\n\n".join(f"[{c.chunk_id}] ({c.source_name})\n{c.text}" for c in evidence)


def _evidence_meta(evidence: list[SourceChunk]) -> list[dict]:
    return [{"chunk_id": c.chunk_id, "source_name": c.source_name, "score": round(float(c.score or 0), 4)} for c in evidence]


# 21/11: danh sách điều kiện dài vượt 700 token mặc định → JSON bị cắt, kết quả rỗng ("Chưa trích được điều kiện")
COND_MAX_TOKENS = 1400


def _lang(text: str) -> str:
    """Câu hỏi tiếng Việt thì mọi ô viết tiếng Việt (mô hình 4B hay viết phần giải thích bằng tiếng Anh)."""
    from app.research.pipeline import reply_language_of  # nhập muộn tránh vòng import
    return ("Write every text field (condition, case_fact, reason, note, action, actor) in Vietnamese."
            if reply_language_of(text) == "vi" else "Write every text field in English.")


async def _ask(provider, system: str, user: str, schema: dict, max_tokens: int | None = None):
    structured = getattr(provider, "generate_structured", None)
    if not callable(structured):
        return await provider.generate(system=system, user=user)
    # 21/11: mặc định 700 token cắt giữa JSON (ngưỡng, quy trình, điều kiện) → kết quả rỗng; công cụ phân tích dùng tối thiểu 1.400
    if getattr(provider, "supports_per_call_output_tokens", False):
        extra = {"max_output_tokens": max(max_tokens or 0, COND_MAX_TOKENS)}
    else:
        extra = {"max_output_tokens": max_tokens} if max_tokens else {}
    return await structured(system=system, user=user, response_schema=schema, **extra)


_ABSENT = re.compile(r"^\s*(?:không|chưa)\s+(?:có|nêu|quy định|rõ|xác định)|^\s*(?:n/?a|none|không)\s*\.?$", re.IGNORECASE)


def _present(text: str) -> str:
    """Ô mô hình điền "Không có thông tin…" thì coi như để trống."""
    return "" if _ABSENT.search(text or "") else text


def _usage(response) -> dict:
    usage = getattr(response, "usage", None)
    return {"input_tokens": int(getattr(usage, "input_tokens", 0) or 0), "output_tokens": int(getattr(usage, "output_tokens", 0) or 0)}


def _text(value: object, limit: int = 400) -> str:
    return " ".join(str(value or "").split())[:limit]


# So con số bằng luật cố định (thử theo vai 20/11: "ĐTB từ 3,2 và rèn luyện từ 70" với tình huống "ĐTB 3,4; rèn luyện 65"
# bị mô hình kết luận "chưa rõ"). Đọc số, đơn vị và ghép đúng tên tiêu chí: quantities.py. Thiếu số của vế nào thì không
# kết luận (giữ nhận định của mô hình).
_EXCLUDED = re.compile(r"\b(khong duoc|khong du|bi loai|khong xet)\b(?! (?:vuot|qua))")
_LIMIT_WORDS = re.compile(r"\bkhong (?:duoc )?(?:vuot(?: qua)?|qua|duoi|it hon|thap hon|lon hon|nhieu hon)\b")
_DENIED = re.compile(r"\b(khong|chua|cam)\b")
_MUST = re.compile(r"\b(?:thi )?(?:phai|bat buoc|can)\b")
_AT_MOST = re.compile(r"^(?P<a>.+?)\bkhong (?:duoc )?(?:vuot(?: qua)?|qua|lon hon|nhieu hon)\b(?P<b>[^\d]+)$")
APPROVAL_RULE = re.compile(r"(?:\b(?:do|boi|phai duoc)\b|:)[^;.]{2,60}?\bduyet\b|^\W*(?:\d+[.)] )?(?:truong|pho|giam doc|ke toan|phong|ban|hieu truong|chu tich)[a-z ]{0,40}\bduyet\b")
NOT_APPLICABLE = "NOT_APPLICABLE"
# "Cứ đủ 5 năm làm việc thì được cộng thêm 1 ngày phép": quyền lợi, không phải điều kiện của lá đơn
_BENEFIT = re.compile(r"\bduoc (?:cong|tang|tra|huong|giam|nghi)\b(?! (?:toi da|khong qua))[^.;]*\d|\btheo ty le\b")


def _exclusion_verdict(head: str, known: list) -> str | None:
    """Loại trừ: MỘT số rơi vào ngưỡng là không đạt; chỉ đạt khi tình huống nói về mọi mục ("mọi học phần từ 6,0")."""
    limits = bounds(head)
    hits = match(limits[0], known) if len(limits) == 1 else []
    if not hits or any(f.negated for f in hits):
        return None
    if any(limits[0].holds(f.value) for f in hits):
        return "NOT_MET"
    return "MET" if any(f.every for f in hits) else "UNKNOWN"


def _compare_facts(left: str, right: str, known: list) -> str | None:
    """"Số ngày xin nghỉ không được vượt quá số ngày phép còn lại": so hai con số cùng có trong tình huống."""
    def find(name):
        words = {w for w in re.findall(r"[a-z]+", name) if len(w) > 1}
        scored = sorted(((len(words & f.words) / len(f.words), f.value, f) for f in known if f.words and not f.negated), key=lambda x: -x[0])
        return scored[0] if scored and scored[0][0] > 0.5 and (len(scored) == 1 or scored[0][0] > scored[1][0]) else None
    a, b = find(left), find(right)
    if not a or not b or a[2] is b[2] or a[2].unit != b[2].unit:
        return None
    return "MET" if a[1] <= b[1] else "NOT_MET"


def numeric_verdict(condition: str, case: str, loose: tuple[str, ...] = ()) -> str | None:
    """MET / NOT_MET / UNKNOWN do mã so số; NOT_APPLICABLE khi điều kiện chỉ áp cho mức khác ("từ 20 triệu trở lên phải kèm 3 báo giá"
    với đơn 12 triệu); None khi không đủ dữ kiện để kết luận."""
    known, folded = facts(case), flat(condition)
    # điều kiện loại trừ "có học phần dưới 5,0 ... không được xét": so vế ngưỡng đứng trước chữ "không" rồi đảo kết quả
    # (28/11: trước đây bỏ qua nên ca 4,8 < 5,0 ra "chưa rõ" thay vì "không đạt")
    if excl := _EXCLUDED.search(folded):
        head = condition[:excl.start()]
        return None if not head.strip() or _DENIED.search(flat(head)) else _exclusion_verdict(head, known)
    limits = bounds(condition)
    if not limits:
        pair = _AT_MOST.match(folded.strip(" ."))
        return _compare_facts(pair.group("a"), pair.group("b"), known) if pair else None
    if _DENIED.search(_LIMIT_WORDS.sub(" ", folded)):
        return None  # phủ định khác: không so số, giữ nhận định ban đầu
    must = _MUST.search(folded, limits[0].end)
    if must:  # "<mức áp dụng> phải <yêu cầu>": mức áp dụng không phải điều kiện để đạt
        scope = [check(b, known, loose)[0] for b in limits if b.start < must.start()]
        if False in scope:
            return NOT_APPLICABLE
        limits = [b for b in limits if b.start > must.start()]
        if None in scope or not limits:
            return None
    results = [check(b, known, loose)[0] for b in limits]
    if re.search(r"\bhoac\b", folded):
        return "MET" if True in results else "NOT_MET" if None not in results else None
    if False in results:
        return "NOT_MET"
    return "UNKNOWN" if must and None in results else None if None in results else "MET"


def _named(name: str, text: str) -> bool:
    """Câu có nói tới loại đơn này không. Tên từ ba chữ có thể bị đảo: "làm thêm giờ" viết thành "số giờ làm thêm"."""
    words, said = re.findall(r"[a-z0-9]+", flat(name)), re.findall(r"[a-z0-9]+", flat(text))
    if f" {' '.join(words)} " in f" {' '.join(said)} ":
        return True
    span = len(words) + 2
    return len(words) >= 3 and any(set(words) <= set(said[i:i + span]) for i in range(len(said)))


def rules_about(subject: str, evidence: list[SourceChunk]) -> list[tuple[str, str]]:
    """(mã đoạn, câu quy định) thuộc mục nói về loại đơn này: tên loại đơn nằm ở đề mục hoặc ngay trong câu."""
    out = []
    for c in evidence:
        heading = ""
        for line in c.text.splitlines():
            if re.match(r"\s*(?:#|Điều\s+\d)", line):
                heading = line
                continue
            for sentence in re.split(r"(?<=[.;])\s+(?=\D)", re.sub(r"^\s*(?:\d{1,2}[.)]|[a-zđ][.)]|[-*•])\s+", "", line)):
                if len(sentence) > 15 and (_named(subject, heading) or _named(subject, sentence)):
                    out.append((c.chunk_id, sentence.strip()))
    return out


_SUBJECT = re.compile(r"\b(duoc|dieu kien|tieu chuan|huong|xin)\s+([a-z ]+?)(?=\s+\d|\s+khong\b|\s+(neu|khi|trong|tai)\b|[?.,;]|$)")


def question_subject(question: str) -> list[str]:
    """Chủ đề của câu hỏi điều kiện: phần sau "được / đủ điều kiện / hưởng / xin" tới con số hoặc "không".
    "Có được nghỉ phép 6 ngày không?" → ["nghi_phep"]; "Có đủ điều kiện học bổng không?" → ["hoc_bong"]."""
    from app.retrieval.hybrid import _STOP, fold
    m = _SUBJECT.search(fold(question))
    if not m:
        return []
    # "đáp ứng điều kiện theo quy định không": chữ chung chung, không phải chủ đề (13/12: làm mọi đơn từ bị báo "không có quy định")
    words = [w for w in m.group(2).split() if w not in _STOP and len(w) > 1]
    if {"quy", "dinh"} <= set(words) or {"quy", "che"} <= set(words) or {"noi", "quy"} <= set(words):
        words = [w for w in words if w not in {"theo", "quy", "dinh", "che", "noi", "hien", "hanh"}]
    words = words[:3]
    return [f"{x}_{y}" for x, y in zip(words, words[1:])] or words


def mentions_question(question: str, evidence: list[SourceChunk]) -> bool:
    """Đoạn quy định có nói tới chủ đề của câu hỏi không. Dùng để không ép mô hình tìm điều kiện trong tài liệu không
    liên quan (P1-1, 20/11). Không tách được chủ đề thì coi là có (giữ hành vi cũ: hỏi lại một lần)."""
    from app.retrieval.hybrid import tokens
    subject = question_subject(question)
    if not subject:
        return True
    return bool(set(subject) & set(tokens(" ".join(c.text for c in evidence))))


async def check_conditions(provider, question: str, case: str, evidence: list[SourceChunk], subject: str = "") -> dict:
    """subject: tên loại đơn ("nghỉ phép", "tạm ứng"). Có tên thì mã cố định tự đọc mọi câu có ngưỡng số của loại đơn đó,
    nên hạn gửi đơn, mức tối đa không bị sót khi mô hình quên liệt kê."""
    started = time.perf_counter()
    _, agent_id = assign_agent(f"{question}\n{case}")
    agent = profile(agent_id)
    base = {"agent": agent_id, "agent_name": agent["name"], "evidence": _evidence_meta(evidence), "conditions": [],
            "removed": 0, "note": "", "input_tokens": 0, "output_tokens": 0}
    if not evidence:
        return {**base, "overall": "NO_RULE", "note": "Không tìm thấy đoạn quy định nào liên quan trong tài liệu đã chọn.",
                "latency_ms": int((time.perf_counter() - started) * 1000)}
    if not mentions_question(question, evidence):
        # P1-1: các đoạn tìm được không nói tới chủ đề câu hỏi (vd. hỏi nghỉ phép trong kho tài liệu kỹ thuật):
        # báo không có quy định, không gọi mô hình để khỏi ép nó "tìm" điều kiện trong tài liệu không liên quan
        return {**base, "overall": "NO_RULE", "note": "Các đoạn tìm được trong tài liệu đã chọn không nói tới nội dung câu hỏi.",
                "latency_ms": int((time.perf_counter() - started) * 1000)}
    if subject and not any(_named(subject, f"{c.source_name} {c.text}") for c in evidence):
        return {**base, "overall": "NO_RULE", "note": f"Tài liệu đã chọn không có quy định về {subject}.",
                "latency_ms": int((time.perf_counter() - started) * 1000)}
    ids = [c.chunk_id for c in evidence]
    system = (
        f"CONDITION_CHECKER. Role={agent['name']}. Scope={agent['scope']}. "
        "From the RULE EVIDENCE list every condition that the QUESTION depends on, copying each condition faithfully "
        "with its numbers, and cite the chunk that states it. For each condition compare it with the CASE: "
        "MET if the case clearly satisfies it, NOT_MET if the case clearly violates it, UNKNOWN if the case does not say. "
        "case_fact must quote what the CASE says about that condition, or be empty. Conditions are rules written in the "
        "RULE EVIDENCE; never turn facts from the CASE into conditions. Do not invent facts or conditions. "
        "List at most 6 conditions, only rules that directly decide the QUESTION (skip unrelated rules such as discipline or sales targets, "
        + ("and skip rules about who approves). " if subject else
           "and skip procedural rules such as who approves or how many days in advance to file, unless the QUESTION asks about them). ")
        +        "An exclusion rule ('X below N is not allowed') is NOT_MET when the CASE shows X below N. "
        + _lang(question) + " Return JSON only."
    )
    # quy định đứng trước tình huống: mô hình nhỏ ít chép dữ kiện thành điều kiện hơn
    user = f"RULE EVIDENCE:\n{_evidence_block(evidence)}\n\nQUESTION: {question}\n\nCASE:\n{case}"
    schema = {
        "type": "object",
        "properties": {
            "conditions": {"type": "array", "items": {"type": "object", "properties": {
                "condition": {"type": "string"}, "citation": {"type": "string", "enum": ids},
                # 10/12: reason đứng TRƯỚC verdict: mô hình sinh theo thứ tự trường, lý luận trước rồi mới kết luận (nhãn hết trái lời giải thích)
                "case_fact": {"type": "string"}, "reason": {"type": "string"},
                "verdict": {"type": "string", "enum": list(VERDICTS)}}, "required": ["condition", "citation", "case_fact", "reason", "verdict"],
                "additionalProperties": False}},
            "note": {"type": "string"},
        },
        "required": ["conditions", "note"], "additionalProperties": False,
    }
    response = await _ask(provider, system, user, schema)
    usage = _usage(response)
    obj = _decode(response.text)
    conditions, removed, copied = _grounded_conditions(obj, case, evidence)
    if not conditions and (copied or not obj.get("conditions")):
        # mô hình chỉ lặp lại tình huống hoặc trả rỗng (mô hình nhỏ hay dao động): hỏi lại đúng một lần
        why = (f"REJECTED (facts from the CASE, not rules): {'; '.join(copied)}" if copied
               else "Your previous answer listed no conditions, but the RULE EVIDENCE above contains rules related to the QUESTION.")
        retry = f"{user}\n\n{why}\nList the rules from the RULE EVIDENCE that decide the QUESTION, then compare each with the CASE."
        response = await _ask(provider, system, retry, schema)
        usage = {k: usage[k] + v for k, v in _usage(response).items()}
        obj = _decode(response.text)
        conditions, more, _ = _grounded_conditions(obj, case, evidence)
        removed += more
    skipped = [c["condition"] for c in conditions if not_applicable(c["condition"], case)]
    # ai duyệt là thủ tục, không phải điều kiện đạt hay không ("Đơn dưới 5 ngày do Trưởng phòng duyệt" không làm đơn 6 ngày bị trượt)
    off_topic = lambda rule: bool(APPROVAL_RULE.search(flat(rule)) or subject and _BENEFIT.search(flat(rule)))  # noqa: E731
    conditions = [c for c in conditions if c["condition"] not in skipped and not off_topic(c["condition"])]
    loose = ("dong",) if subject else ()
    for c in conditions:
        # DS-08: không chạy numeric_verdict khi chính ngưỡng số trong điều kiện không có trong nguồn (tránh nâng UNKNOWN -> MET)
        if "numbers_not_in_source" in (c.get("flags") or ()):
            continue
        ruled = numeric_verdict(c["condition"], case, loose)
        if ruled == NOT_APPLICABLE:
            skipped.append(c["condition"])
        elif ruled and ruled != c["verdict"]:  # phép so con số do luật cố định làm, thay nhận định của mô hình
            # 10/12: lời giải thích cũ của mô hình đi với kết luận cũ; giữ lại sẽ trái nhãn mới
            c.update(verdict=ruled, flags=[*c["flags"], "numeric_rule"], reason="")
        elif ruled is None and c["verdict"] != "UNKNOWN" and any(b.unit == "%" for b in bounds(c["condition"])) and not any(f.unit == "%" for f in facts(case)):
            # "không quá 50% số giờ làm việc" với "5 giờ": phải biết số gốc mới tính được, không nhận lời đoán của mô hình
            c.update(verdict="UNKNOWN", flags=[*c["flags"], "percent_needs_base"], reason="Chưa kết luận: quy định tính theo phần trăm, tình huống chưa nêu tỷ lệ.")
        if ruled and not c["case_fact"]:
            c["case_fact"] = _fact_text(c["condition"], case, loose)
    for chunk_id, rule in rules_about(subject, evidence) if subject else []:
        if off_topic(rule) or any(_coverage(rule, c) > 0.7 or _coverage(c, rule) > 0.7 for c in [*skipped, *(c["condition"] for c in conditions)]):
            continue
        ruled = numeric_verdict(rule, case, loose)
        if ruled == NOT_APPLICABLE:
            skipped.append(rule)
        elif ruled:
            conditions.append({"condition": rule, "citation": chunk_id, "case_fact": _fact_text(rule, case, loose), "verdict": ruled,
                               "reason": "", "flags": ["numeric_rule"]})
    conditions = [c for c in conditions if c["condition"] not in skipped]
    note = _summary(conditions) if conditions else _text(obj.get("note"), 500)
    for code, vi in _VERDICT_VI.items():  # mô hình hay chép nguyên mã kết luận vào câu giải thích cho người đọc
        note = re.sub(rf"\b{code}\b", vi, note)
    if skipped:
        note = (note + " " if note else "") + "Không áp dụng cho trường hợp này: " + "; ".join(skipped)
    return {**base, **usage, "conditions": conditions, "removed": removed,
            # có đoạn quy định mà không trích được điều kiện: chưa kết luận; mọi điều kiện của loại đơn này chỉ áp cho mức khác: không vướng gì
            "overall": overall_verdict(conditions, removed) if conditions else "ELIGIBLE" if subject and skipped else "UNRESOLVED",
            "note": note, "latency_ms": int((time.perf_counter() - started) * 1000)}


def _fact_text(condition: str, case: str, loose: tuple[str, ...] = ()) -> str:
    """Phần tình huống đã đem so với điều kiện, để người đọc thấy ngay con số nào được dùng."""
    known, used = facts(case), []
    for b in bounds(condition):
        used += [f.text for f in match(b, known, loose)]
    if not used:
        words = set(re.findall(r"[a-z]+", flat(condition)))
        used = [f.text for f in known if f.words and len(f.words & words) / len(f.words) > 0.5]
    return "; ".join(dict.fromkeys(used))[:400]


_OUTSIDE = re.compile(r"\b(?:ngoai|khong thuoc)\s+([a-z]+(?: [a-z]+)?)")
_DUTY = re.compile(r"\b(phai|bat buoc|can|duoc|khong)\b")


def not_applicable(condition: str, case: str) -> bool:
    """"Giáo viên trường công lập phải có chứng chỉ" không áp cho người ở trường NGOÀI công lập, và ngược lại.
    Chỉ xét khi tên nhóm đứng trong chủ ngữ (trước "phải/bắt buộc/không…"); "phải thuộc nhóm X" vẫn là điều kiện."""
    from app.retrieval.hybrid import fold
    cond, facts = fold(condition), fold(case)
    duty = _DUTY.search(cond)
    subject = cond[:duty.start()] if duty else ""
    out = _OUTSIDE.search(facts)
    if out and (g := out.group(1)) in subject:
        bare = re.search(rf"(?<!ngoai )(?<!khong thuoc ){re.escape(g)}", subject)
        return bool(bare) and not re.search(rf"(?<!ngoai )(?<!khong thuoc ){re.escape(g)}", facts)
    sub_out = _OUTSIDE.search(subject)
    return bool(sub_out) and not _OUTSIDE.search(facts) and sub_out.group(1) in facts


def _grounded_conditions(obj: dict, case: str, evidence: list[SourceChunk]) -> tuple[list[dict], int, list[str]]:
    """Điều kiện còn lại sau luật cố định, số mục bị loại, và các "điều kiện" chép từ tình huống."""
    by_id = {c.chunk_id: c for c in evidence}
    case_numbers = _numbers(case)
    conditions, removed, copied = [], 0, []
    for raw in obj.get("conditions") or []:
        if not isinstance(raw, dict) or not _text(raw.get("condition")):
            continue
        valid, _ = validate_citations([str(raw.get("citation") or "")], evidence)
        if not valid:
            removed += 1  # điều kiện không có căn cứ trong tài liệu: không dùng để kết luận
            continue
        item = {"condition": _text(raw.get("condition")), "citation": valid[0], "case_fact": _text(raw.get("case_fact")),
                "verdict": str(raw.get("verdict") or "").upper(), "reason": _text(raw.get("reason")), "flags": []}
        if item["verdict"] not in VERDICTS:
            item["verdict"], item["flags"] = "UNKNOWN", ["invalid_model_output"]
        targets = _numbers(_rule_text(item["condition"]))
        if targets - _numbers(_rule_text(by_id[item["citation"]].text)):
            # mô hình nhỏ hay dẫn nhầm đoạn bên cạnh: đoạn đã đọc nào chứa đủ con số thì dẫn đoạn đó
            fix = next((c for c in evidence if not targets - _numbers(_rule_text(c.text))), None)
            if fix is not None:
                item["citation"] = fix.chunk_id
                item["flags"].append("citation_corrected")
            else:
                item["verdict"] = "UNKNOWN"
                item["flags"].append("numbers_not_in_source")
                item["reason"] = "Chưa kết luận: con số của điều kiện không có trong đoạn tài liệu đã đọc."
        source = _rule_text(by_id[item["citation"]].text)
        in_case, in_rule = _coverage(item["condition"], case), _coverage(_rule_text(item["condition"]), source)
        if in_case >= 0.8 and in_case > in_rule:
            removed += 1  # "điều kiện" chép từ tình huống chứ không phải quy định trong tài liệu
            copied.append(item["condition"])
            continue
        if item["verdict"] != "UNKNOWN" and not item["case_fact"]:
            item["verdict"] = "UNKNOWN"
            item["flags"].append("no_case_fact")
            item["reason"] = "Chưa kết luận: tình huống không nêu dữ kiện cho điều kiện này."
        if item["verdict"] != "UNKNOWN" and _numbers(item["case_fact"]) - case_numbers:
            item["verdict"] = "UNKNOWN"  # dữ kiện mô hình tự thêm, không có trong tình huống
            item["flags"].append("fact_not_in_case")
            item["reason"] = "Chưa kết luận: dữ kiện mô hình nêu không có trong tình huống."
        conditions.append(item)
        if len(conditions) == MAX_CONDITIONS:
            break
    return conditions, removed, copied


_CONDITION_STEP = re.compile(r"\b(duoc xet|khong duoc|du dieu kien|tro len|thap hon|duoi \d)")
_ACTION_VERB = re.compile(r"\b(lap|nop|gui|tham dinh|phe duyet|duyet|ky ten|ky duyet|thong bao|kiem tra|tiep nhan|xet duyet|cong bo|ban hanh|chuyen)\b")
_TIME_CUE = re.compile(r"\d|\b(ngay|gio|tuan|thang|nam|truoc|sau|trong|cham nhat|han|ky)\b")


_TOPIC_FILLER = set("quy trinh thu tuc cac buoc cach ho so giay to can nhung gi nhu the nao lam sao thuc hien ve cho cua de muon khi bao gom la theo tung bao lau "
                    "can phai moi nguoi toi em minh va hay liet ke cho biet procedure process steps how to the for of".split())


def _topic_in(topic: str, evidence: list[SourceChunk]) -> bool:
    """Tên quy trình có trong tài liệu không: ít nhất một cặp chữ của tên xuất hiện liền nhau. Tên chỉ có một chữ thì tìm chữ đó."""
    words = [w for w in re.findall(r"[a-z0-9]+", flat(topic)) if w not in _TOPIC_FILLER]
    if not words:
        return True  # không tách được tên: giữ như cũ, để mô hình đọc
    text = " ".join(re.findall(r"[a-z0-9]+", flat(" ".join(f"{c.source_name} {c.text}" for c in evidence))))
    wanted = [f"{a} {b}" for a, b in zip(words, words[1:])] or words
    return any(f" {w} " in f" {text} " for w in wanted)


async def extract_procedure(provider, topic: str, evidence: list[SourceChunk]) -> dict:
    from app.retrieval.hybrid import fold
    started = time.perf_counter()
    _, agent_id = assign_agent(topic)
    agent = profile(agent_id)
    base = {"agent": agent_id, "agent_name": agent["name"], "evidence": _evidence_meta(evidence), "steps": [],
            "documents": [], "fees": [], "removed": 0, "note": "", "input_tokens": 0, "output_tokens": 0}
    if not evidence:
        return {**base, "note": "Không tìm thấy đoạn nào mô tả quy trình này trong tài liệu đã chọn.",
                "latency_ms": int((time.perf_counter() - started) * 1000)}
    if not _topic_in(topic, evidence):
        # hỏi "quy trình tuyển dụng" trong tài liệu mua sắm: mô hình vẫn chép các bước mua sắm ra (13/12)
        return {**base, "note": "Tài liệu đã chọn không nói tới quy trình này. Hãy chọn đúng tài liệu hoặc viết lại tên quy trình theo lời trong tài liệu.",
                "latency_ms": int((time.perf_counter() - started) * 1000)}
    ids = [c.chunk_id for c in evidence]
    system = (
        f"PROCEDURE_EXTRACTOR. Role={agent['name']}. Scope={agent['scope']}. "
        "Using only the EVIDENCE, list the steps of the requested PROCEDURE in order. For each step give the action, "
        "who performs or approves it, the time limit and the papers or outputs, exactly as the evidence states; leave a "
        "field empty when the evidence does not say. Cite the chunk for every step. Also list only the papers the "
        "evidence says must be submitted for THIS procedure, each with a citation (empty if none), and any fees or charges "
        "exactly as stated, each with a citation (empty if none). Do not invent steps. Eligibility rules (who qualifies, "
        "score thresholds, 'X is not allowed') are NOT steps: do not list them as steps. Keep every field short (under 25 words, a paper is its name only); at most 8 steps and 10 papers. "
        + _lang(topic) + " Return JSON only."
    )
    user = f"PROCEDURE: {topic}\n\nEVIDENCE:\n{_evidence_block(evidence)}"
    schema = {
        "type": "object",
        "properties": {
            "steps": {"type": "array", "items": {"type": "object", "properties": {
                "action": {"type": "string"}, "actor": {"type": "string"}, "deadline": {"type": "string"},
                "outputs": {"type": "string"}, "citation": {"type": "string", "enum": ids}},
                "required": ["action", "actor", "deadline", "outputs", "citation"], "additionalProperties": False}},
            "documents": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "citation": {"type": "string", "enum": ids}},
                "required": ["name", "citation"], "additionalProperties": False}},
            "fees": {"type": "array", "items": {"type": "object", "properties": {
                "text": {"type": "string"}, "citation": {"type": "string", "enum": ids}},
                "required": ["text", "citation"], "additionalProperties": False}},
            "note": {"type": "string"},
        },
        "required": ["steps", "documents", "fees", "note"], "additionalProperties": False,
    }
    response = await _ask(provider, system, user, schema, max_tokens=2400 if getattr(provider, "supports_per_call_output_tokens", False) else None)
    obj = _decode(response.text)
    by_id = {c.chunk_id: c for c in evidence}
    steps, removed, conditions_seen = [], 0, []
    for raw in obj.get("steps") or []:
        if not isinstance(raw, dict) or not _text(raw.get("action")):
            continue
        valid, _ = validate_citations([str(raw.get("citation") or "")], evidence)
        if not valid:
            removed += 1  # bước không có căn cứ: bỏ, không đoán
            continue
        step = {"order": len(steps) + 1, "action": _text(raw.get("action")), "actor": _present(_text(raw.get("actor"), 160)),
                "deadline": _present(_text(raw.get("deadline"), 160)), "outputs": _present(_text(raw.get("outputs"), 240)),
                "citation": valid[0], "flags": []}
        source = _rule_text(by_id[valid[0]].text)
        if _CONDITION_STEP.search(fold(step["action"])) and not _ACTION_VERB.search(fold(step["action"])):
            conditions_seen.append(step["action"])  # 28/11: điều kiện xét ("được xét khi điểm từ 3,2") bị mô hình đưa thành bước
            continue
        if step["deadline"] and not _TIME_CUE.search(fold(step["deadline"])):
            step["deadline"] = ""  # "Thẩm định", "Phê duyệt" không phải thời hạn
            step["flags"].append("deadline_not_time")
        if step["deadline"] and re.fullmatch(r"\s*(?:bước|step)\s+\d+\s*[.:)]?\s*", step["deadline"], re.IGNORECASE):
            step["deadline"] = ""  # mô hình nhầm số thứ tự bước làm thời hạn
            step["flags"].append("deadline_is_step_label")
        elif step["deadline"] and _numbers(step["deadline"]) - _numbers(source):
            step["deadline"] = ""  # thời hạn có con số không nằm trong đoạn trích: không hiển thị
            step["flags"].append("deadline_not_in_source")
        steps.append(step)
        if len(steps) == MAX_STEPS:
            break
    documents, seen = [], set()
    for raw in obj.get("documents") or []:
        name = _text(raw.get("name"), 200) if isinstance(raw, dict) else ""
        valid, _ = validate_citations([str(raw.get("citation") or "")], evidence) if name else ([], [])
        if name and not valid:
            removed += 1  # giấy tờ không có căn cứ: bỏ
        elif name and name.casefold() not in seen:
            seen.add(name.casefold())
            documents.append({"name": name, "citation": valid[0]})
    fees = []
    for raw in obj.get("fees") or []:
        text = _text(raw.get("text"), 240) if isinstance(raw, dict) else ""
        valid, _ = validate_citations([str(raw.get("citation") or "")], evidence) if text else ([], [])
        # lệ phí phải có căn cứ và mọi con số phải có trong đoạn được dẫn
        if text and valid and not _numbers(_rule_text(text)) - _numbers(_rule_text(by_id[valid[0]].text)):
            fees.append({"text": text, "citation": valid[0]})
        elif text:
            removed += 1
    for i, s in enumerate(steps, start=1):
        s["order"] = i
    note = _text(obj.get("note"), 500)
    if conditions_seen:
        note = (note + " " if note else "") + "Điều kiện (không phải bước): " + "; ".join(conditions_seen[:4])
    return {**base, **_usage(response), "steps": steps, "documents": documents, "fees": fees, "removed": removed,
            "note": note, "latency_ms": int((time.perf_counter() - started) * 1000)}
