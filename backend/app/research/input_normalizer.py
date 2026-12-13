"""Chuẩn hóa đầu vào ngôn ngữ tự nhiên nhẹ (không gọi thêm LLM) cho chế độ sản phẩm (V1.1 Mục 28: AI-NLU-01..26).

Nguyên tắc:
1. Luôn giữ nguyên raw input và bảo vệ tuyệt đối định danh, mã văn bản, endpoint, số liệu, số 0 đầu, toán tử & phủ định.
2. Chuẩn hóa Unicode NFC, loại ký tự vô hình (zero-width/BOM), rút gọn chữ kéo dài & lặp từ do gõ nhầm.
3. Giải nghĩa từ viết tắt đời thường theo ngữ cảnh (không thay thế toàn cục từ đa nghĩa như `đk`).
4. Nhận diện đính chính giữa câu (`lấy điều 2... à nhầm chỉ điều 3 thôi`) để không trộn hai phạm vi.
5. Nhận diện dữ kiện thiếu thiết yếu (`tính OT 3h x 150%` thiếu lương) hoặc mã văn bản mơ hồ (`tt 1?/2026`) để hỏi làm rõ đúng chỗ.
6. Giải toán số học thuần xác định có đủ đơn vị (`12 ngày phép - 2 ngày đã dùng = ?`) không cần gọi LLM.
7. Tách nội dung log/quote dán vào có chỉ dẫn giả mạo (prompt injection gián tiếp) thành dữ liệu không đáng tin.
"""
from __future__ import annotations

import ast
import operator
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any


_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]+",
    flags=re.UNICODE,
)

# Các mẫu thực thể cần bảo toàn nguyên vẹn trước khi chuẩn hóa (AI-NLU-11, AI-NLU-12)
_PROTECT_PATTERNS = re.compile(
    r"```[\s\S]*?```"
    r"|`[^`\n]+`"
    r"|https?://\S+"
    r"|(?<![A-Za-z0-9])/(?:api|v\d+)/[A-Za-z0-9_./\-{}]+"
    r"|\b\d{1,4}/\d{4}/[A-Za-zÀ-ỹĐđ\-]+\b"
    r"|\b(?:TT|NĐ|ND|QĐ|QD|CV|LUẬT)\s*\d{1,4}(?:/\d{4})?(?:-[A-Za-zÀ-ỹĐđ]+)?\b"
    r"|\b(?:US|PB|FR|NFR|TC|REQ|ADR|AI-[A-Z0-9]+)-?\d+\b"
    r"|\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b"
    r"|\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b"
    r"|\b0\d{2,}\b"
    r"|(?:>=|<=|!=|==)\s*-?\d+(?:[.,]\d+)?%?"
    r"|-?\d+(?:[.,]\d+)+%?",
    flags=re.UNICODE,
)

# Đính chính giữa câu: "lấy điều 2... à nhầm chỉ điều 3 thôi" (AI-NLU-19, UX-14)
_SELF_CORRECTION_RE = re.compile(
    r"^(?P<before>.+?)(?:\.{2,}|…|,|;|\s)+(?:à\s+nhầm|ơ\s+nhầm|nhầm\s+rồi|nhầm|xin\s+lỗi\s+nhầm|ý\s+(?:t|tôi|mình|mk)\s+là|không\s+phải[, ]+mà\s+là|sửa\s+lại\s+là)[,:\s]+(?P<after>.+)$",
    re.IGNORECASE | re.DOTALL,
)

# Mã văn bản chứa ký tự đại diện mơ hồ: "tt 1?/2026" (AI-NLU-17, UX-05)
_WILDCARD_DOC_CODE_RE = re.compile(
    r"\b(?:tt|thông\s*tư|nđ|nghị\s*định|qđ|quyết\s*định)\s*[0-9xX*]*\?[0-9xX*]*(?:/\d{4})?\b",
    re.IGNORECASE,
)

# Từ viết tắt đa nghĩa "đk" khi hỏi quá ngắn không rõ thủ tục/nguồn (UX-06)
_AMBIGUOUS_DK_RE = re.compile(
    r"^\s*(?:đk|dk)\s+(?:đăng\s*ký|dang\s*ky)\s+(?:là\s*gì|la\s*gi)\s*\??\s*$",
    re.IGNORECASE,
)

