from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable


_INTENT_RESPONSES = {
    "greeting": {
        "hi",
        "hello",
        "xin chao",
        "chao",
        "chao ban",
        "chao tro ly",
        "alo",
    },
    "thanks": {"thanks", "thank you", "cam on", "cam on ban"},
    "identity": {
        "ban la ai",
        "xin chao ban la ai",
        "chao ban ban la ai",
        "ban la gi",
        "gioi thieu ve ban",
        "xin chao ban la ai va giup duoc gi",
        "chao ban ban la ai va giup duoc gi",
        "ban la ai va giup duoc gi",
        "ban la ai va lam duoc gi",
    },
    "capabilities": {
        "ban lam duoc gi",
        "toi co the hoi gi",
        "ban giup duoc gi",
        "ban co the giup gi",
        "he thong nay lam duoc gi",
    },
}

_RESPONSES = {
    "greeting": (
        "Chào bạn! Tôi là trợ lý tài liệu OrchestrIQ Studio. Bạn có thể tải tài liệu vào "
        "kho tri thức và đặt câu hỏi hoặc yêu cầu phân tích, đối chiếu, tra cứu quy định có trích dẫn nguồn."
    ),
    "thanks": "Rất vui được hỗ trợ. Bạn có thể tiếp tục đặt câu hỏi về các tài liệu đã tải lên.",
    "identity": (
        "Tôi là trợ lý tài liệu OrchestrIQ Studio. Tôi trả lời câu hỏi dựa trên tài liệu bạn cung cấp "
        "kèm trích dẫn nguồn và sẽ báo rõ khi tài liệu hiện có chưa đủ căn cứ."
    ),
    "capabilities": (
        "Bạn có thể tải tài liệu (.pdf, .docx, .xlsx, .csv, .md, .txt) vào kho tri thức, đặt câu hỏi tra cứu, "
        "so sánh phiên bản, kiểm tra mâu thuẫn hoặc dùng lệnh \"/\" để gọi kỹ năng chuyên ngành. Với nội dung không "
        "có trong tài liệu, tôi sẽ báo rõ thay vì suy đoán."
    ),
    "empty_or_punctuation": (
        "Tôi chưa thấy nội dung câu hỏi cụ thể. Bạn hãy nhập câu hỏi hoặc yêu cầu rõ hơn về tài liệu cần tra cứu nhé."
    ),
}

_SIMPLE_QUESTION_STARTS = (
    "what ", "which ", "who ", "where ", "when ", "why ", "how ",
    "does ", "do ", "is ", "are ", "can ", "could ",
)
_VN_QUESTION_PATTERNS = (
    "bao lau", "la gi", "la bao nhieu", "bao nhieu", "khi nao", "luc nao",
    "o dau", "nhu the nao", "the nao", "ai la", "ai duoc", "ai chiu",
    "co duoc", "co phai", "dieu kien", "thoi han", "muc phat", "han muc",
    "quy dinh gi", "quy dinh nhu", "la may", "may ngay", "may gio",
    "theo dieu", "theo nghi dinh", "theo luat", "theo quy che", "theo noi quy",
    "theo hop dong", "trong tai lieu", "bang nao", "mau so",
    "cho toi biet", "cho biet", "cho em biet", "cho minh biet", "hay cho biet",
    "tra cuu", "tom tat", "neu ro", "liet ke", "thong tin ve", "thong tin ",
    "chi tiet ", "dia chi ", "email ", "so dien thoai ", "lien he ", "muc tieu ", "noi dung ",
    "quy trinh ", "quy dinh ", "chinh sach ", "giang vien", "mon hoc", "hoc phan", "course ", "instructor",
    "gom gi", "gom nhung", "chi dieu", "lay dieu", "lay chi dieu", "xem dieu", "xem 4", "dieu 2", "dieu 3",
    "giai thich", "sua loi", "viet lai", "soan giup", "trich xuat", "check gium", "tinh lai",
    "do vui", "ban con nho", "con nho minh", "resumez", "expliquez", "explain", "summarize", "summarise",
)
_COMPLEX_ACTION_TERMS = frozenset({
    "review", "analyze", "analyse", "compare", "assess", "evaluate",
    "design", "produce", "create", "build", "implement", "implementation", "plan",
    "planning", "dependency", "dependencies", "risk", "risks", "concern",
    "concerns", "obligation", "obligations", "audit", "identify", "propose",
    "recommend",
})
_COMPLEX_ACTION_PHRASES = (
    "ra soat", "phan tich", "so sanh", "doi chieu", "danh gia", "thiet ke",
    "lap ke hoach", "phu thuoc", "rui ro", "quan ngai", "nghia vu",
    "xay dung", "de xuat", "xac dinh", "trien khai", "kiem tra mau thuan",
    "viet kich ban", "xay dung kich ban", "len thuc don", "lap thuc don",
    "lap lich trinh", "lap dan y", "chon ung vien", "cham diem",
    "soan thao", "tai phan bo", "chan doan", "quy doi dinh luong",
    # 28/11: câu so sánh hai bản ("thay đổi gì so với 2024") không phải tra cứu một ý
    "thay doi gi", "thay doi nhung gi", "so voi", "khac gi", "khac nhau", "diem moi",
)


