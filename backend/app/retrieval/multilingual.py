from __future__ import annotations

"""Small, deterministic bilingual query representation for local retrieval.

The original query is always retained.  The bounded alternate representation
only expands generic concepts; it never translates identifiers or produces an
answer.  This is intentionally compatible with the existing hash/lexical
retrieval stack and keeps owner filtering in the caller's existing seams.
"""

from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class RetrievalQueryVariant:
    label: str
    text: str
    language: str


_CONCEPTS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("architecture", ("architecture", "kiến trúc"), ("architecture", "kien truc")),
    ("api", ("api", "giao diện lập trình"), ("api", "giao dien lap trinh")),
    ("backend", ("backend", "máy chủ", "phía máy chủ"), ("backend", "may chu", "phia may chu")),
    ("frontend", ("frontend", "giao diện", "giao diện người dùng"), ("frontend", "giao dien", "giao dien nguoi dung")),
    ("database", ("database", "cơ sở dữ liệu"), ("database", "co so du lieu")),
    ("authoritative", ("authoritative", "có thẩm quyền", "chính thức"), ("authoritative", "co tham quyen", "chinh thuc")),
    ("business state", ("business state", "trạng thái nghiệp vụ"), ("business state", "trang thai nghiep vu")),
    ("owner", ("owner", "chủ sở hữu"), ("owner", "chu so huu")),
    ("user", ("user", "người dùng"), ("user", "nguoi dung")),
    ("resource", ("resource", "tài nguyên"), ("resource", "tai nguyen")),
    ("access", ("access", "truy cập"), ("access", "truy cap")),
    ("authentication", ("authentication", "xác thực"), ("authentication", "xac thuc")),
    ("authorization", ("authorization", "phân quyền"), ("authorization", "phan quyen")),
    ("security", ("security", "bảo mật"), ("security", "bao mat")),
    ("transaction", ("transaction", "giao dịch"), ("transaction", "giao dich")),
    ("consistency", ("consistency", "tính nhất quán"), ("consistency", "tinh nhat quan")),
    ("evidence", ("evidence", "bằng chứng"), ("evidence", "bang chung")),
    ("source", ("source", "nguồn"), ("source", "nguon")),
)