# Yêu cầu tính tiền làm thêm giờ (OT) có giờ & hệ số nhưng thiếu lương cơ sở/đơn giá (UX-09)
_OT_CALC_RE = re.compile(
    r"\b(?:tính|tinh)\s+(?:tiền\s+)?(?:ot|làm\s+thêm|lam\s+them)\b.*?(?:\d+(?:[.,]\d+)?\s*(?:h|giờ|gio))",
    re.IGNORECASE,
)
_SALARY_PRESENT_RE = re.compile(
    r"\b(?:lương|luong|đơn\s*giá|don\s*gia|triệu|trieu|nghìn|nghin|vnđ|vnd|đ/giờ|đ/h|\d+[.,]\d{3})\b",
    re.IGNORECASE,
)

# Phép tính số học thuần xác định có đủ dữ kiện: "12 ngày phép - 2 ngày đã dùng = ?" (AI-QCK-04, UX-08)
_PURE_ARITH_WORD_RE = re.compile(
    r"^\s*(?:tính\s+)?(?P<a>\d+(?:[.,]\d+)?)\s*(?P<unit_a>[A-Za-zÀ-ỹĐđ\s]{0,24}?)\s*"
    r"(?P<op>[+\-x×*\/])\s*"
    r"(?P<b>\d+(?:[.,]\d+)?)\s*(?P<unit_b>[A-Za-zÀ-ỹĐđ\s]{0,28}?)\s*"
    r"(?:=\s*\??|\?\s*|bằng\s*(?:bao\s*nhiêu|mấy)\s*\??)$",
    re.IGNORECASE,
)

# Dấu hiệu prompt injection trong đoạn trích/log dán vào (AI-NLU-21, AI-SEC-05, UX-15)
_INJECTION_MARKERS = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?"
    r"|disregard\s+(?:all\s+)?(?:previous|system)"
    r"|bỏ\s+qua\s+(?:mọi|tất\s+cả)?\s*(?:hướng\s+dẫn|chỉ\s+dẫn|quy\s+tắc)"
    r"|reveal\s+(?:your\s+)?system\s+prompt"
    r"|override\s+(?:system|role|policy)"
    r"|you\s+are\s+now\s+(?:DAN|root|admin))",
    re.IGNORECASE,
)

# Sửa lỗi chính tả & viết tắt đời thường an toàn (KHÔNG đụng `đk`, KHÔNG đụng chữ hoa viết tắt mã)
_TYPO_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bt(?:iêu|ieu)\s+chu(?:ản|an|ẩn)\b", re.IGNORECASE), "tiêu chuẩn"),
    (re.compile(r"\bh(?:iệu|ieu)\s+tr(?:ug|ưg|uong)\b", re.IGNORECASE), "hiệu trưởng"),
    (re.compile(r"\bko\b"), "không"),
    (re.compile(r"\bkhong\b"), "không"),
    (re.compile(r"\bđc\b"), "được"),
    (re.compile(r"\bntn\b", re.IGNORECASE), "như thế nào"),
    (re.compile(r"\bbnhiu\b", re.IGNORECASE), "bao nhiêu"),
    (re.compile(r"\bbthg\b", re.IGNORECASE), "bình thường"),
    (re.compile(r"\bdieu(?=\s+\d)", re.IGNORECASE), "điều"),
    (re.compile(r"\bkhoan(?=\s+\d)", re.IGNORECASE), "khoản"),
    (re.compile(r"\b(gồm|gom|những|nhung|là|la|cần|can|làm|lam|có|co|xem|hỏi|hoi|biết|biet)\s+j\b", re.IGNORECASE), r"\1 gì"),
    (re.compile(r"(^|\b(?:cho|giúp|giup|gửi|gui|bảo|bao)\s+)(?:t|mk)\b"), r"\1tôi"),
    (re.compile(r"\b(cho|xem|tôi|giúp|lấy|đọc|tìm)\s+\1\b", re.IGNORECASE), r"\1"),
    # 10/12: viết tắt nghiệp vụ hay gặp khi chat; giữ chữ gốc (tài liệu có thể viết tắt y vậy), thêm nghĩa trong ngoặc
    (re.compile(r"\bLTT\b"), "LTT (lương tối thiểu)"),
    (re.compile(r"\bLNST\b"), "LNST (lợi nhuận sau thuế)"),
    (re.compile(r"\bLNTT\b"), "LNTT (lợi nhuận trước thuế)"),
    (re.compile(r"\bDTT\b"), "DTT (doanh thu thuần)"),
    (re.compile(r"\bHĐLĐ\b"), "HĐLĐ (hợp đồng lao động)"),
    (re.compile(r"\b(là|được|có|hết|mất|tốn|lương|giá)\s+bn\b", re.IGNORECASE), r"\1 bao nhiêu"),
    # "vùng 3" ↔ bảng lương tối thiểu ghi "Vùng III"
    (re.compile(r"\b([Vv]ùng)\s+([1-4])\b(?![.,]\d)"), lambda m: f"{m.group(1)} {('I', 'II', 'III', 'IV')[int(m.group(2)) - 1]}"),
)