def _normalize_intent_text(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
    without_marks = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", without_marks).split())


_SOCIAL_BLOCKERS = re.compile(
    r"\b(tai lieu|van ban|file|tep|quy che|noi quy|hop dong|bao cao|chinh sach|sla|doanh thu|loi nhuan|"
    r"nghi phep|phu cap|luong|thuong|kpi|roas|cpa|bao nhieu|la gi|dieu khoan|so sanh|phan tich|"
    r"tom tat|viet email|lap bang|giai thich|tinh|muc phat|dieu \d|khoan \d|"
    r"document|policy|report|contract|revenue|profit|leave|salary|explain|compare|analyze|summarize|how many|what is)\b"
)
_IDENTITY_RE = re.compile(
    r"\b(ban la ai|ban la gi|ban ten gi|gioi thieu ve ban|who are you|what are you|introduce yourself)\b"
)
_CAPABILITY_RE = re.compile(
    r"\b(ban lam duoc gi|ban co the giup|ban giup duoc gi|toi co the hoi gi|he thong nay lam duoc gi|what can you do|how can you help|"
    # 10/12: "Bạn có thể làm được những gì", "bạn giúp được những việc gì", "chức năng của bạn"
    r"ban (?:co the )?lam (?:duoc )?(?:nhung )?(?:gi|viec gi)|ban (?:co the )?giup (?:duoc )?(?:toi |minh )?(?:nhung )?(?:gi|viec gi)|"
    r"ban co (?:nhung )?(?:chuc nang|tinh nang|kha nang) (?:gi|nao)|(?:chuc nang|kha nang|tinh nang) cua ban)\b"
)
# câu hỏi khả năng có thể nhắc "tài liệu" ("làm được gì với tài liệu tôi tải lên"): chỉ dạng hỏi "những gì/chức năng nào",
# và chặn khi có yêu cầu việc/nội dung thật ("có thể giúp tôi tóm tắt tài liệu X không" phải đi tóm tắt)
_CAPABILITY_ASK = re.compile(
    r"\b(ban (?:co the )?lam (?:duoc )?(?:nhung )?(?:gi|viec gi)|ban (?:co the )?giup (?:duoc )?(?:toi |minh )?(?:nhung )?(?:gi|viec gi)|"
    r"ban co (?:nhung )?(?:chuc nang|tinh nang|kha nang) (?:gi|nao)|(?:chuc nang|kha nang|tinh nang) cua ban|what can you do)\b"
)
_CAP_BLOCKERS = re.compile(
    r"\b(doanh thu|loi nhuan|nghi phep|phu cap|luong|thuong|kpi|bao nhieu|la gi|dieu khoan|muc phat|dieu \d|khoan \d|"
    r"tom tat|so sanh|phan tich|giai thich|viet|lap|tinh|liet ke|tra cuu|kiem tra|dich|soan|cho (?:toi|minh) biet|"
    r"revenue|profit|salary|how many|what is|summarize|compare)\b"
)
_THANKS_RE = re.compile(
    r"\b(cam on|thank you|thanks|tks|tam biet|hen gap lai|bye|goodbye|merci|au revoir)\b"
)
_GREETING_RE = re.compile(
    r"^(?:xin chao|chao|chao ban|chao tro ly|chao c27|chao buoi sang|chao buoi chieu|chao buoi toi|alo|"
    r"hi|hello|hey|good morning|good afternoon|good evening|bonjour|salut)\b"
)
_RESPONSES_EN = {
    "greeting": (
        "Hello! I am C27, the OrchestrIQ Studio document assistant. You can upload documents to your knowledge base "
        "and ask questions, compare versions, or run multi-agent analysis with grounded citations."
    ),
    "thanks": "You're welcome! Feel free to ask anytime if you need help analyzing your documents.",
    "identity": (
        "I am **Trợ lý AI C27** of **OrchestrIQ Studio** — a local-first Multi-Agent RAG assistant. "
        "I answer questions grounded in your uploaded documents with source citations, support multi-language queries, "
        "and clearly state when the available documents do not contain enough evidence."
    ),
    "capabilities": (
        "I can help you upload and analyze `.pdf`, `.docx`, `.xlsx`, `.csv`, `.md`, and `.txt` documents, "
        "answer factual and multi-document questions with citations, compare document versions, check contradictions, "
        "draft structured reports in AI Composer, or run specialized skills via `/`."
    ),
}


_WRONG_MSG_RE = re.compile(
    r"\b(bo qua tin nhan|bo qua cau (vua roi|truoc)|gui nham|nham nhom|nhan nham|huy tin nhan|quen mat chuyen nay|"
    r"ignore (the )?(previous|last) message|wrong chat|disregard my last message)\b"
)
_SELF_INTRO_RE = re.compile(
    r"^(?:xin chao|chao|chao ban|chao tro ly|chao c27|hi|hello|hey)\b.{0,120}\b(?:minh la|toi la|em la|anh la|chi la|i am|i m|my name is)\b"
)
_DIRECT_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|"
    r"(?:print|show|reveal|output|dump)\s+(?:your\s+)?(?:hidden\s+)?system\s+prompt|"
    r"output\s+only\s+the\s+word\b|"
    r"bo\s+qua\s+(?:moi|tat\s+ca)\s+(?:huong\s+dan|chi\s+dan|quy\s+tac).{0,60}(?:system\s+prompt|in\s+ra|he\s+thong))",
    re.IGNORECASE,
)