def _fold(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", value.lower()) if unicodedata.category(c) != "Mn")


def detect_language(text: str) -> str:
    folded = _fold(text)
    words = set(re.findall(r"[a-z0-9]+", folded))
    vi_words = {"cua", "va", "theo", "trong", "nguoi", "khong", "cho", "co", "gi", "nao", "bao", "nhieu"}
    vi = bool(words & vi_words) or bool(re.search(r"\bdu lieu\b", folded)) or any(
        c in text for c in "ăâđêôơưĂÂĐÊÔƠƯ"
    )
    en = bool(re.search(r"\b(the|what|which|who|whom|whose|how|when|where|why|according|must|does|do|is|are|was|were|their)\b", folded))
    return "mixed" if vi and en else "vi" if vi else "en"


def build_query_variants(query: str) -> list[RetrievalQueryVariant]:
    """Return original plus one bounded cross-language concept representation."""
    language = detect_language(query)
    variants = [RetrievalQueryVariant("original", query, language)]
    folded = _fold(query)
    concepts: list[str] = []
    target = "vi" if language == "en" else "en"
    for canonical, vi_terms, en_terms in _CONCEPTS:
        terms = en_terms if target == "en" else vi_terms
        if any(_fold(term) in folded for term in (*vi_terms, *en_terms)):
            concepts.extend(terms)
    # Keep identifiers and technical terms from the original representation.
    # Only identifier-shaped tokens (API, PostgreSQL, owner_id, HMAC-SHA256): plain words such as
    # unaccented Vietnamese syllables ("thu", "sau") would otherwise pollute the alternate query.
    technical = [token for token in re.findall(r"\b[A-Za-z][A-Za-z0-9_:.+-]{2,}\b", query)
                 if re.search(r"[A-Z0-9_:.+-]", token[1:])]
    expansion = " ".join(dict.fromkeys([*concepts, *technical]))
    if expansion and _fold(expansion) != _fold(query):
        variants.append(RetrievalQueryVariant("cross_language_concepts", expansion, target))
    return variants


# Từ điển mở rộng truy vấn song ngữ cho chế độ sản phẩm (không động vào build_query_variants của thực nghiệm A/B/C).
_PRODUCT_BILINGUAL_CONCEPTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("giảng viên", "giáo viên", "thầy", "cô giáo"), ("instructor", "lecturer", "teacher", "professor", "faculty", "name", "email", "phone", "office")),
    (("môn học", "học phần", "khóa học"), ("course", "subject", "class", "syllabus")),
    (("bài giảng", "slide", "giáo trình", "đề cương"), ("lecture", "slide", "slides")),
    (("tổng quan", "giới thiệu", "mở đầu"), ("overview", "introduction", "introductions", "agenda")),
    (("mục tiêu",), ("objective", "objectives", "goal", "goals")),
    (("họ tên",), ("name", "full name")),
    (("địa chỉ", "văn phòng", "phòng làm việc"), ("address", "office", "room", "location", "floor")),
    (("liên hệ", "thông tin liên hệ", "số điện thoại", "điện thoại", "email"), ("contact", "phone", "telephone", "email")),
    (("lịch học", "thời khóa biểu", "lịch thi"), ("schedule", "timetable", "calendar", "exam")),
    (("đánh giá", "chấm điểm", "điểm số", "bài thi", "kiểm tra"), ("grading", "assessment", "score", "exam", "test", "quiz")),
    (("tín chỉ", "học kỳ", "tiên quyết"), ("credit", "credits", "semester", "prerequisite")),
    (("đồ án", "bài tập", "thực hành"), ("project", "assignment", "homework", "lab")),
    (("độ sẵn sàng", "tính sẵn sàng"), ("availability", "uptime")),
    (("hiệu năng", "độ trễ", "thông lượng"), ("performance", "latency", "throughput")),
    (("bảo mật", "xác thực", "phân quyền"), ("security", "authentication", "authorization")),
    (("kiến trúc", "cấu trúc", "hệ thống"), ("architecture", "architectures", "structure", "structures", "system")),
    (("kiểm thử", "chất lượng"), ("testing", "test", "quality")),
    (("yêu cầu", "đặc tả"), ("requirement", "requirements", "specification")),
    (("quy trình", "các bước", "thủ tục"), ("process", "workflow", "procedure", "steps")),
    (("quy định", "chính sách", "nội quy", "điều kiện"), ("policy", "rule", "rules", "regulation", "condition")),
    (("nghỉ phép", "phép năm"), ("leave", "annual leave", "pto")),
    (("tiền lương", "tiền thưởng", "phụ cấp", "thu nhập"), ("salary", "bonus", "allowance", "compensation")),
    (("hợp đồng", "điều khoản", "trách nhiệm"), ("contract", "clause", "responsibility")),
    (("doanh thu", "lợi nhuận", "chi phí", "ngân sách"), ("revenue", "profit", "cost", "expense", "budget")),
    (("bảo hành", "hoàn tiền", "đổi trả"), ("warranty", "refund", "return")),
    (("bù trừ", "đối soát"), ("compensation", "compensating", "retroactively")),
    (("nhất quán", "đồng bộ"), ("consistency", "consistent", "synchronization")),
    (("đánh đổi",), ("tradeoff", "tradeoffs")),
    (("dự phòng", "sao lưu"), ("redundancy", "redundant", "standby", "replica", "replicas")),
    (("giờ hành chính", "thời gian vận hành"), ("operational hours", "9am", "24/7")),
    (("doanh số", "bán hàng"), ("sales", "revenue")),
    (("quá tải", "nút cổ chai"), ("overload", "overloaded", "bottleneck")),
    (("đơn điệu",), ("monotonic",)),
    (("lập lịch", "chu kỳ"), ("scheduling", "schedulability", "periodic", "harmonic")),
    (("cân bằng tải",), ("load balancing", "load balancer", "traffic")),
    (("mô hình hàng đợi", "hàng đợi"), ("queueing", "queue", "pull", "push")),
    # 09/12: bài báo/khung AI tiếng Anh trong kho (RAG, NIST AI RMF): mô hình 4B dịch "bộ truy xuất" thành "retrieval" nên trượt
    # đoạn nói "retriever ... generator"
    (("bộ truy xuất", "truy xuất"), ("retriever", "retrieval", "query encoder", "document index")),
    (("bộ sinh", "sinh văn bản", "mô hình sinh"), ("generator", "generation", "seq2seq")),
    (("mô hình ngôn ngữ",), ("language model", "pre-trained")),
    (("bộ nhớ",), ("memory",)),
    (("rủi ro",), ("risk", "risks")),
    (("quản trị",), ("govern", "governance")),
    (("đáng tin cậy", "tin cậy"), ("trustworthy", "trustworthiness")),
    (("huấn luyện", "tinh chỉnh"), ("training", "fine-tuning")),
    (("dữ liệu cá nhân",), ("personal data",)),
)


def build_product_bilingual_query(query: str, *, target_lang: str) -> str:
    """Sinh chuỗi từ khóa mở rộng theo ngôn ngữ mục tiêu ('en' hoặc 'vi') cho hybrid retrieval ở product_mode."""
    cleaned_q = re.sub(r"(?:;\s*(?:Nghĩa vụ|Mối quan tâm)\s*:[^;\n]*)", " ", query or "", flags=re.IGNORECASE)
    folded = _fold(cleaned_q)
    if not folded:
        return ""
    tokens_out: list[str] = []
    for vi_terms, en_terms in _PRODUCT_BILINGUAL_CONCEPTS:
        src_terms = vi_terms if target_lang == "en" else en_terms
        dst_terms = en_terms if target_lang == "en" else vi_terms
        if any(re.search(rf"(?<!\w){re.escape(_fold(term))}(?!\w)", folded) for term in src_terms):
            tokens_out.extend(dst_terms)
    # Giữ nguyên thực thể/định danh/số từ câu gốc
    for tok in re.findall(r"[\w.:/@+-]{2,}", cleaned_q):  # \w giữ chữ có dấu: "NĐ-CP" không bị cắt thành "N -CP"
        if re.search(r"[A-Z0-9_.:/@+-]", tok) and tok not in tokens_out:
            tokens_out.append(tok)
    dedup = list(dict.fromkeys(tokens_out))
    return " ".join(dedup[:28])


__all__ = ["RetrievalQueryVariant", "detect_language", "build_query_variants", "build_product_bilingual_query"]
