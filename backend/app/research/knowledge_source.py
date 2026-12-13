"""Bước điều phối "chọn nguồn tri thức" (23/11, chỉ ô chat sản phẩm; thực nghiệm A/B/C không đi qua).

Mỗi việc lấy tri thức từ một trong ba nguồn:
- documents: chỉ tài liệu, có trích dẫn (câu hỏi gắn với tài liệu: "theo nội quy…", nêu tên tài liệu);
- general: kiến thức chung của mô hình, gắn nhãn rõ, không trích dẫn (không có tài liệu, hoặc tài liệu không nói tới);
- both: trả lời theo tài liệu, phần giải thích phổ thông tài liệu không có được bổ sung ở dòng "Kiến thức chung:".
Câu gắn với tài liệu mà tài liệu không có vẫn trả lời "tài liệu không nêu", không chuyển sang kiến thức chung.
"""
from __future__ import annotations

import re

from app.core.answer_checks import apply_calc, clean
from app.core.structured_output import parse_answer_json
from app.core.types import RunMetrics, TaskResult
from app.research.progress import answer_streamer

DOCUMENTS, GENERAL, BOTH = "documents", "general", "both"
GENERAL_MISSING = "answered from general knowledge, not from the user's documents"

_DOC_BOUND = re.compile(
    r"\b(theo|trong|căn cứ|dựa (vào|trên)|đối chiếu|tại|đọc|xem)\s+(các\s+|bản\s+|file\s+|số\s+|cuốn\s+|bộ\s+)?"
    r"(tài liệu|văn bản|nội quy|quy chế|quy định của công ty|hợp đồng|kế hoạch|hướng dẫn|báo cáo|đặc tả|biên bản|chính sách|tệp|bảng|"
    r"slide|bài giảng|giáo trình|đề cương|sổ tay|cẩm nang|bài học|sách nấu ăn|sách|công thức|thực đơn|hồ sơ|cv|jd|mô tả công việc|runbook|log|nhật ký|brief|bảng giá|"
    r"thông tư|nghị định|quyết định|luật|bộ luật|nghị quyết|công văn|phụ lục|quy chuẩn|tiêu chuẩn|tt\s*\d+|nđ\s*\d+|qđ\s*\d+|điều\s+\d+|khoản\s+\d+)"
    r"|\b(tài liệu|slide|bài giảng|giáo trình|sổ tay|sách nấu ăn|sách|hồ sơ|hợp đồng|phụ lục|đề cương|cẩm nang|runbook|báo cáo|brief) (này|đã (tải|gửi)|của (tôi|công ty|mình|môn học|bệnh nhân|ứng viên)|hiện có)"
    r"|\b(thông tư|nghị định|quyết định|quy chế)\s+(?:số\s+)?\d+"
    r"|\b(của|tại|trong)\s+(công ty|doanh nghiệp|tổ chức|đơn vị)\b"
    r"|\b(according to|based on|in) (the|this|my) (document|file|contract|policy|report|plan|manual|spec|standard|circular|regulation|slide|slides|lecture|syllabus|handbook|textbook|cookbook|recipe|resume|cv|jd|brief|runbook|log)",
    re.I,
)
_EXPLAIN = re.compile(r"\b(vì sao|tại sao|giải thích|là gì|nghĩa là gì|why|explain|what is)\b", re.I)
_EXPLICIT_GENERAL_RE = re.compile(
    r"(?:ngoài\s+lề|không\s+liên\s+quan\s+(?:tới\s+|đến\s+)?tài\s+liệu|đố\s+vui|"
    r"bằng\s+ví\s+dụ\s+(?:đời\s+thường|quán\s+cà\s+phê)|"
    r"sửa\s+lỗi\s+đoạn\s+(?:sql|code|python|javascript|typescript|java|c\+\+)|"
    r"debug\s+(?:this\s+)?(?:sql|code|python|query))",
    re.I,
)
_META_CONVERSATION_RE = re.compile(
    r"\b(?:bạn\s+(?:còn\s+)?nhớ\s+(?:mình|tôi|em)|tôi\s+tên\s+(?:là\s+)?gì|mình\s+tên\s+(?:là\s+)?gì|"
    r"mình\s+làm\s+vị\s+trí\s+gì|do\s+you\s+remember\s+my\s+name|what\s+is\s+my\s+name)\b",
    re.I,
)