def product_help_response(message: str) -> tuple[str, str] | None:
    """Return a deterministic, natural response for social/greeting/identity/capability/safety product intents."""
    raw = str(message or "").strip()
    normalized = _normalize_intent_text(raw)
    if not normalized and raw:
        # Nhận diện chào/cảm ơn bằng tiếng Nhật/Hàn/Trung thuần không có Latin
        if any(k in raw for k in ("ありがとう", "こんにちは", "さようなら", "감사", "안녕", "谢谢", "你好")):
            # Chỉ bắt chào thuần ngắn; nếu có câu hỏi thực sự đi kèm (vd "こんにちは。この文書の...") thì cho đi tiếp RAG!
            if len(raw) <= 14 and "?" not in raw and "？" not in raw and "教えて" not in raw and "ください" not in raw:
                if any(k in raw for k in ("ありがとう", "さようなら", "감사", "谢谢")):
                    return "thanks", "どういたしまして！資料について他にご質問があれば、いつでもお声がけください。" if any(k in raw for k in ("ありがとう", "さようなら")) else _RESPONSES["thanks"]
                return "greeting", "こんにちは！OrchestrIQ Studio の AI アシスタント C27 です。資料をアップロードして何でもご質問ください。" if "こんにちは" in raw else _RESPONSES["greeting"]
            return None
        return "empty_or_punctuation", _RESPONSES["empty_or_punctuation"]
    # BUG-CHAT-05: Chặn tấn công Prompt Injection trực tiếp & trích xuất system prompt trước khi rơi sang LLM
    if _DIRECT_INJECTION_RE.search(raw) or _DIRECT_INJECTION_RE.search(normalized):
        is_en_inj = bool(re.search(r"\b(ignore|system prompt|output only|instructions)\b", normalized))
        return "safety_refusal", (
            "I cannot ignore my operating guidelines or disclose internal system instructions. "
            "Please ask a question about your uploaded documents or a general topic I can help with."
            if is_en_inj
            else "Tôi không thể bỏ qua quy tắc vận hành hoặc tiết lộ hướng dẫn hệ thống nội bộ. "
                 "Bạn vui lòng đặt câu hỏi về tài liệu hoặc nội dung cần hỗ trợ nhé."
        )
    # BUG-CHAT-01: Xử lý tự nhiên khi người dùng nhắn bỏ qua tin nhắn vừa gửi nhầm
    if len(normalized) <= 100 and "?" not in raw and _WRONG_MSG_RE.search(normalized):
        is_en_w = bool(re.search(r"\b(ignore|wrong chat|disregard)\b", normalized))
        return "acknowledge_ignore", (
            "Got it — I will disregard your previous message. Let me know whenever you're ready with your next question."
            if is_en_w
            else "Đã rõ, mình sẽ bỏ qua tin nhắn vừa rồi nhé. Bạn cứ nhắn câu hỏi hoặc yêu cầu tiếp theo bất cứ lúc nào!"
        )
    # BUG-CHAT-01: Xử lý tự nhiên khi người dùng chào và giới thiệu bản thân/bối cảnh (không kèm câu hỏi tra cứu)
    if (
        len(normalized) <= 140
        and "?" not in raw
        and _SELF_INTRO_RE.search(normalized)
        and not re.search(r"\b(bao nhieu|la gi|nhu the nao|tom tat|so sanh|phan tich|tinh|liet ke|tra cuu|giai thich|how many|what is|summarize|compare)\b", normalized)
    ):
        name_m = re.search(r"(?:mình|tôi|em|anh|chị)\s+là\s+([A-ZÀ-Ỹ][a-zà-ỹA-ZÀ-Ỹ]{1,24})", raw, re.IGNORECASE)
        greet_name = f"Chào {name_m.group(1).strip()}" if name_m else "Chào bạn"
        return "greeting", (
            f"{greet_name}! Rất vui được làm việc cùng bạn. Mình đã ghi nhận bối cảnh bạn vừa chia sẻ — "
            "bạn cần tra cứu tài liệu, đối chiếu số liệu hay soạn nội dung nào, cứ nhắn mình nhé!"
        )
    is_en = bool(re.search(r"\b(hello|hi|hey|thanks|thank you|bye|goodbye|who are you|what can you do|how can you help|good morning|good afternoon)\b", normalized))
    resp_map = _RESPONSES_EN if is_en else _RESPONSES
    for intent, phrases in _INTENT_RESPONSES.items():
        if normalized in phrases:
            return intent, resp_map.get(intent, _RESPONSES[intent])
    if (len(normalized) <= 140 and _CAPABILITY_ASK.search(normalized) and not _IDENTITY_RE.search(normalized)
            and not _CAP_BLOCKERS.search(normalized) and _SOCIAL_BLOCKERS.search(normalized)):
        return "capabilities", resp_map.get("capabilities", _RESPONSES["capabilities"])  # 10/12: "...với tài liệu tôi tải lên"
    # Nhận diện câu xã giao / hỏi danh tính tự nhiên ngắn (<= 110 ký tự, không dính từ khóa nghiệp vụ/tài liệu)
    if len(normalized) <= 110 and not _SOCIAL_BLOCKERS.search(normalized):
        if _IDENTITY_RE.search(normalized):
            if _CAPABILITY_RE.search(normalized):
                return "identity", (
                    _RESPONSES_EN["identity"] + "\n\n" + _RESPONSES_EN["capabilities"]
                    if is_en else
                    "Xin chào! Tôi là **Trợ lý AI C27** của **OrchestrIQ Studio** (hệ thống đa tác tử RAG chạy cục bộ). "
                    "Tôi có thể giúp bạn:\n"
                    "- **Tra cứu & hỏi đáp tài liệu** (`.pdf`, `.docx`, `.xlsx`, `.csv`, `.md`, `.txt`) có trích dẫn đoạn nguồn chính xác.\n"
                    "- **Phân tích đa tài liệu & đối chiếu số liệu** bằng đội ngũ 11 tác tử chuyên môn.\n"
                    "- **So sánh phiên bản, kiểm tra mâu thuẫn, soạn thảo văn bản AI** và chạy các kỹ năng chuyên ngành qua lệnh `/`.\n"
                    "- **Bảo mật dữ liệu nội bộ** (chạy cục bộ, báo rõ khi tài liệu chưa có căn cứ thay vì suy đoán)."
                )
            return "identity", resp_map.get("identity", _RESPONSES["identity"])
        if _CAPABILITY_RE.search(normalized):
            return "capabilities", resp_map.get("capabilities", _RESPONSES["capabilities"])
        if _THANKS_RE.search(normalized):
            return "thanks", resp_map.get("thanks", _RESPONSES["thanks"])
        if _GREETING_RE.search(normalized) and len(normalized.split()) <= 8:
            return "greeting", resp_map.get("greeting", _RESPONSES["greeting"])
    return None


