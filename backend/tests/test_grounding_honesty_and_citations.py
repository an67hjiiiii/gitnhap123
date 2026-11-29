"""Kiểm thử hồi quy vĩnh viễn cho lỗi:
1. Câu hỏi ngoài tài liệu ("Thế còn game lol là gì", "Git Hub là gì", "thủ đô nước Pháp là gì", "cách nấu phở")
   bị lọt cổng cosine 0.18, bị nối tiếp giả, bị gán nhãn "Đủ bằng chứng" và trích dẫn tràn lan 5/5 đoạn.
2. Siết chặt trích dẫn để không gắn cả kho chỉ vì trùng tên công ty/tên sổ tay.
"""
from __future__ import annotations

from app.core.citations import resolve_citations
from app.core.types import SourceChunk
from app.research.conversation_context import ConversationContext, resolve_follow_up
from app.research.knowledge_source import (
    DOCUMENTS,
    GENERAL,
    choose_source,
    doc_bound,
    has_relevant_document_evidence,
)
from app.research.pipeline import ResearchPipeline
from app.research.product_intents import is_simple_project_question
from app.retrieval.hybrid import fuse as hybrid_fuse
from app.retrieval.multilingual import build_product_bilingual_query, detect_language


def _paynhanh_chunks() -> list[SourceChunk]:
    parts = [
        "# 07 Sổ tay Kỹ sư Mới PayNhanh (PN-HR-07)\nChào mừng kỹ sư mới gia nhập đội ngũ phát triển PayNhanh.",
        "## 3. Công cụ\n- Mã nguồn: GitLab nội bộ, mỗi dịch vụ một kho.\n- Quản lý công việc: bảng Kanban theo sprint 2 tuần.\n- Bí mật: lấy qua Vault bằng tài khoản cá nhân, không lưu trong tệp .env.",
        "## 4. Quy chuẩn viết mã Python\n- Theo PEP 8, định dạng tự động bằng ruff format, độ dài dòng tối đa 100 ký tự.",
        "## 5. Quy trình quản lý mã nguồn PayNhanh\n- Nhánh tính năng: feature/PN-<số việc>-mo-ta-ngan.\n- Thông điệp commit: loai(pham vi): mo ta.\n- Quy trình gộp mã: không đẩy trực tiếp vào nhánh chính, yêu cầu gộp mã phải dưới 400 dòng thay đổi.",
        "## 6. Kiểm thử và triển khai PayNhanh\n- Chạy pytest cục bộ trước khi mở Merge Request trên GitLab nội bộ.",
    ]
    return [
        SourceChunk(f"src_a1b2c3d4_c000{i}", "src_a1b2c3d4", "07_So_tay_ky_su_moi_PayNhanh.md", txt, i, score=0.55)
        for i, txt in enumerate(parts)
    ]


def test_resolve_follow_up_does_not_chain_unrelated_standalone_definitions():
    ctx = ConversationContext(
        text="[USER] Git Hub là gì\n[ASSISTANT] GitHub là nền tảng lưu trữ mã nguồn...",
        last_user_request="Git Hub là gì",
        recent_user_requests=("Git Hub là gì",),
    )
    # Câu định nghĩa khái niệm mới độc lập -> KHÔNG được nối với "Git Hub là gì"
    assert resolve_follow_up("Thế còn game lol là gì", ctx) is None
    assert resolve_follow_up("Vậy còn Docker là gì?", ctx) is None
    assert resolve_follow_up("Còn thủ đô nước Pháp là gì", ctx) is None

    # Câu hỏi nối tiếp thực sự phụ thuộc câu trước -> VẪN nối bình thường
    ctx_hr = ConversationContext(
        text="[USER] Chính sách nghỉ phép 2026 quy định mấy ngày?",
        last_user_request="Chính sách nghỉ phép 2026 quy định mấy ngày?",
        recent_user_requests=("Chính sách nghỉ phép 2026 quy định mấy ngày?",),
    )
    assert resolve_follow_up("Còn làm thêm cuối tuần thì sao?", ctx_hr) is not None
    assert resolve_follow_up("Thế còn điều kiện thì sao?", ctx_hr) is not None