def is_direct_general_or_meta(query: str, *, bound: bool) -> bool:
    """Câu hỏi kiến thức phổ thông/debug code nói rõ ngoài lề, hoặc câu hỏi nhớ bối cảnh hội thoại:
    đi thẳng nhánh tổng quát kèm ngữ cảnh hội thoại để KHÔNG trích dẫn nhầm tài liệu nội bộ."""
    if bound:
        return False
    q = query or ""
    if _META_CONVERSATION_RE.search(q):
        return True
    if _EXPLICIT_GENERAL_RE.search(q):
        return True
    if "`" in q and re.search(r"\b(SELECT|INSERT|UPDATE|DELETE|GROUP\s+BY|JOIN|def\s+\w+|function\s+\w+)\b", q, re.I):
        return True
    return False

BOTH_HINT = (
    "NGUỒN TRI THỨC: trả lời phần có trong EVIDENCE như quy tắc trên. Nếu một phần câu hỏi là kiến thức phổ thông (giải thích lý do, khái niệm) "
    "mà EVIDENCE không có, được bổ sung ngắn ở một đoạn riêng mở đầu đúng bằng \"Kiến thức chung:\" (không trích dẫn, không gán cho tài liệu). "
    "Không dùng kiến thức chung cho số liệu, quy định, thời hạn của tài liệu."
)

_LABEL = {
    ("vi", False): "**Kiến thức chung** (bạn chưa gửi tài liệu cho câu này, trả lời theo hiểu biết của mô hình, nên kiểm tra lại với nguồn tin cậy):",
    ("vi", True): "Tài liệu bạn gửi không có thông tin này. **Theo kiến thức chung** (không từ tài liệu, nên kiểm tra lại):",
    ("en", False): "**General knowledge** (no documents were provided; answered from the model's knowledge, please verify):",
    ("en", True): "Your documents do not contain this information. **From general knowledge** (not from your documents, please verify):",
    ("fr", False): "**Connaissances générales** (aucun document fourni ; réponse issue du modèle, à vérifier) :",
    ("fr", True): "Vos documents ne contiennent pas cette information. **Selon les connaissances générales** (hors documents, à vérifier) :",
    ("ja", False): "**一般知識**（資料が添付されていないため、モデルの一般知識から回答しています。必要に応じてご確認ください）：",
    ("ja", True): "添付資料にこの情報はありません。**一般知識による回答**（社内資料外のため要確認）：",
    ("ko", False): "**일반 지식** (첨부된 문서가 없어 모델의 일반 지식으로 답변합니다. 필요 시 확인하세요):",
    ("ko", True): "제공된 문서에 해당 정보가 없습니다. **일반 지식 기준 답변** (문서 외 정보이므로 확인 필요):",
    ("zh", False): "**通用知识**（未提供文档，基于模型通用知识回答，请核实）：",
    ("zh", True): "您的文档中未包含此信息。**基于通用知识**（非文档内容，请核实）：",
}
_ORG_LABEL = {
    "vi": "Không tìm thấy thông tin này trong các tài liệu bạn được phép xem. **Theo kiến thức chung** (không từ tài liệu nội bộ, nên kiểm tra lại):",
    "en": "This information was not found in the documents you have access to. **From general knowledge** (not from internal documents, please verify):",
    "fr": "Cette information ne figure pas dans les documents auxquels vous avez accès. **Selon les connaissances générales** (hors documents internes, à vérifier) :",
    "ja": "閲覧権限のある資料にはこの情報が見つかりませんでした。**一般知識による回答**（社内資料外のため要確認）：",
    "ko": "접근 가능한 문서에서 이 정보를 찾을 수 없습니다. **일반 지식 기준 답변** (내부 문서 외 정보이므로 확인 필요):",
    "zh": "在您有权限查看的文档中未找到此信息。**基于通用知识**（非内部文档内容，请核实）：",
}
_LANG_NAME = {
    "vi": "Vietnamese",
    "en": "English",
    "fr": "French",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
}