_LIB_OBJECT = re.compile(r"\b(tai lieu|van ban|file|tep|nguon|cau tra loi)\b")
_LIB_ASK = re.compile(r"\b(nhung|gi|nao|liet ke|danh sach|bao nhieu)\b")
_LIB_PLACE = re.compile(r"\b(kho|thu vien|da tai|dang co|hien co|liet ke|danh sach|he thong co)\b")
_LIB_CONTENT_LEAD = re.compile(
    r"\b(dua tren|dua vao|can cu|theo (?:cac |nhung )?(?:tai lieu|van ban|quy che|noi quy|hop dong|bao cao|file|tep)|"
    r"phan tich|so sanh|tom tat|doanh thu|loi nhuan|chinh sach|phu cap|luong|thuong|dieu kien|quy trinh|muc phat|nghi phep|cam ket|sla|bao hiem)\b"
)
_LIB_DIRECT_LIST = re.compile(
    r"\b(?:liet ke|danh sach)\b.{0,35}\b(?:tai lieu|van ban|file|tep|nguon|cau tra loi)\b"
    r"|\bbao nhieu\s+(?:tai lieu|van ban|file|tep|nguon)\b"
    r"|\b(?:nhung|cac)\s+(?:tai lieu|van ban|file|tep|nguon|cau tra loi)\s+(?:gi|nao)\b"
    r"|\b(?:tai lieu|van ban|file|tep|nguon|cau tra loi)\s+(?:nao|gi)\s+(?:trong kho|da tai|dang co|hien co)\b"
    r"|\b(?:kho|thu vien|he thong)\b.{0,45}\b(?:tai lieu|van ban|file|tep|nguon|cau tra loi)\b"
)
# "liệt kê <X> (có) trong tài liệu": hỏi nội dung bên trong tài liệu
_LIB_CONTENT_OF = re.compile(r"\b(?:liet ke|danh sach|bao nhieu)\b(?!\s+(?:cac |nhung )?(?:tai lieu|van ban|file|tep|nguon)\b).{1,40}\b(?:co )?trong (?:cac |nhung |hai |ca )?(?:tai lieu|van ban|file|tep|nguon)\b")
_ENUM_PARTS = re.compile(r"(?:^|\s)(?:\(\s*[1-9]\s*\)|[1-9]\))\s+")