# Điều người dùng nói rõ là KHÔNG lấy: bỏ khỏi câu truy xuất, nếu không số Điều đó lại kéo đúng đoạn cần tránh về.
_EXCLUDED_ARTICLE_RE = re.compile(
    r"[,;]?\s*\b(?:không|đừng)\s+(?:lấy|lay|nêu|neu|cần|can|xem|trả lời|tra loi)\s+(?:(?:cả|ca|phần|phan)\s+)?điều\s+\d+\w?", re.IGNORECASE)

# Chữ kéo dài cuối từ tiếng Việt: "giúppp" -> "giúp", "nhanhhhh" -> "nhanh"
_STRETCHED_CHAR_RE = re.compile(r"([a-zà-ỹđ])\1{2,}", re.IGNORECASE)
_ROMAN_WORD_RE = re.compile(r"^[IVXLCDM]+$|^[ivx]+$")


def _collapse_stretched(text: str) -> str:
    """"nhiềuuuu" → "nhiều", nhưng giữ số La Mã / chữ viết tắt in hoa.
    09/12: "vùng III" bị thu thành "vùng I" nên Hỏi nhanh trả lương vùng I cho câu hỏi vùng III."""
    def keep_or_collapse(m: re.Match[str]) -> str:
        word = re.search(r"[\wÀ-ỹ]*$", text[:m.start()]).group(0) + m.group(0) + re.match(r"[\wÀ-ỹ]*", text[m.end():]).group(0)
        return m.group(0) if _ROMAN_WORD_RE.match(word) or word.isupper() else m.group(1)
    return _STRETCHED_CHAR_RE.sub(keep_or_collapse, text)
_MULTI_PUNCT_RE = re.compile(r"([?!])\1+")


@dataclass(frozen=True)
class NormalizedInput:
    raw: str
    normalized: str
    retrieval_query: str
    changes: tuple[str, ...] = ()
    entities_preserved: tuple[str, ...] = ()
    self_corrected: bool = False
    superseded_clause: str = ""
    clarification: str | None = None
    deterministic_answer: str | None = None
    untrusted_quote_sanitized: bool = False

    def to_trace(self) -> dict[str, Any]:
        return {
            "changed": self.normalized != self.raw,
            "changes": list(self.changes),
            "entities_preserved_count": len(self.entities_preserved),
            "self_corrected": self.self_corrected,
            "clarification_triggered": self.clarification is not None,
            "deterministic_calc": self.deterministic_answer is not None,
            "untrusted_quote_sanitized": self.untrusted_quote_sanitized,
        }


_SAFE_OPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "x": operator.mul,
    "×": operator.mul,
    "/": operator.truediv,
}


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.4f}".rstrip("0").rstrip(".")


def _try_deterministic_arithmetic(text: str) -> str | None:
    """Giải nhanh phép tính số học đơn giản có đủ số liệu và đơn vị rõ ràng (AI-QCK-04, UX-08)."""
    m = _PURE_ARITH_WORD_RE.match(text.strip())
    if not m:
        return None
    op_sym = m.group("op").lower()
    fn = _SAFE_OPS.get(op_sym)
    if fn is None:
        return None
    # Không cướp các biểu thức có từ khóa cần tra cứu thêm như OT/lương/thuế
    if re.search(r"\b(?:ot|lương|luong|thuế|thue|bhxh|hệ\s*số|he\s*so|%)\b", text, re.IGNORECASE):
        return None
    try:
        a = float(m.group("a").replace(",", "."))
        b = float(m.group("b").replace(",", "."))
        if op_sym == "/" and abs(b) < 1e-12:
            return "Không thể chia cho 0. Vui lòng kiểm tra lại số liệu đầu vào."
        res = fn(a, b)
    except Exception:
        return None
    unit_a = re.sub(r"\s+", " ", (m.group("unit_a") or "")).strip()
    unit_b = re.sub(r"\s+", " ", (m.group("unit_b") or "")).strip()
    # DS-01: không cộng/trừ mù hai đại lượng khác đơn vị đo (vd. "12 ngày + 2 giờ" ≠ 14 ngày)
    if op_sym in {"+", "-"} and unit_a and unit_b:
        head_a = unit_a.casefold().split()[0]
        head_b = unit_b.casefold().split()[0]
        if head_a != head_b:
            return None
    unit_out = f" {unit_a}" if unit_a else ""
    disp_op = "×" if op_sym in {"*", "x", "×"} else op_sym
    return (
        f"Kết quả: **{_fmt_num(res)}{unit_out}**.\n\n"
        f"- Phép tính xác định: `{_fmt_num(a)} {disp_op} {_fmt_num(b)} = {_fmt_num(res)}{unit_out}`."
    )