_GENERIC_FILENAME_TOKENS = frozenset({
    "quy", "che", "nhan", "su", "phuc", "loi", "bao", "cao", "tai", "chinh", "marketing", "kien", "truc",
    "nen", "tang", "sla", "chien", "luoc", "thi", "truong", "dao", "tao", "noi", "hop", "dong", "van", "ban",
    "chinh", "sach", "huong", "dan", "dac", "ta", "ke", "hoach", "du", "an", "mau", "phien", "final", "draft",
    "report", "policy", "manual", "guide", "system", "platform", "document", "spec", "architecture", "version",
    "xlsx", "docx", "pdf", "md", "txt", "csv", "xls", "pptx", "company", "cong", "ty", "he", "thong", "lo", "trinh",
})


def _corpus_entity_tokens(corpus_names: list[str] | None) -> set[str]:
    """Trích các định danh riêng nổi bật từ tên tài liệu trong kho (vd. 'vietcore', 'novatech', 'paynhanh')."""
    if not corpus_names:
        return set()
    entities: set[str] = set()
    for name in corpus_names:
        stem = str(name or "").rsplit(".", 1)[0]
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9]{4,}", stem):
            low = tok.casefold()
            if low not in _GENERIC_FILENAME_TOKENS and not re.fullmatch(r"v\d+.*", low):
                if any(ch.isupper() for ch in tok[1:]) or tok[0].isupper():
                    entities.add(low)
    return entities