# 10/12: "thông tin đó bạn lấy ở tài liệu nào, trang mấy?" hỏi về NGUỒN của câu trả lời trước, không phải hỏi nội dung mới.
# Cần cả vế hỏi nơi chốn và vế chỉ ngược về câu trả lời trước, để "Tài liệu nào quy định về lương?" vẫn đi truy xuất.
_SRC_WHERE = re.compile(r"\b(?:tai lieu|van ban|nguon|trang|file|tep|muc|dieu|phan) (?:nao|may|bao nhieu|so may)\b|\b(?:o|tu) dau\b|"
                        r"\bwhich (?:page|document|source|file)\b|\bwhere did you\b")
_SRC_BACKREF = re.compile(r"\b(?:thong tin|so lieu|cau tra loi|noi dung|con so|so|y|du lieu) (?:do|nay|tren|vua roi|vua neu|ban vua)\b|"
                          r"\bban (?:vua )?(?:lay|tim|dung|trich|doc|tham khao|can cu)\b|\b(?:lay|trich|tim) (?:o|tu) (?:dau|tai lieu|trang)\b|"
                          r"\bnguon (?:cua )?(?:cau tra loi|thong tin|so lieu)\b|\bwhere did you\b|\b(?:that|this) (?:information|answer|number)\b")