def test_relevance_gate_blocks_off_topic_queries_despite_high_dense_cosine():
    chunks = _paynhanh_chunks()
    off_topic = [
        "Thế còn game lol là gì",
        "game lol là gì",
        "Git Hub là gì",
        "thủ đô nước Pháp là gì",
        "cách nấu phở bò ngon",
        "AI là gì",
    ]
    for q in off_topic:
        _, trace = hybrid_fuse(q, chunks, [c.chunk_id for c in chunks], top_k=5)
        rel, reason = has_relevant_document_evidence(
            q, chunks, bound=False, retrieval_trace=trace, query_lang="vi"
        )
        assert rel is False, f"Off-topic query {q!r} wrongly passed relevance gate ({reason})"

    on_topic = [
        "quy trình gộp mã dưới bao nhiêu dòng",
        "lấy bí mật qua công cụ nào",
        "quy chuẩn viết mã Python là gì",
        "GitLab dùng để làm gì trong PayNhanh",
        "nhánh tính năng đặt tên theo mẫu nào",
    ]
    for q in on_topic:
        _, trace = hybrid_fuse(q, chunks, [c.chunk_id for c in chunks], top_k=5)
        rel, reason = has_relevant_document_evidence(
            q, chunks, bound=False, retrieval_trace=trace, query_lang="vi"
        )
        assert rel is True, f"On-topic query {q!r} wrongly blocked ({reason})"

    # Cross-lingual (EN/JA trên tài liệu VI) không bị loại oan bởi BM25
    rel_en, _ = has_relevant_document_evidence(
        "What is the maximum line length for Python formatting?",
        chunks,
        bound=False,
        retrieval_trace={"bm25_max": 0.0},
        query_lang="en",
    )
    assert rel_en is True

    # Câu doc_bound luôn giữ nguyên để đi fail-closed NO_EVIDENCE (không rơi sang kiến thức chung)
    rel_bound, _ = has_relevant_document_evidence(
        "Theo Sổ tay PayNhanh, game lol là gì?",
        chunks,
        bound=True,
        retrieval_trace={"bm25_max": 0.0},
        query_lang="vi",
    )
    assert rel_bound is True


def test_choose_source_no_longer_forces_both_on_simple_la_gi():
    assert choose_source("game lol là gì", 0, bound=False) == GENERAL
    assert choose_source("quy chuẩn viết mã Python là gì", 3, bound=False) == DOCUMENTS
    assert choose_source("Theo Sổ tay PayNhanh, mức lương là gì?", 0, bound=True) == DOCUMENTS


def test_resolve_citations_prunes_generic_company_name_spam_chunks():
    chunks = _paynhanh_chunks()
    # Mô hình trả lời đúng về "ruff format, độ dài dòng tối đa 100 ký tự" (chỉ thuộc c0002),
    # nhưng bị cite thừa cả 5/5 đoạn của PayNhanh -> phải tỉa còn đúng c0002!
    ans = "Quy chuẩn viết mã Python tại PayNhanh tuân theo PEP 8, định dạng tự động bằng ruff format với độ dài dòng tối đa 100 ký tự [src_a1b2c3d4_c0002]."
    valid, invalid = resolve_citations(
        [c.chunk_id for c in chunks],
        chunks,
        ans,
        allow_grounded_fallback=True,
    )
    assert invalid == []
    assert "src_a1b2c3d4_c0002" in valid
    assert len(valid) <= 2, f"Expected tight citations, got {valid}"


