from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Mapping

# Thẻ kết quả kỹ năng lưu trong tin nhắn (ô chat sản phẩm): dữ liệu thẻ không đưa vào ngữ cảnh mô hình.
SKILL_CARD_MARK = re.compile(r"<!--skill-card:.*?-->", re.S)


DEFAULT_MAX_MESSAGES = 6
DEFAULT_MAX_CHARS = 6_000
DEFAULT_MAX_HISTORY_TOKENS = 1_500

# Mẫu nhận diện ràng buộc hội thoại bền vững (AI-STM-05, MEM-T04)
_CONSTRAINT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sources_only", re.compile(r"\b(?:chỉ\s+dùng\s+nguồn|chỉ\s+dựa\s+vào\s+tài\s+liệu|only\s+use\s+sources?|strictly\s+from\s+documents?)\b", re.IGNORECASE)),
    ("format_table", re.compile(r"\b(?:trả\s+(?:dạng\s+)?bảng|lập\s+bảng|dạng\s+bảng|in\s+a\s+table|as\s+a\s+table)\b", re.IGNORECASE)),
    ("format_bullets", re.compile(r"\b(?:gạch\s+đầu\s+dòng|bullet\s+points?|dạng\s+checklist)\b", re.IGNORECASE)),
    ("concise", re.compile(r"\b(?:trả\s+lời\s+ngắn\s+gọn|ngắn\s+hơn|tóm\s+gọn|briefly|concise)\b", re.IGNORECASE)),
    ("lang_en", re.compile(r"\b(?:trả\s+lời\s+tiếng\s+anh|bằng\s+tiếng\s+anh|in\s+english)\b", re.IGNORECASE)),
    ("lang_vi", re.compile(r"\b(?:trả\s+lời\s+tiếng\s+việt|bằng\s+tiếng\s+việt|in\s+vietnamese)\b", re.IGNORECASE)),
)
_CANCEL_PREV_MSG_RE = re.compile(
    r"\b(?:gửi\s+nhầm|bỏ\s+qua\s+(?:cái|tin(?:\s+nhắn)?|phần)\s+(?:đó|trên|vừa\s+(?:rồi|gửi)|trước)|"
    r"nhầm\s+rồi\s*[,;.]?\s*bỏ\s+qua|quên\s+mất\s+chuyện\s+này|ignore\s+that|sent\s+by\s+mistake)\b",
    re.IGNORECASE,
)
# Trích xuất dữ kiện có số/giá trị do người dùng cung cấp hoặc đính chính (MEM-T02, AI-CNV-06, AI-STM-11)
_USER_FACT_RE = re.compile(
    r"(?:(?:hồ\s*sơ|ứng\s*viên|nhân\s*viên|mã|dự\s*án)\s+(?P<subj>[A-Za-zÀ-ỹĐđ0-9_\-]{1,24})\s+(?:có|là|=|:)\s*(?P<val>\d+(?:[.,]\d+)*\s*[A-Za-zÀ-ỹĐđ%/]{0,20}))"
    r"|(?:(?P<key>thâm\s*niên|kinh\s*nghiệm|số\s+năm\s+giảng\s+dạy|số\s+ngày\s+phép|lương\s+cơ\s+(?:sở|bản)|ngân\s+sách|doanh\s+thu)\s*(?:dự\s+án(?:\s+[A-Z][A-Z0-9-]+)?\s+)?(?:của\s+(?P<owner>\S+(?:\s+\S+){0,2}?)\s*)?(?:là|=|:|có|lên|thành|xuống|còn)?\s*(?P<kval>\d+(?:[.,]\d+)*\s*[A-Za-zÀ-ỹĐđ%/]{0,20}))",
    re.IGNORECASE,
)
_NOT_PERSON = {"Công", "Nghị", "Thông", "Luật", "Quyết", "Điều", "Bộ", "Tập", "Ngân", "Nhà", "Ban", "Hội", "Chính", "Văn", "Quy"}
_QUESTION_RE = re.compile(r"\?\s*$|\b(?:bao\s+nhiêu|mấy|là\s+gì|đúng\s+không|phải\s+không|có\s+không|how\s+(?:much|many)|what)\b", re.IGNORECASE)
_CORRECTION_VAL_RE = re.compile(
    r"(?:sửa\s+(?:lại\s+)?thành|đổi\s+(?:lại\s+)?thành|thực\s+tế\s+là|đính\s+chính\s*(?:là|thành)?|cập\s+nhật\s+thành)\s*(?P<val>\d+(?:[.,]\d+)?(?:\s*[A-Za-zÀ-ỹĐđ%]{0,20})?)",
    re.IGNORECASE,
)
_ENTITY_CODE_RE = re.compile(
    r"\b(?:\d{1,4}/\d{4}/[A-Za-zÀ-ỹĐđ\-]+|TT\s*\d{1,3}(?:/\d{4})?|Điều\s+\d+|US\d+|PB\d+|FR-?\d+|NFR-?\d+|NV-?\d+|HS-?\d+)\b",
    re.IGNORECASE,
)