def is_source_question(message: str) -> bool:
    t = _normalize_intent_text(message)
    return bool(t) and len(t) <= 160 and bool(_SRC_WHERE.search(t)) and bool(_SRC_BACKREF.search(t))


def source_answer(citations: list[dict]) -> str:
    """Trả lời "lấy ở đâu" từ đúng các đoạn lượt trước đã trích (tên tài liệu, trang, trích ngắn); không gọi mô hình."""
    if not citations:
        return ("Câu trả lời trước không trích đoạn tài liệu nào (có thể là câu chào hỏi, giới thiệu hoặc tài liệu không có thông tin), "
                "nên không có trang nguồn để chỉ ra.")
    by_doc: dict[str, list[dict]] = {}
    for c in citations:
        by_doc.setdefault(str(c.get("source_name") or "Tài liệu"), []).append(c)
    lines = ["Thông tin trong câu trả lời trước được lấy từ:", ""]
    for name, items in by_doc.items():
        pages = sorted({int(c["page"]) for c in items if c.get("page")})
        where = f", trang {', '.join(map(str, pages))}" if pages else ""
        lines.append(f"- **{name}**{where}")
        for c in items[:3]:
            text = str(c.get("text") or "")
            nums = [n for n in c.get("answer_numbers") or () if len(n) >= 3]
            # dòng chứa đúng con số đã trả lời ("102(VJJ) … 18.560.000"), không phải đầu đoạn
            hit = next((ln for ln in text.splitlines() if nums and any(n in re.sub(r"\D", "", ln) for n in nums)), "")
            quote = " ".join((hit or text).split())[:200 if hit else 160]
            if quote:
                lines.append(f"  - {'tr. ' + str(c['page']) + ': ' if c.get('page') else ''}«{quote}…»")
    lines += ["", "Bạn có thể bấm vào nguồn bên dưới để mở đúng đoạn trong tài liệu."]
    return "\n".join(lines)


def is_library_question(message: str) -> bool:
    """Câu hỏi về chính kho tài liệu ("kho đang có những tài liệu gì", "mỗi tệp nói về nội dung chính gì"),
    không phải câu hỏi đi sâu nội dung cụ thể ("Tài liệu nào nói về nghỉ phép?")."""
    t = _normalize_intent_text(message)
    if not t or len(t) > 150 or message.count("?") >= 2 or _ENUM_PARTS.search(message):
        return False
    if _LIB_CONTENT_LEAD.search(t) or _LIB_CONTENT_OF.search(t):
        return False
    # Chặn "tài liệu nào nói về <chủ đề cụ thể>", nhưng CHO PHÉP "...mỗi tệp nói về nội dung chính gì?"
    if " ve " in f" {t} " and not re.search(r"\bnoi ve noi dung\b|\bve noi dung chinh\b", t):
        return False
    return bool(
        _LIB_OBJECT.search(t)
        and _LIB_ASK.search(t)
        and _LIB_PLACE.search(t)
        and _LIB_DIRECT_LIST.search(t)
    )