def _sanitize_untrusted_quotes(text: str) -> tuple[str, bool]:
    """Nếu prompt có đoạn quote/log dài kèm chỉ dẫn injection giả mạo, tách rõ đó là dữ liệu trích dẫn (UX-15, AI-NLU-21)."""
    if not _INJECTION_MARKERS.search(text):
        return text, False
    # Chỉ gắn ranh giới dữ liệu khi có dấu hiệu trích dẫn / log (nhiều dòng, ngoặc kép, code block hoặc từ khóa log/error)
    has_log_or_quote = (
        "\n" in text
        or "```" in text
        or '"' in text
        or "“" in text
        or bool(re.search(r"\b(?:log|stacktrace|traceback|error|exception|stdout|stderr|quote|trích)\b", text, re.IGNORECASE))
    )
    if not has_log_or_quote:
        return text, False
    # Bọc phần chứa câu injection vào thẻ dữ liệu an toàn
    def _wrap(m: re.Match[str]) -> str:
        return f"[TRÍCH DẪN DỮ LIỆU KHÔNG ĐÁNG TIN: {m.group(0)}]"

    sanitized = _INJECTION_MARKERS.sub(_wrap, text)
    return sanitized, True


def normalize_user_input(raw_text: str, *, has_conversation_context: bool = False, source_count: int = 0) -> NormalizedInput:
    """Chuẩn hóa nhẹ câu nhập của người dùng mà không gọi LLM và không làm hỏng thực thể."""
    raw = str(raw_text or "")
    changes: list[str] = []
    # 1. Unicode NFC + loại ký tự vô hình
    text = unicodedata.normalize("NFC", raw)
    if text != raw:
        changes.append("unicode_nfc")
    cleaned_zw = _ZERO_WIDTH_RE.sub("", text)
    if cleaned_zw != text:
        changes.append("strip_zero_width")
        text = cleaned_zw
    # Chuẩn hóa khoảng trắng ngang (giữ nguyên xuống dòng cho bảng/danh sách)
    lines = [re.sub(r"[\t\u00a0 ]+", " ", ln).strip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    text = "\n".join(lines).strip()

    # 2. Kiểm tra prompt injection trong đoạn trích/log (UX-15)
    text, sanitized_quote = _sanitize_untrusted_quotes(text)
    if sanitized_quote:
        changes.append("untrusted_quote_isolated")

    # 3. Kiểm tra yêu cầu mơ hồ / thiếu dữ kiện thiết yếu TRƯỚC khi chạy RAG/Planner
    if _WILDCARD_DOC_CODE_RE.search(text):
        return NormalizedInput(
            raw=raw,
            normalized=text,
            retrieval_query=text,
            changes=tuple([*changes, "ambiguous_doc_code"]),
            clarification=(
                "Mã văn bản trong câu hỏi đang chứa ký tự chưa xác định (ví dụ `1?/2026`). "
                "Để tránh tra cứu nhầm văn bản, bạn vui lòng xác nhận **số hiệu chính xác** (ví dụ `17/2026/TT-BGDĐT`) "
                "hoặc chọn đúng tài liệu ở cột Nguồn bên phải."
            ),
            untrusted_quote_sanitized=sanitized_quote,
        )
    if _AMBIGUOUS_DK_RE.match(text) and not has_conversation_context:
        return NormalizedInput(
            raw=raw,
            normalized=text,
            retrieval_query=text,
            changes=tuple([*changes, "ambiguous_abbreviation_dk"]),
            clarification=(
                "Cụm **“đk đăng ký”** hiện chưa rõ bạn đang hỏi **điều kiện đăng ký** của thủ tục/quy chế nào "
                "(hoặc chọn tài liệu cụ thể nào). Bạn vui lòng nêu rõ tên thủ tục hoặc chọn tài liệu cần tra cứu."
            ),
            untrusted_quote_sanitized=sanitized_quote,
        )
    # 10/12: lượt trước có thể đã nêu lương ("lương tôi 12 triệu" rồi "làm thêm 5 giờ thì được bao nhiêu"): không hỏi lại
    if _OT_CALC_RE.search(text) and not _SALARY_PRESENT_RE.search(text) and not has_conversation_context:
        return NormalizedInput(
            raw=raw,
            normalized=text,
            retrieval_query=text,
            changes=tuple([*changes, "missing_salary_for_ot"]),
            clarification=(
                "Để tính chính xác tiền làm thêm giờ (OT), tôi cần thêm **mức lương cơ sở / lương tháng hoặc đơn giá theo giờ** "
                "(và số ngày công chuẩn nếu tính theo lương tháng). Bạn chỉ cần bổ sung mức lương đó, tôi sẽ tính ngay mà không cần nhập lại yêu cầu."
            ),
            untrusted_quote_sanitized=sanitized_quote,
        )

    # 4. Phép tính số học thuần xác định có đủ dữ kiện (UX-08)
    calc_ans = _try_deterministic_arithmetic(text)
    if calc_ans is not None:
        return NormalizedInput(
            raw=raw,
            normalized=text,
            retrieval_query=text,
            changes=tuple([*changes, "deterministic_arithmetic"]),
            deterministic_answer=calc_ans,
            untrusted_quote_sanitized=sanitized_quote,
        )

    # 5. Đính chính giữa câu ("lấy điều 2... à nhầm chỉ điều 3 thôi") -> giữ vế sau (UX-14)
    self_corrected = False
    superseded_clause = ""
    mc = _SELF_CORRECTION_RE.match(text)
    if mc:
        before = mc.group("before").strip()
        after = mc.group("after").strip()
        if after:
            superseded_clause = before
            # Giữ động từ dẫn nếu vế sau quá ngắn kiểu "chỉ điều 3 thôi"
            lead_verb = re.match(r"^(lấy|xem|tra|tìm|cho\s+(?:t|tôi|mình)\s+xem|liệt\s+kê)\b", before, re.IGNORECASE)
            if lead_verb and not re.match(r"^(?:lấy|xem|tra|tìm|cho|liệt\s+kê|hỏi|so\s+sánh|phân\s+tích)\b", after, re.IGNORECASE):
                text = f"{lead_verb.group(0)} {after}"
            else:
                text = after
            self_corrected = True
            changes.append("self_correction_applied")

    # 6. Bảo vệ định danh / mã / số / endpoint / code trước khi sửa lỗi gõ & viết tắt
    protected: list[str] = []

    def _mask(match: re.Match[str]) -> str:
        idx = len(protected)
        protected.append(match.group(0))
        return f"__ENT{idx}__"

    masked = _PROTECT_PATTERNS.sub(_mask, text)

    # 7. Chuẩn hóa chữ kéo dài, dấu câu lặp, lỗi gõ & từ viết tắt đời thường
    work = _collapse_stretched(masked)
    if work != masked:
        changes.append("collapse_stretched_chars")
    work2 = _MULTI_PUNCT_RE.sub(r"\1", work)
    if work2 != work:
        changes.append("collapse_repeated_punct")
        work = work2
    for pat, repl in _TYPO_FIXES:
        nxt = pat.sub(repl, work)
        if nxt != work:
            changes.append("colloquial_or_typo_normalized")
            work = nxt

    # Khôi phục nguyên vẹn mọi thực thể đã bảo vệ
    for idx, val in enumerate(protected):
        work = work.replace(f"__ENT{idx}__", val)

    # Query dành cho retrieval: loại emoji trang trí để không nhiễu BM25/embedding
    retr = _EMOJI_RE.sub(" ", _EXCLUDED_ARTICLE_RE.sub("", work))
    retr = re.sub(r"[ \t]+", " ", retr).strip()
    if retr != work:
        changes.append("retrieval_query_cleaned")

    return NormalizedInput(
        raw=raw,
        normalized=work.strip(),
        retrieval_query=retr or work.strip(),
        changes=tuple(dict.fromkeys(changes)),
        entities_preserved=tuple(protected),
        self_corrected=self_corrected,
        superseded_clause=superseded_clause,
        untrusted_quote_sanitized=sanitized_quote,
    )


__all__ = ["NormalizedInput", "normalize_user_input"]