def test_bilingual_vietnamese_lookup_ranks_english_lecture_instructor_first():
    # Mô phỏng đúng kho trong ảnh chụp của người dùng: Lecture 7 nhiễu đứng đầu vector, Lecture 1 c0000 chứa thông tin giảng viên
    lec7 = [
        SourceChunk(
            f"src_lec7_c000{i}",
            "src_lec7",
            "Lecture 7 - IntroductionToAvailability.pdf",
            f"Lecture 7 Software Architectures Availability Tactic {i}. Monitoring heartbeat ping echo recovery fault detection.",
            i,
            score=0.72,
        )
        for i in range(6)
    ]
    lec1 = [
        SourceChunk(
            "src_lec1_c0000",
            "src_lec1",
            "Lecture 1 - Introduction.pdf",
            "Software Architectures\nCourse Introduction and Overview\n2\n• Name: Nguyen Van Mau\n• Email: mau@example.com\n• Phone: 0900 000 000\n• Office Address: International school, 2th floor, so 1 duong Mau\n• Home Address: so 2 duong Mau\nIntroductions - 1",
            0,
            score=0.45,
        ),
        SourceChunk(
            "src_lec1_c0001",
            "src_lec1",
            "Lecture 1 - Introduction.pdf",
            "Agenda: Motivating examples, Architectural alignment, What is software architecture, Course objectives.",
            1,
            score=0.40,
        ),
    ]
    chunks = [*lec7, *lec1]
    pipe = ResearchPipeline(source_store=None, run_store=None)
    paraphrases = [
        "Thông tin giảng viên môn học",
        "Giảng viên môn này là ai?",
        "Email và văn phòng giảng viên",
        "Theo slide bài giảng, giảng viên môn Software Architectures tên là gì, email và địa chỉ văn phòng ở đâu?",
    ]
    for q in paraphrases:
        trace: dict = {}
        out = pipe._retrieve_hybrid(q, [], chunks, top_k=6, min_score=0.18, source_ids=None, trace=trace)
        assert out[0].chunk_id == "src_lec1_c0000", f"{q!r} ranked {out[0].chunk_id} instead of src_lec1_c0000"
        assert float(trace.get("bm25_max") or 0.0) > 0.0
        assert build_product_bilingual_query(q, target_lang="en")


def test_short_lookup_noun_phrase_is_simple_question_and_no_upgrade_hint():
    assert is_simple_project_question("Thông tin giảng viên môn học", ["education"]) is True
    assert is_simple_project_question("Email giảng viên", ["education"]) is True
    assert is_simple_project_question("Quy chuẩn viết mã Python", ["software"]) is True
    assert is_simple_project_question("Phân tích và so sánh rủi ro kiến trúc microservices với monolith", ["software", "finance"]) is False
    assert is_simple_project_question("Thiết kế kiến trúc hệ thống quản lý bệnh viện", ["software"]) is False


def test_doc_bound_recognizes_slide_and_lecture():
    assert doc_bound("Theo slide bài giảng, giảng viên tên là gì?") is True
    assert doc_bound("Trong giáo trình này có quy định gì về đánh giá?") is True


def test_cross_lingual_off_topic_still_blocked():
    lec1 = [
        SourceChunk(
            "src_lec1_c0000",
            "src_lec1",
            "Lecture 1 - Introduction.pdf",
            "Software Architectures Course Introduction and Overview Name Nguyen Van Mau Email mau@example.com",
            0,
            score=0.55,
        )
    ]
    rel, reason = has_relevant_document_evidence(
        "League of Legends video game",
        lec1,
        bound=False,
        retrieval_trace={"bm25_max": 0.0},
        query_lang="en",
    )
    assert rel is False, f"Expected off-topic translated query to be blocked, got {reason}"


def test_detect_language_does_not_false_trigger_vi_on_english_substrings():
    assert detect_language("Who is the course instructor and what is their email?") == "en"
    assert detect_language("What is the availability and school office address?") == "en"
    assert detect_language("Thông tin giảng viên môn học") == "vi"