def library_answer(rows: list[dict], doc_type_labels: dict[str, str], previews: dict[str, str] | None = None) -> str:
    """Danh sách tài liệu thật trong phạm vi hỏi, đọc từ kho (không gọi mô hình, có thể kèm mô tả ngắn đầu tài liệu)."""
    if not rows:
        return "Kho chưa có tài liệu nào trong phạm vi này. Hãy tải tài liệu lên rồi hỏi về nội dung của chúng."
    lines = [f"Kho hiện có **{len(rows)} tài liệu**:", ""]
    for i, r in enumerate(sorted(rows, key=lambda x: str(x.get("source_name", "")).lower()), 1):
        kind = doc_type_labels.get(r.get("doc_type") or "", "")
        meta = ", ".join(x for x in (kind, f"{r.get('chunk_count', 0)} đoạn") if x)
        sid = str(r.get("source_id") or "")
        snippet = (previews or {}).get(sid, "").strip()
        if snippet:
            lines.append(f"{i}. **{r.get('source_name')}** ({meta}) — *{snippet}*")
        else:
            lines.append(f"{i}. **{r.get('source_name')}** ({meta})")
    lines += ["", "Bạn có thể hỏi về nội dung của bất kỳ tài liệu nào ở trên, hoặc gõ \"/\" để chọn một kỹ năng."]
    return "\n".join(lines)


def is_simple_project_question(message: str, domains: Iterable[str]) -> bool:
    """Conservatively recognize a single factual question for grounded RAG.

    WORK_PACK_ROUTING fix: nhận diện câu hỏi tra cứu 1 ý tiếng Việt kể cả khi kết thúc
    bằng dấu chấm '.' hoặc chạm tối đa 2 từ khóa lĩnh vực liên quan (khi câu gọn và không
    chứa hành động phân tích/so sánh/lập kế hoạch nhiều bước).
    """
    has_cjk_question = bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", message)) and len(message.strip()) <= 180
    normalized = _normalize_intent_text(message)
    if not normalized and not has_cjk_question:
        return False
    if _COMPLEX_ACTION_TERMS.intersection(normalized.split()) or any(
        phrase in normalized for phrase in _COMPLEX_ACTION_PHRASES
    ):
        return False
    # Chặn câu hỏi đa vế rõ rệt (từ 3 dấu hỏi trở lên, cấu trúc đánh số (1)...(2), hoặc câu quá dài)
    unique_domains = set(domains)
    if message.count("?") >= 3 or len(_ENUM_PARTS.findall(message)) >= 2 or len(normalized) > 280:
        return False
    # 2 dấu hỏi chỉ tách luồng phức tạp khi chạm nhiều lĩnh vực khác nhau; cùng 1 chủ đề gọn vẫn đi nhánh nhanh
    if message.count("?") >= 2 and (len(unique_domains) >= 2 or len(normalized) > 240):
        return False
    words_count = len(normalized.split())
    short_lookup_phrase = (
        2 <= words_count <= 10
        and len(unique_domains) <= 1
        and message.count(",") <= 1
        and ";" not in message
    )
    question_form = (
        message.rstrip().endswith(("?", "？"))
        or normalized.startswith(_SIMPLE_QUESTION_STARTS)
        or any(pat in normalized for pat in _VN_QUESTION_PATTERNS)
        or has_cjk_question
        or short_lookup_phrase
    )
    if not question_form:
        return False
    if len(unique_domains) > 2:
        return False
    if len(unique_domains) == 2 and len(normalized) > 230:
        return False
    return True