def doc_bound(query: str, named_documents: list[str] | None = None, corpus_names: list[str] | None = None) -> bool:
    """Câu hỏi gắn với tài liệu hoặc thực thể/doanh nghiệp nội bộ trong kho: chỉ được trả lời từ tài liệu."""
    if named_documents or _DOC_BOUND.search(query or ""):
        return True
    entities = _corpus_entity_tokens(corpus_names)
    if entities:
        q_tokens = {t.casefold() for t in re.findall(r"[A-Za-z0-9]{5,}", query or "")}
        if entities & q_tokens:
            return True
    # 10/12: viết tắt IN HOA ngắn trong tên tài liệu ("FPT", "ESG", "NIST") bị bỏ vì quy tắc ≥5 ký tự trên;
    # chỉ khớp khi câu hỏi cũng viết IN HOA để "ai", "rag" thường không bị coi là tên riêng
    acronyms = _corpus_acronyms(corpus_names)
    return bool(acronyms and acronyms & set(re.findall(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]{2,5}(?![A-Za-z0-9])", query or "")))


_ACRONYM_STOP = frozenset({"PDF", "DOCX", "XLSX", "CSV", "TXT", "DOC", "PPTX", "FINAL", "DRAFT", "BAN", "SCAN"})


def _corpus_acronyms(corpus_names: list[str] | None) -> set[str]:
    out: set[str] = set()
    for name in corpus_names or []:
        stem = str(name or "").rsplit(".", 1)[0]
        out.update(t for t in re.findall(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]{2,5}(?![a-z0-9])", stem.replace("_", " ").replace("-", " "))
                   if t not in _ACRONYM_STOP and not t[1:].isdigit())
    return out


_EXPLAIN_WHY = re.compile(r"\b(vì sao|tại sao|giải thích nguyên lý|why)\b", re.I)
_TOPIC_STOP = frozenset({
    "the", "con", "vay", "la", "gi", "nao", "nhung", "cac", "co", "khong", "cua", "cho", "trong", "ve", "va",
    "duoc", "nay", "mot", "bao", "nhieu", "hay", "voi", "khi", "thi", "de", "ai", "dau", "sao", "nhu", "lam",
    "gom", "phai", "can", "theo", "tu", "den", "minh", "toi", "ban", "hoi", "giup", "noi", "biet", "xem", "neu",
    "cach", "ngon", "tot", "dep", "nhanh", "ngan", "gon", "chi", "tiet", "tom", "tat", "giai", "thich", "nghia",
    "what", "which", "who", "where", "when", "why", "how", "is", "are", "was", "were", "the", "and", "for", "with",
    "about", "this", "that", "from", "into", "tell", "explain", "define", "mean", "does", "can",
})


def _fold_plain(text: str) -> str:
    import unicodedata
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()


def _detect_corpus_lang(chunks) -> str:
    sample = " ".join((getattr(c, "text", "") or "")[:300] for c in (chunks or [])[:4])
    vi_chars = len(re.findall(r"[ăâêôơưđàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]", sample, re.I))
    return "vi" if vi_chars >= 6 else "en"


_ASKS_FACT = re.compile(r"bao nhiêu|bao lâu|mấy|khi nào|bao giờ|mức|ngưỡng|thời hạn|số tiền|ai (duyệt|ký|chịu)|how (much|many|long)|when", re.I)


def asks_document_fact(query: str, has_evidence: bool) -> bool:
    """Câu hỏi con số/thời hạn/người của đúng chủ đề tài liệu: tài liệu không nêu thì nói không nêu.
    29/11: hỏi mức lương tổ trưởng, quy chế không có, hệ thống tự đưa "10-20 triệu" dưới nhãn kiến thức chung."""
    return has_evidence and bool(_ASKS_FACT.search(query or "")) and not _EXPLAIN.search(query or "")


def has_relevant_document_evidence(
    query: str,
    candidates: list,
    *,
    bound: bool,
    retrieval_trace: dict | None = None,
    query_lang: str | None = None,
) -> tuple[bool, str]:
    """Cổng kiểm định độ liên quan trước LLM cho chế độ sản phẩm (khắc phục lỗi nomic-embed-text cosine cao giả).

    Trả (is_relevant, reason):
    - bound=True (câu gắn trực tiếp với tài liệu/văn bản) luôn trả (True, 'doc_bound') để giữ fail-closed NO_EVIDENCE.
    - Truy vấn xuyên ngôn ngữ (query_lang != corpus_lang, vd. Anh/Nhật/Pháp trên tài liệu Việt) không loại bằng BM25.
    - Cùng ngôn ngữ: yêu cầu có tín hiệu khớp từ khóa/thực thể thực chất (bm25_max >= 2.2 HOẶC khớp tên tệp/tiêu đề/cụm 2 tiếng),
      tránh lôi cả kho tài liệu PayNhanh vào trả lời 'game lol là gì', 'Git Hub là gì', 'thủ đô nước Pháp là gì', 'cách nấu phở'.
    """
    if bound:
        return True, "doc_bound"
    if not candidates:
        return False, "no_candidates"
    # hỏi đích danh "Điều N" và đoạn tìm được có đúng tiêu đề Điều đó: câu hỏi về tài liệu, không phải câu phổ thông
    asked = set(re.findall(r"\b(?:điều|dieu|article)\s+(\d+)", query or "", re.I))
    if asked and any(asked & set(re.findall(r"(?mi)^[\s#*]*(?:điều|article)\s+(\d+)", c.text or "")) for c in candidates):
        return True, "article_locator"
    q_lang = query_lang or "vi"
    c_lang = _detect_corpus_lang(candidates)
    if q_lang != c_lang:
        return True, "cross_lingual_pass"

    from app.retrieval.hybrid import bm25_scores, headings, tokens as hybrid_tokens

    bm25_max = float((retrieval_trace or {}).get("bm25_max") or 0.0)
    if bm25_max <= 0.0:
        bm_map = bm25_scores(query, candidates)
        bm25_max = max(bm_map.values()) if bm_map else 0.0

    # Nếu BM25 đã vượt ngưỡng rõ ràng (>= 2.5) thì có khớp từ khóa thực sự trong tài liệu
    if bm25_max >= 2.5:
        return True, f"bm25_strong:{bm25_max:.2f}"

    # Kiểm tra sâu hơn trên vùng xám (0 < bm25_max < 2.5): khớp cụm 2 tiếng, tiêu đề mục, tên tệp hoặc thực thể riêng
    q_raw_words = [w for w in re.findall(r"[a-z0-9]+", _fold_plain(query)) if len(w) >= 2 and w not in _TOPIC_STOP]
    if not q_raw_words:
        return False, "no_topic_tokens"
    q_set = set(q_raw_words)
    q_bigrams = {f"{a}_{b}" for a, b in zip(q_raw_words, q_raw_words[1:])}
    # Nhận diện thực thể/từ đặc trưng có viết hoa hoặc số trong câu gốc (vd. GitHub, LoL, Pháp, Python, TT17)
    q_entities = {
        _fold_plain(tok)
        for tok in re.findall(r"\b(?:[A-ZÀ-Ỹ][A-Za-zÀ-ỹ0-9_-]{1,}|[A-Za-z]+\d+|\d+[A-Za-z]+)\b", query or "")
        if _fold_plain(tok) not in _TOPIC_STOP and len(_fold_plain(tok)) >= 2
    }

    best_overlap = 0
    bigram_hit = False
    title_or_heading_hit = False
    entity_hit = False
    for c in candidates[:6]:
        c_toks = set(hybrid_tokens(c.text))
        c_plain = {t for t in c_toks if "_" not in t}
        overlap = len(q_set & c_plain)
        if overlap > best_overlap:
            best_overlap = overlap
        if q_bigrams and (q_bigrams & c_toks):
            bigram_hit = True
        if q_entities and (q_entities & c_plain):
            entity_hit = True
        h_toks = set(hybrid_tokens(headings(c.text) + " " + (c.source_name or "")))
        h_plain = {t for t in h_toks if "_" not in t}
        distinctive_q = {t for t in q_set if len(t) >= 5 or any(ch.isdigit() for ch in t)}
        if (q_bigrams and (q_bigrams & h_toks)) or (distinctive_q & h_plain):
            title_or_heading_hit = True

    if bigram_hit or title_or_heading_hit:
        return True, f"structural_hit:bm25={bm25_max:.2f}"
    if entity_hit and bm25_max >= 1.6:
        return True, f"entity_hit:bm25={bm25_max:.2f}"
    if best_overlap >= 2 and bm25_max >= 1.8:
        return True, f"multi_token_hit:bm25={bm25_max:.2f}"
    return False, f"off_topic_low_lexical:bm25={bm25_max:.2f},overlap={best_overlap}"


_VOLATILE_TOPIC = re.compile(
    r"\b(luong toi thieu|luong co so|muc luong co so|thue (?:suat|thu nhap|gtgt|vat|tncn)|le phi|muc phat|tien phat|"
    r"ty gia|lai suat|gia vang|gia xang|gia dien|muc dong|bao hiem xa hoi|bhxh|bhyt|tro cap that nghiep|giam tru gia canh|"
    r"minimum wage|tax rate|exchange rate|interest rate)\b"
)
_VOLATILE_ASK = re.compile(r"\b(bao nhieu|muc|la gi|hien nay|hien hanh|moi nhat|nam (?:19|20)\d{2}|(?:19|20)\d{2}|how much|what is|current)\b")


def is_volatile_figure_question(text: str) -> bool:
    """Số liệu do Nhà nước/thị trường công bố, đổi theo thời gian: không trả lời bằng trí nhớ của mô hình."""
    q = _fold_plain(text or "")
    return bool(_VOLATILE_TOPIC.search(q) and _VOLATILE_ASK.search(q))


def volatile_refusal(lang: str, had_documents: bool) -> str:
    if lang != "vi":
        return ("Your documents do not contain this figure. Official figures such as wages, taxes, fees or rates change over time, "
                "so I will not answer from memory. Please upload the official source (decree, circular, announcement) and ask again.")
    head = "Tài liệu bạn gửi không có thông tin này." if had_documents else "Bạn chưa gửi tài liệu cho câu này."
    return (f"{head} Đây là số liệu do Nhà nước hoặc thị trường công bố và thay đổi theo thời gian (lương, thuế, phí, mức phạt, tỷ giá…), "
            "nên tôi không trả lời theo trí nhớ của mô hình để tránh đưa số sai. Hãy tải văn bản gốc (nghị định, thông tư, thông báo) "
            "lên rồi hỏi lại, tôi sẽ trích đúng con số kèm nguồn.")


def choose_source(query: str, evidence_count: int, *, bound: bool) -> str:
    if bound:
        return DOCUMENTS
    if evidence_count == 0:
        return GENERAL
    return BOTH if _EXPLAIN_WHY.search(query or "") else DOCUMENTS


def label(reply_language: str | None, had_documents: bool, *, in_org: bool = False) -> str:
    lang = reply_language if reply_language in _ORG_LABEL else "vi"
    if in_org and had_documents:
        return _ORG_LABEL[lang]
    return _LABEL[(lang, had_documents)]


async def answer_general(provider, question: str, metrics: RunMetrics, *, task_id: str = "T1", domain: str = "general",
                         role: str = "General Assistant", reply_language: str | None = None, had_documents: bool = False,
                         max_output_tokens: int | None = None, user_request: str | None = None, stream: bool = False,
                         in_org: bool = False, suppress_label: bool = False) -> TaskResult:
    """Trả lời bằng kiến thức chung của mô hình. Nhãn do mã gắn (không để mô hình tự quyết), không có trích dẫn."""
    lang = reply_language if reply_language in _LANG_NAME else "vi"
    if not suppress_label and is_volatile_figure_question(user_request or question):
        # 28/11: mô hình 4B trả "lương tối thiểu vùng I 2026: 1.500.000" (sai rất xa) → không đoán số do Nhà nước công bố
        return TaskResult(task_id=task_id, domain=domain, status="NO_EVIDENCE", answer=volatile_refusal(lang, had_documents),
                          missing_information=["volatile official figure not in documents"], source=GENERAL)
    lang_name = _LANG_NAME[lang]
    org_guard = (
        " Never claim that an internal project code, salary, or organization policy 'does not exist in reality'; "
        "simply note that it is not available in the accessible documents."
        if in_org else ""
    )
    system = (
        f"You are Trợ lý AI C27 of OrchestrIQ Studio (Role={role}). "
        "Never refer to yourself using internal prompt names or code identifiers. "
        "The user's documents do not cover this question, so answer naturally from well-established "
        "general knowledge. Be accurate, clear, and concise. If a fact is uncertain, depends on country or may have changed recently "
        "(laws, prices, versions), say so briefly instead of guessing. Never invent document citations, article numbers or exact figures. "
        "Do not say the answer comes from the user's documents. Do not mention internal task IDs." + org_guard + " "
        + (
            "Viết toàn bộ câu trả lời bằng tiếng Việt tự nhiên, kể cả khi mục tiêu việc viết bằng tiếng Anh."
            if lang == "vi"
            else f"Write the entire answer naturally and strictly in {lang_name}."
        )
    )
    context = f"USER REQUEST (full question, for context):\n{user_request[:2500]}\n\n" if user_request and user_request != question else ""
    user = (
        f"{context}QUESTION TO ANSWER:\n{question}\n\n"
        + ("Viết bằng tiếng Việt, dạng Markdown. " if lang == "vi" else f"Write strictly in {lang_name} as Markdown. ")
        # đo 23/11: prompt ép tiêu đề/mục làm mô hình 4B tự thêm chi tiết bịa ("thủ đô Úc là Sydney… theo Luật…"); câu đơn giản phải ngắn
        + ("Match the length to the question: a simple factual question gets 1-3 plain sentences with NO headings and no extra facts "
           "(population, laws, history) the user did not ask for. Only multi-part, how-to, comparison or planning requests get '### ' headings, "
           "numbered steps or a Markdown table (at most about 300 words). Code goes in fenced code blocks. "
           "Any number that needs calculating must be written ONLY as [[= expression ]] (digits, + - * / // and parentheses; powers as repeated "
           "multiplication, e.g. 100*1.06*1.06), also in the opening sentence; never write a computed result yourself, the system replaces it.")
        + ' Return JSON {"answer": "<Markdown answer>"}.'
    )
    structured = getattr(provider, "generate_structured", None)
    limit_ok = max_output_tokens is not None and getattr(provider, "supports_per_call_output_tokens", False)
    if callable(structured) and limit_ok:
        result = await structured(system=system, user=user, response_schema={"type": "object", "properties": {"answer": {"type": "string"}},
                                                                             "required": ["answer"], "additionalProperties": False},
                                  max_output_tokens=max_output_tokens, **(answer_streamer(provider) if stream else {}))
    else:
        result = await provider.generate(system=system, user=user)
    metrics.add_usage(result.usage)
    text = str(parse_answer_json(result.text).get("answer") or "").strip() or result.text.strip()
    text = apply_calc(clean(text))
    if not text:
        return TaskResult(task_id=task_id, domain=domain, status="NO_EVIDENCE", answer="", missing_information=["general answer was empty"],
                          source=GENERAL)
    out_text = text if suppress_label else f"{label(reply_language, had_documents, in_org=in_org)}\n\n{text}"
    if in_org and had_documents and lang == "vi" and not suppress_label:
        out_text += ("\n\n> Nếu tài liệu cần tìm thuộc phòng ban khác hoặc ở mức mật, bạn có thể xin quyền xem bằng cách gửi đơn ở "
                     "**Kết quả & công việc → Đơn từ** (loại Khác); trưởng đơn vị sẽ nhận thông báo để duyệt.")
    return TaskResult(task_id=task_id, domain=domain, status="COMPLETE", answer=out_text,
                      missing_information=[] if suppress_label else [GENERAL_MISSING], source=GENERAL)