def test_answer_vanilla_trims_tail_chunks_before_overflowing_num_ctx():
    import asyncio
    from app.core.types import RunMetrics, Usage
    from app.research.vanilla import _count_prompt_tokens, answer_vanilla

    captured = {}

    class CtxProvider:
        name = "ollama"
        model = "qwen3:4b"
        effective_num_ctx = 4096
        supports_per_call_output_tokens = True

        async def generate_grounded(self, *, system, user, evidence_ids, **_kw):
            captured["system"] = system
            captured["user"] = user
            captured["evidence_ids"] = list(evidence_ids)
            return type(
                "R",
                (),
                {
                    "text": '{"status":"COMPLETE","answer":"LinkedIn: 13.6 ms [c0].","citations":["c0"],"missing_information":[]}',
                    "usage": Usage(input_tokens=1500, output_tokens=20),
                },
            )()

    # 9 đoạn dài ~4.400 token vượt num_ctx=4096 nếu gửi hết -> phải giữ đoạn đầu c0, c1 và cắt bớt đoạn đuôi
    long_filler = "distributed consistency eventual architecture benchmark replication " * 70
    evs = [
        SourceChunk(
            f"c{i}",
            "s9",
            "Lecture 9.pdf",
            f"Slide {i}: LinkedIn 13.6 ms. {long_filler}" if i == 0 else f"Slide {i}: {long_filler}",
            i,
            score=0.9 - i * 0.05,
        )
        for i in range(9)
    ]
    res = asyncio.run(
        answer_vanilla(
            CtxProvider(),
            "Thời gian đạt nhất quán LinkedIn?",
            evs,
            RunMetrics(),
            reply_language="vi",
            product=True,
        )
    )
    assert res.status == "COMPLETE"
    assert captured["evidence_ids"][:2] == ["c0", "c1"]
    assert len(captured["evidence_ids"]) < 9
    assert _count_prompt_tokens(captured["system"] + "\n" + captured["user"]) <= 4096 - 768


def test_source_focus_strict_single_doc_does_not_inject_other_lectures():
    lec9 = [
        SourceChunk("s9_c0000", "s9", "Lecture 9 - Introduction to Big Data.pdf", "Software Architecture Introduction to Big Data", 0, score=0.4),
        SourceChunk("s9_c0011", "s9", "Lecture 9 - Introduction to Big Data.pdf", "48 Results LinkedIn 99.9% consistent within 13.6 ms and 1.63 ms on SSDs. Yammer 99.9% consistent at 202ms.", 11, score=0.8),
        SourceChunk("s9_c0012", "s9", "Lecture 9 - Introduction to Big Data.pdf", "49 Results II Amazon Simple DB 500 ms. Amazon's S3 Up to 12 seconds. Cassandra 200 ms.", 12, score=0.82),
    ]
    lec8 = [
        SourceChunk("s8_c0015", "s8", "Lecture 8 - Scalability.pdf", "72 Consistency CAP Theorem network partition availability consistency.", 15, score=0.9),
    ]
    pipe = ResearchPipeline(source_store=None, run_store=None)
    trace: dict = {}
    found = pipe._retrieve_candidates(
        "Theo số liệu trong Lecture 9, thời gian đạt nhất quán của LinkedIn, Yammer, Amazon SimpleDB, Amazon S3, và Cassandra là bao nhiêu?",
        [*lec9, *lec8],
        top_k=6,
        min_score=0.18,
        source_ids=["s9", "s8"],
        fallback_trace=trace,
        hybrid=True,
    )
    assert trace.get("source_focus") == ["s9"]
    assert trace.get("source_focus_strict") is True
    assert {c.source_id for c in found} == {"s9"}
    assert {"s9_c0011", "s9_c0012"} <= {c.chunk_id for c in found[:2]}