def _est_tokens(text: str) -> int:
    t = (text or "").strip()
    return max(1, (len(t) + 2) // 3) if t else 0


@dataclass(frozen=True)
class ConversationState:
    """Trạng thái cấu trúc ngắn hạn của một cuộc trò chuyện (AI-STM-01, AI-STM-05, AI-STM-06)."""

    active_constraints: tuple[str, ...] = ()
    active_entities: tuple[str, ...] = ()
    facts: tuple[dict[str, Any], ...] = ()
    ignored_message_ids: tuple[str, ...] = ()
    rolling_summary: str = ""
    summary_covers_messages: int = 0
    summary_method: str = "none"
    total_messages: int = 0

    def to_trace(self) -> dict[str, Any]:
        return {
            "active_constraints": list(self.active_constraints),
            "active_entities": list(self.active_entities),
            "fact_count": len(self.facts),
            "ignored_count": len(self.ignored_message_ids),
            "has_rolling_summary": bool(self.rolling_summary),
            "summary_covers_messages": self.summary_covers_messages,
            "summary_method": self.summary_method,
            "total_messages": self.total_messages,
        }

    def render_brief(self, max_chars: int = 900) -> str:
        parts: list[str] = []
        if self.active_constraints:
            labels = {
                "sources_only": "chỉ dùng tài liệu nguồn (không bịa kiến thức ngoài)",
                "format_table": "ưu tiên trình bày dạng bảng",
                "format_bullets": "ưu tiên trình bày dạng gạch đầu dòng/checklist",
                "concise": "trả lời ngắn gọn",
                "lang_en": "trả lời bằng tiếng Anh",
                "lang_vi": "trả lời bằng tiếng Việt",
            }
            parts.append("Ràng buộc hội thoại đang hiệu lực: " + "; ".join(labels.get(c, c) for c in self.active_constraints))
        if self.facts:
            fact_bits = []
            for f in self.facts[-8:]:
                sup = f" (đã thay thế giá trị cũ: {', '.join(f['superseded'])})" if f.get("superseded") else ""
                fact_bits.append(f"{f['key']} = {f['value']}{sup} [nguồn: user msg {f['message_id']}]")
            parts.append("Dữ kiện người dùng đã nêu/đính chính: " + "; ".join(fact_bits))
        if self.rolling_summary:
            parts.append(f"Tóm tắt các lượt trước ({self.summary_covers_messages} tin nhắn cũ): {self.rolling_summary}")
        joined = "\n".join(parts).strip()
        return joined[:max_chars].rstrip() if len(joined) > max_chars else joined


@dataclass(frozen=True)
class ConversationContext:
    """Bounded same-conversation history, never corpus evidence."""

    text: str = ""
    message_ids: tuple[str, ...] = ()
    truncated: bool = False
    last_user_request: str = ""
    last_assistant_answer: str = ""
    recent_user_requests: tuple[str, ...] = ()
    state: ConversationState = field(default_factory=ConversationState)
    recalled_turns: tuple[dict[str, Any], ...] = ()
    last_run_id: str = ""  # 10/12: lượt chạy của câu trả lời gần nhất (ý định "lấy ở trang nào")
    last_citations: tuple[dict[str, Any], ...] | None = None  # main.py nạp khi câu hỏi hỏi nguồn; None = chưa nạp

    def to_trace(self) -> dict[str, Any]:
        return {
            "message_ids": list(self.message_ids),
            "message_count": len(self.message_ids),
            "chars": len(self.text),
            "estimated_tokens": _est_tokens(self.text),
            "truncated": self.truncated,
            "source": "conversation_history",
            "is_rag_evidence": False,
            "state": self.state.to_trace(),
            "recalled_message_ids": [r["message_id"] for r in self.recalled_turns],
        }

    def recent_turns_snippet(self, max_chars: int = 1200, *, drop_assistant: bool = False) -> str:
        """Lấy phần đuôi gọn của lịch sử hội thoại + trạng thái cấu trúc/lượt xa liên quan (không phải bằng chứng).
        drop_assistant (10/12): bỏ TRỌN câu trả lời cũ nhiều dòng (trước đây chỉ lọc được dòng đầu có nhãn [ASSISTANT])."""
        blocks: list[str] = []
        brief = self.state.render_brief(max_chars=max(250, max_chars // 3))
        if brief:
            blocks.append(brief)
        if self.recalled_turns:
            rec_lines = [f"[Lượt cũ msg={r['message_id']} ({r['role']})]: {r['excerpt']}" for r in self.recalled_turns
                         if not (drop_assistant and str(r.get("role") or "").upper() == "ASSISTANT")]
            if rec_lines:
                blocks.append("\n".join(rec_lines))
        txt = (self.text or "").strip()
        if drop_assistant and txt:
            turns = re.split(r"(?m)^(?=\[(?:USER|ASSISTANT)\] )", txt)
            txt = "\n".join(t.strip() for t in turns if t.startswith("[USER] ")).strip()
        if txt:
            tail_budget = max(300, max_chars - sum(len(b) for b in blocks))
            blocks.append(txt[-tail_budget:].lstrip() if len(txt) > tail_budget else txt)
        out = "\n\n".join(b for b in blocks if b).strip()
        return out[:max_chars].rstrip() if len(out) > max_chars else out


def _extract_state(
    eligible: list[Mapping[str, Any]],
    *,
    active_window_count: int,
) -> ConversationState:
    """Trích xuất trạng thái cấu trúc và tóm tắt cuốn chiếu xác định (0 LLM call) từ lịch sử gốc (AI-STM-05..11)."""
    if not eligible:
        return ConversationState()
    ignored_ids: set[str] = set()
    constraints_order: list[str] = []
    entities_order: list[str] = []
    facts_map: dict[str, dict[str, Any]] = {}
    last_fact_key: str | None = None

    # Bước 1: đánh dấu tin nhắn bị hủy bởi "gửi nhầm, bỏ qua cái đó" (MEM-T09, AI-CNV-20)
    prev_user_id: str | None = None
    for item in eligible:
        mid = str(item.get("message_id") or "")
        role = str(item.get("role") or "").upper()
        content = SKILL_CARD_MARK.sub("", str(item.get("content") or "")).strip()
        if role == "USER":
            if _CANCEL_PREV_MSG_RE.search(content) and prev_user_id:
                ignored_ids.add(prev_user_id)
                ignored_ids.add(mid)
            else:
                prev_user_id = mid

    # Bước 2: quét tuần tự từ cũ -> mới trên các tin nhắn hợp lệ
    older_user_topics: list[str] = []
    older_cutoff = max(0, len(eligible) - active_window_count)
    for idx, item in enumerate(eligible):
        mid = str(item.get("message_id") or "")
        if mid in ignored_ids:
            continue
        role = str(item.get("role") or "").upper()
        content = SKILL_CARD_MARK.sub("", str(item.get("content") or "")).strip()
        if role != "USER":
            continue
        # Ràng buộc bền vững
        for cname, pat in _CONSTRAINT_PATTERNS:
            if pat.search(content):
                # Xử lý đảo ngôn ngữ/định dạng mới nhất
                if cname == "lang_en" and "lang_vi" in constraints_order:
                    constraints_order.remove("lang_vi")
                elif cname == "lang_vi" and "lang_en" in constraints_order:
                    constraints_order.remove("lang_en")
                if cname not in constraints_order:
                    constraints_order.append(cname)
        if re.search(r"\b(?:không\s+bảng|bỏ\s+bảng|no\s+table)\b", content, re.IGNORECASE) and "format_table" in constraints_order:
            constraints_order.remove("format_table")
        # Thực thể / mã văn bản
        for em in _ENTITY_CODE_RE.finditer(content):
            tok = re.sub(r"\s+", " ", em.group(0)).strip()
            if tok not in entities_order:
                entities_order.append(tok)
        # Dữ kiện số / đính chính (superseded)
        matched_fact = False
        # 10/12: vế HỎI ("doanh thu FPT năm 2025 là bao nhiêu?") không phải dữ kiện người dùng cung cấp; vế kể
        # ("lương cơ bản của tôi là 12 triệu, làm thêm 5 giờ được bao nhiêu?") vẫn là dữ kiện
        stated = [cl for cl in re.split(r"(?<=[,.;?!])\s+|\n", content) if not _QUESTION_RE.search(cl)]
        # 10/12 (R2 Q084): "Dự án của Bình có …, ngân sách 720 triệu" là dữ kiện của Bình, không ghi đè ngân sách của người dùng
        msg_owner = next((m.group(1) for m in re.finditer(r"\bcủa\s+([A-ZĐ][a-zà-ỹđ]+)\b", content)
                          if m.group(1) not in _NOT_PERSON), "")
        for fm in (m for cl in stated for m in _USER_FACT_RE.finditer(cl)):
            matched_fact = True
            key = (fm.group("subj") or fm.group("key") or "").strip().lower()
            owner = (fm.group("owner") or "").strip() if fm.group("key") else ""
            owner = owner or (msg_owner if fm.group("key") else "")
            if owner and owner.lower() not in {"tôi", "mình", "em", "anh", "chị", "bạn"}:
                # khóa gồm chủ thể: doanh thu của công ty A không ghi đè doanh thu của công ty B
                key = f"{key} của {owner.lower()}"
            val = (fm.group("val") or fm.group("kval") or "").strip()
            if re.fullmatch(r"(?:19|20)\d{2}", val):
                continue  # "doanh thu 2025": năm, không phải giá trị
            if key and val:
                prev_f = facts_map.get(key)
                superseded = list(prev_f["superseded"]) if prev_f else []
                if prev_f and prev_f["value"] != val and prev_f["value"] not in superseded:
                    superseded.append(prev_f["value"])
                facts_map[key] = {
                    "key": key,
                    "value": val,
                    "message_id": mid,
                    "source": "user_provided",
                    "superseded": superseded,
                }
                last_fact_key = key
        if not matched_fact and last_fact_key:
            cm = _CORRECTION_VAL_RE.search(content)
            if cm:
                new_val = cm.group("val").strip()
                prev_f = facts_map[last_fact_key]
                superseded = list(prev_f["superseded"])
                if prev_f["value"] != new_val and prev_f["value"] not in superseded:
                    superseded.append(prev_f["value"])
                facts_map[last_fact_key] = {
                    "key": last_fact_key,
                    "value": new_val,
                    "message_id": mid,
                    "source": "user_corrected",
                    "superseded": superseded,
                }
        # Tóm tắt cuốn chiếu cho phần tin nhắn ngoài cửa sổ hoạt động (AI-STM-07..10)
        if idx < older_cutoff:
            compact = re.sub(r"\s+", " ", content).strip()
            if compact:
                older_user_topics.append(f"[{mid}] {compact[:90]}")

    rolling_summary = ""
    summary_method = "none"
    if older_cutoff > 0 and older_user_topics:
        # Giữ mốc đầu, giữa và gần cuối để không rơi dữ kiện xa trong hội thoại 30-100+ lượt
        if len(older_user_topics) <= 8:
            picked_topics = older_user_topics
        else:
            mid_i = len(older_user_topics) // 2
            picked_topics = [
                *older_user_topics[:3],
                older_user_topics[mid_i - 1],
                older_user_topics[mid_i],
                *older_user_topics[-3:],
            ]
        rolling_summary = " | ".join(picked_topics)[:900]
        summary_method = "deterministic_structured_v1"

    return ConversationState(
        active_constraints=tuple(constraints_order),
        active_entities=tuple(entities_order[-12:]),
        facts=tuple(facts_map.values()),
        ignored_message_ids=tuple(sorted(ignored_ids)),
        rolling_summary=rolling_summary,
        summary_covers_messages=older_cutoff if rolling_summary else 0,
        summary_method=summary_method,
        total_messages=len(eligible),
    )


def recall_distant_turns(
    conversation: Mapping[str, Any] | None,
    query: str,
    *,
    exclude_ids: set[str] | None = None,
    ignored_ids: set[str] | None = None,
    max_hits: int = 3,
    max_chars: int = 900,
) -> tuple[dict[str, Any], ...]:
    """Truy xuất lexical các lượt hội thoại xa trong CÙNG cuộc trò chuyện đã được cấp quyền (AI-STM-12, MEM-T05)."""
    if not isinstance(conversation, Mapping) or not (query or "").strip():
        return ()
    rows = conversation.get("messages")
    if not isinstance(rows, list):
        return ()
    excl = exclude_ids or set()
    ign = ignored_ids or set()
    q_tokens = [t for t in re.findall(r"[a-z0-9_-]{2,}", _fold(query)) if t not in {_fold(w) for w in _FILLER}]
    if not q_tokens:
        return ()
    q_set = set(q_tokens)
    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, item in enumerate(rows):
        if not isinstance(item, Mapping):
            continue
        mid = str(item.get("message_id") or "")
        if mid in excl or mid in ign:
            continue
        role = str(item.get("role") or "").upper()
        if role not in {"USER", "ASSISTANT"}:
            continue
        content = SKILL_CARD_MARK.sub("", str(item.get("content") or "")).strip()
        if not content:
            continue
        toks = set(re.findall(r"[a-z0-9_-]{2,}", _fold(content)))
        overlap = q_set & toks
        if not overlap:
            continue
        # Ưu tiên khớp chính xác số/mã và ưu tiên tin nhắn của USER (tránh coi câu trả lời AI là nguồn sự thật)
        num_bonus = sum(1.5 for t in overlap if any(ch.isdigit() for ch in t))
        role_bonus = 0.5 if role == "USER" else 0.0
        score = len(overlap) + num_bonus + role_bonus
        scored.append((score, idx, {"message_id": mid, "role": role, "excerpt": content[:260]}))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    hits: list[dict[str, Any]] = []
    used = 0
    for _, _, row in scored[:max_hits]:
        if used + len(row["excerpt"]) > max_chars:
            break
        hits.append(row)
        used += len(row["excerpt"])
    return tuple(hits)


def build_conversation_context(
    conversation: Mapping[str, Any] | None,
    *,
    current_message_id: str | None = None,
    max_messages: int = DEFAULT_MAX_MESSAGES,
    max_chars: int = DEFAULT_MAX_CHARS,
    max_tokens: int = DEFAULT_MAX_HISTORY_TOKENS,
    query: str | None = None,
) -> ConversationContext:
    """Render only recent messages from one already-authorized conversation, plus bounded structured state."""

    if not isinstance(conversation, Mapping):
        return ConversationContext()
    rows = conversation.get("messages")
    if not isinstance(rows, list):
        return ConversationContext()
    message_limit = max(0, int(max_messages))
    char_limit = max(0, int(max_chars))
    token_limit = max(0, int(max_tokens))
    eligible = [
        item
        for item in rows
        if isinstance(item, Mapping)
        and str(item.get("message_id") or "") != str(current_message_id or "")
        and str(item.get("role") or "").upper() in {"USER", "ASSISTANT"}
        and isinstance(item.get("content"), str)
        and item.get("content", "").strip()
    ]
    state = _extract_state(eligible, active_window_count=message_limit)
    ignored_set = set(state.ignored_message_ids)
    active_eligible = [item for item in eligible if str(item.get("message_id") or "") not in ignored_set]
    selected = active_eligible[-message_limit:] if message_limit else []
    truncated = len(selected) < len(active_eligible)
    rendered_reversed: list[str] = []
    kept_ids_reversed: list[str] = []
    used = 0
    used_tokens = 0
    last_user_request = ""
    last_assistant_answer = ""
    user_requests_reversed: list[str] = []
    for item in reversed(selected):
        role = str(item.get("role") or "").upper()
        content = SKILL_CARD_MARK.sub("", str(item.get("content") or "")).strip()  # thẻ kỹ năng: chỉ giữ dòng tóm tắt
        if role == "ASSISTANT" and not last_assistant_answer and content:
            last_assistant_answer = content[:2400]
        line = f"[{role}] {content}"
        remaining = char_limit - used
        if remaining <= 0 or (token_limit and used_tokens >= token_limit):
            truncated = True
            break
        if len(line) > remaining:
            line = line[:remaining].rstrip()
            truncated = True
        if not line:
            truncated = True
            break
        line_tokens = _est_tokens(line)
        if token_limit and used_tokens + line_tokens > token_limit and rendered_reversed:
            truncated = True
            break
        rendered_reversed.append(line)
        kept_ids_reversed.append(str(item.get("message_id")))
        if role == "USER":
            u_text = line[len("[USER] "):]
            if not last_user_request:
                last_user_request = u_text
            if len(user_requests_reversed) < 3:
                user_requests_reversed.append(u_text)
        used += len(line)
        used_tokens += line_tokens
        if used >= char_limit:
            if len(rendered_reversed) < len(selected):
                truncated = True
            break
    rendered = "\n".join(reversed(rendered_reversed))
    if len(rendered) > char_limit:
        rendered = rendered[:char_limit].rstrip()
        truncated = True
    kept_ids = tuple(reversed(kept_ids_reversed))
    recalled = (
        recall_distant_turns(
            conversation,
            query,
            exclude_ids=set(kept_ids) | ({str(current_message_id)} if current_message_id else set()),
            ignored_ids=ignored_set,
        )
        if (query and truncated)
        else ()
    )
    return ConversationContext(
        text=rendered,
        message_ids=kept_ids,
        truncated=truncated,
        last_user_request=last_user_request,
        last_assistant_answer=last_assistant_answer,
        recent_user_requests=tuple(reversed(user_requests_reversed)),
        state=state,
        recalled_turns=recalled,
        last_run_id=next((str(m.get("run_id")) for m in reversed(active_eligible)
                          if str(m.get("role") or "").upper() == "ASSISTANT" and m.get("run_id")), ""),
    )


# Câu hỏi tiếp nối ngắn ("Làm sao cho an toàn?", "Còn hoàn tiền thì sao?") thường không nhắc lại chủ đề.
# V9: tách tín hiệu nối tiếp mạnh ở đầu câu/cuối vế ngắn khỏi đại từ mơ hồ ("đó", "nó", "còn") vốn hay dùng nội câu.
_STRONG_FOLLOW = re.compile(
    r"(?:^\s*(?:thế còn|vậy còn|còn\b|vậy thì|thế thì|chi tiết hơn|cụ thể hơn|nói rõ hơn|giải thích thêm|what about|how about|"
    r"tiếp đi|làm tiếp|xét lại|tính lại|kiểm tra lại|sửa thành|đổi thành|"
    r"dựa (?:vào|trên)\s+(?:hai|ba|các|những)?\s*(?:con số|kết quả|thông tin|nội dung|ý)\s+(?:vừa rồi|ở trên|trên|đó|này)|"
    r"từ\s+(?:hai|ba|các|những)?\s*(?:con số|kết quả|thông tin)\s+(?:vừa rồi|ở trên|trên)|"
    r"based on\s+(?:the\s+)?(?:above|previous|those|these))"
    r"|\b(?:thì sao|ở trên|nói trên|trước đó|vừa rồi|vừa nêu|vừa tính|câu trên|ý trên|lúc nãy|con số vừa rồi|kết quả vừa rồi|khác nhau gì)\b)",
    re.IGNORECASE,
)
_WEAK_FOLLOW = re.compile(
    r"\b(nó|đó|đấy|kia|như vậy|như thế|tiếp theo|ví dụ|bản kia|file trên|it|its|they|them|that|this|those)\b",
    re.IGNORECASE,
)
_INTRA_SENTENCE_REF = re.compile(
    r"\btrong\s+(tháng|năm|quý|tuần|ngày|trường hợp|giai đoạn)\b.{1,180}\b(?:trong\s+)?\1\s+đó\b",
    re.IGNORECASE | re.DOTALL,
)
_FILLER = set("""gì nào sao làm thế bao nhiêu ai đâu hãy giúp tôi bạn ở là những cách có được không thì khi như cái các và của
cho với trong về từ theo nếu này đó kia một mình nó vậy còn nữa thêm cần phải nên muốn biết hơn rõ cụ thể chi tiết ví dụ
the what how why when which who is are do does a an of to in for on and or it this that""".split())


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in text if unicodedata.category(c) != "Mn").replace("đ", "d")


_STANDALONE_DEF_RE = re.compile(
    r"^\s*(?:thế\s+còn|vậy\s+còn|còn)\s+(?P<subj>.{2,65}?)\s+(?:là\s+gì|nghĩa\s+là\s+gì|dùng\s+để\s+làm\s+gì|ở\s+đâu|nằm\s+ở\s+đâu)\s*\??\s*$",
    re.IGNORECASE,
)


def resolve_follow_up(query: str, context: ConversationContext) -> str | None:
    """Câu hỏi trước mà câu này đang hỏi tiếp, hoặc None nếu câu này tự đủ nghĩa.

    Coi là hỏi tiếp khi câu rất ngắn (<= 2 từ nội dung), hoặc có cụm nối tiếp mạnh ("Còn ... thì sao?", "chi tiết hơn",
    "ở trên") trên câu ngắn/trung bình, hoặc đại từ chỉ trỏ trên câu ngắn thiếu chủ ngữ. Không nhận nhầm câu độc lập dài,
    câu định nghĩa chủ đề mới độc lập ("Thế còn game lol là gì"), hoặc đại từ nội câu ("trong tháng ... trong tháng đó").
    Lịch sử chỉ dùng để hiểu ý, không bao giờ là bằng chứng.
    """
    previous = (context.last_user_request or "").strip()
    stripped = query.strip()
    if not previous or _fold(previous) == _fold(stripped):
        return None
    filler = {_fold(w) for w in _FILLER}
    # Không nối câu định nghĩa khái niệm mới độc lập ("Thế còn game lol là gì") vào câu trước ("Git Hub là gì")
    m_def = _STANDALONE_DEF_RE.match(stripped)
    if m_def:
        subj_toks = {w for w in re.findall(r"\w+", _fold(m_def.group("subj"))) if w not in filler and len(w) >= 2}
        prev_toks = {w for w in re.findall(r"\w+", _fold(previous)) if w not in filler and len(w) >= 2}
        if subj_toks and not (subj_toks & prev_toks):
            return None
    content = [w for w in re.findall(r"\w+", _fold(stripped)) if w not in filler and not w.isdigit()]
    # Khi hội thoại có >= 2 lượt trước (lượt 3 có thể chính là câu nối tiếp của lượt 1-2), gộp các câu hỏi gần đây làm chủ đề
    previous_chain = " | ".join(r for r in context.recent_user_requests[-3:] if r.strip()) or previous
    if len(content) <= 2:
        # câu trước cũng là câu nối tiếp ("Còn ngày nghỉ hằng tuần thì sao?") thì một mình nó không mang chủ đề
        return previous_chain if _STRONG_FOLLOW.search(previous) else previous
    # Câu tự đủ nghĩa dài (> 110 ký tự hoặc >= 11 từ nội dung): chỉ nối tiếp khi mở đầu bằng tín hiệu nối tiếp
    # HOẶC nhắc rõ ràng 'vừa rồi / ở trên / kết quả trên / based on the above' trong <= 220 ký tự
    starts_follow = bool(re.match(
        r"^\s*(?:thế còn|vậy còn|còn\b|vậy thì|thế thì|chi tiết hơn|cụ thể hơn|what about|how about|"
        r"tiếp đi|làm tiếp|xét lại|tính lại|"
        r"dựa (?:vào|trên)\s+(?:hai|ba|các|những)?\s*(?:con số|kết quả|thông tin|nội dung|ý)\s+(?:vừa rồi|ở trên|trên|đó|này)|"
        r"từ\s+(?:hai|ba|các|những)?\s*(?:con số|kết quả)\s+(?:vừa rồi|ở trên|trên)|"
        r"based on\s+(?:the\s+)?(?:above|previous|those|these))",
        stripped,
        re.IGNORECASE,
    ))
    explicit_ref_phrase = bool(re.search(
        r"\b(?:hai con số vừa rồi|các con số vừa rồi|con số vừa rồi|kết quả vừa rồi|số liệu vừa rồi|thông tin vừa rồi|"
        r"kết quả ở trên|số liệu ở trên|hồ sơ lúc nãy|two numbers above|numbers above|previous results)\b",
        stripped,
        re.IGNORECASE,
    ))
    if len(content) >= 11 or len(stripped) > 110:
        if (starts_follow or explicit_ref_phrase) and len(stripped) <= 220:
            return previous_chain
        return None
    if _STRONG_FOLLOW.search(stripped):
        return previous_chain
    cleaned_for_weak = _INTRA_SENTENCE_REF.sub(" ", stripped)
    if len(content) <= 6 and len(stripped) <= 85 and _WEAK_FOLLOW.search(cleaned_for_weak):
        return previous_chain
    return None


__all__ = [
    "ConversationContext",
    "ConversationState",
    "DEFAULT_MAX_CHARS",
    "DEFAULT_MAX_HISTORY_TOKENS",
    "DEFAULT_MAX_MESSAGES",
    "build_conversation_context",
    "recall_distant_turns",
    "resolve_follow_up",
]