def test_source_focus_multi_lecture_and_whole_corpus():
    from app.retrieval.source_focus import focus_sources

    chunks = [
        SourceChunk("s4_c0", "s4", "Lecture 4 - ArchStructures.pdf", "Modifiability Tactics", 0),
        SourceChunk("s5_c0", "s5", "Lecture 5 - Modifiability.pdf", "Encapsulation", 0),
        SourceChunk("s7_c0", "s7", "Lecture 7 - IntroductionToAvailability.pdf", "Availability 99.99%", 0),
        SourceChunk("s9_c0", "s9", "Lecture 9 - Introduction to Big Data.pdf", "Eventual Consistency", 0),
    ]
    all_sids = ["s4", "s5", "s7", "s9"]
    # Nhắc Lecture 4, Lecture 5, Lecture 7 (dù Lecture 4 lặp 2 lần) phải giữ đủ cả 3 tài liệu
    multi = focus_sources(
        "Đối chiếu Lecture 7 với Lecture 4 Slide 40, Lecture 4 Slide 39 và Lecture 5 Slide 36",
        chunks,
        all_sids,
    )
    assert set(multi or []) == {"s4", "s5", "s7"}
    # Câu hỏi nhắc "toàn bộ 9 slide bài giảng" không được thu hẹp kho
    assert focus_sources("Chỉ dựa trên 9 slide bài giảng được cung cấp, tìm Amdahl's Law", chunks, all_sids) is None


def test_execute_task_trims_tail_chunks_before_overflowing_num_ctx():
    import asyncio
    from app.core.types import RunMetrics, Task, Usage
    from app.research.vanilla import _count_prompt_tokens
    from app.research.worker import execute_task

    captured = {}

    class CtxWorkerProvider:
        name = "ollama"
        model = "qwen3:4b"
        effective_num_ctx = 4096
        supports_per_call_output_tokens = True

        async def generate_grounded(self, *, system, user, evidence_ids, **_kw):
            captured["system"] = system
            captured["user"] = user
            captured["evidence_ids"] = list(evidence_ids)
            return type(
                "R",
                (),
                {
                    "text": '{"status":"COMPLETE","answer":"99.99% = 52 phút [c0].","citations":["c0"],"missing_information":[]}',
                    "usage": Usage(input_tokens=1600, output_tokens=20),
                },
            )()

    filler = "availability redundancy mtbf mttr replication eventual consistency " * 70
    evs = [
        SourceChunk(
            f"c{i}",
            "s7",
            "Lecture 7.pdf",
            f"Slide 6: 99.99% 52 minutes/year. {filler}" if i == 0 else f"Slide {i}: {filler}",
            i,
            score=0.95 - i * 0.05,
        )
        for i in range(8)
    ]
    res = asyncio.run(
        execute_task(
            CtxWorkerProvider(),
            Task(task_id="T1", goal="Tính downtime/năm ở mức 99.99%", domain="software"),
            evs,
            RunMetrics(),
            reply_language="vi",
            product=True,
            user_request="Tính downtime/năm ở mức 99.99% cho 24/7 và 9am-5pm?",
        )
    )
    assert res.status == "COMPLETE"
    assert captured["evidence_ids"][:2] == ["c0", "c1"]
    assert len(captured["evidence_ids"]) < 8
    assert _count_prompt_tokens(captured["system"] + "\n" + captured["user"]) <= 4096 - 300


def test_source_focus_ignores_common_english_topics_like_context_and_bilingual_avoids_noise():
    from app.retrieval.multilingual import build_product_bilingual_query
    from app.retrieval.source_focus import focus_sources

    chunks = [
        SourceChunk("s3_c0", "s3", "Lecture 3 - Organizational Context.pdf", "Organizational Context Drivers", 0),
        SourceChunk("s7_c0", "s7", "Lecture 7 - IntroductionToAvailability.pdf", "Software Architecture Availability", 0),
    ]
    q8 = (
        "AT&T network failure context 1990s Knight Capital trading system failure 2012 "
        "So sánh sự cố AT&T và Knight Capital về bối cảnh và Feature Toggle"
    )
    assert focus_sources(q8, chunks, ["s3", "s7"]) is None

    exp = build_product_bilingual_query(
        "dự phòng trong bài giảng thông thường; Nghĩa vụ: kiểm tra điều khoản",
        target_lang="en",
    )
    assert "redundancy" in exp
    assert "syllabus" not in exp
    assert "introduction" not in exp
    assert "office" not in exp
    assert "bonus" not in exp
    assert "obligation" not in exp
