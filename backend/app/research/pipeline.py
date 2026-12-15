from __future__ import annotations
import logging
import asyncio
import threading
import os
from contextvars import ContextVar
import unicodedata
import re
from itertools import zip_longest
import time

import httpx
import uuid
from dataclasses import asdict, replace
from datetime import datetime, timezone
from app.core.answer_checks import bracket_chunk_ids, expand_cross_refs, fix_doc_by_value, name_lettered_sections, fix_doc_numbers, fix_law_numbers, numbers, only_gap, unfounded_no, restore_units, strip_question_echo, _verified_arithmetic_results
from app.core.config import RuntimeConfig
from app.core.graph import topological_order, validate_tasks
from app.core.telemetry import cpu_busy_percent, cpu_times, model_rss_mb, process_rss_mb, gpu_memory_mb
from app.core.types import SourceChunk, Task, TaskPlan, TaskResult, RunMetrics
from app.providers.factory import get_provider
from app.research.context_controller import ContextController
from app.research.provenance import build_provenance
from app.research.token_context import TokenContextController, context_policy, plan_task_budgets
from app.research.conversation_context import _ENTITY_CODE_RE, ConversationContext, resolve_follow_up
from app.research.plan_anchoring import anchor_and_verify
from app.research.decomposer import (
    canonicalize_task_plan,
    detect_domains,
    PLANNER_SEMANTICS_VERSION,
    TASK_PLAN_PROMPT_VERSION,
    _safe_warning,
    build_semantic_task_plan_repair_prompt,
    decompose_plan,
    generate_task_plan,
    parse_task_plan_output,
    understand_request,
)
from app.research.normalizer import normalize_tasks
from app.research.obligation_concern_extraction import extract_obligations_and_concerns
from app.research.product_intents import (
    is_library_question,
    is_simple_project_question,
    library_answer,
    product_help_response,
    source_answer,
)
from app.research.effective_docs import add_version_note, current_versions
from app.research.version_answer import answer as version_answer, is_version_compare_question, pick_pair
from app.ingestion.doc_type import DOC_TYPES
from app.research.plan_verification import (
    decide_repair,
    validate_repaired_plan,
    verify_task_plan,
)
from app.research.planning_retrieval import PlanningRetriever, PLANNING_SCORER_VERSION
from app.research.agent_selection import PACK_DESCRIPTIONS, forced_selection, select_agents
from app.research.cancellation import RunCancelledError, register_run, unregister_run
from app.research.checkpoint import commit_task_checkpoint, save_run_snapshot
from app.research.input_normalizer import normalize_user_input
from app.research.attribution import attach_sources, attribution_enabled
from app.research.reviewer import annotate, review_answer, reviewer_enabled, reviewer_revise_enabled, revision_note
from app.research.agent_tools import TOOL_SEARCH_CHUNKS, agent_tools_enabled, status_rank, tool_query
from app.research.knowledge_source import asks_document_fact, BOTH, BOTH_HINT, GENERAL, _detect_corpus_lang, answer_general, choose_source, doc_bound, has_relevant_document_evidence, is_direct_general_or_meta, label as knowledge_label
from app.research.registry import OFFICE_PACK, SELECTION_PACKS, active_domains, active_pack, active_pack_name, profile, use_pack, use_work_context
from app.research.worker import execute_task
from app.research.progress import emit
from app.research.synthesizer import synthesize
from app.research.vanilla import CURRENT_QUESTION_MARK, answer_vanilla
from app.retrieval.text import retrieve, apply_token_budget, estimate_tokens, terms
from app.retrieval.source_focus import asks_other_kind, focus_sources, has_same_family_for_years
from app.retrieval.hybrid import POOL as HYBRID_POOL, continue_articles, fuse as hybrid_fuse
from app.retrieval.multilingual import RetrievalQueryVariant, build_product_bilingual_query, build_query_variants, detect_language
from app.storage.source_store import SourceStore
from app.storage.run_store import RunStore

_log = logging.getLogger(__name__)
# 12/12: 20.000 token chỉ đủ lập kế hoạch + 2 việc (đo: O02 hết ở 26.431 token, việc thứ 3 bị bỏ); chỉ dùng cho ô chat sản phẩm
PRODUCT_RUN_TOKEN_FLOOR = int(os.getenv("PRODUCT_RUN_TOKEN_FLOOR", "40000"))


def budget_skipped_results(ordered, completed) -> list[TaskResult]:
    """12/12 (demo O02): vượt ngân sách thì các việc còn lại từng bị bỏ im lặng mà lượt vẫn báo COMPLETE;
    trả kết quả NO_EVIDENCE ghi rõ việc chưa xử lý để bước tổng hợp nói ra và trạng thái lượt không còn COMPLETE."""
    return [TaskResult(task_id=t.task_id, domain=t.domain, status="NO_EVIDENCE",
                       answer=f"Chưa xử lý việc này (\"{str(t.goal or '')[:160]}\") vì lượt đã dùng hết ngân sách token.",
                       missing_information=["chưa chạy: hết ngân sách token của lượt"])
            for t in ordered if t.task_id not in completed]

CONDITIONS = {"A", "B", "C", "C-P", "C-N", "C-O"}
# truy xuất (nhúng câu hỏi qua HTTP đồng bộ, chỉ mục vector nhúng) chạy ở luồng phụ trong ô chat sản phẩm để không giữ vòng lặp
# sự kiện (đo 23/11: sự kiện tới trình duyệt muộn tới 5 s); khóa để hai việc con song song không gọi chỉ mục cùng lúc
_RETRIEVE_LOCK = threading.Lock()
_LEXICAL_FALLBACK_FILLERS = frozenset(
    {"what", "which", "who", "where", "when", "why", "how", "doe", "do", "did", "use", "used", "dùng", "gì"}
)
_REFORMAT_PREV_RE = re.compile(
    r"(?:viết\s+lại|trình\s+bày\s+lại|chuyển|tóm\s+tắt\s+lại|rút\s+gọn|ngắn\s+lại|dịch)\s+"
    r"(?:câu|phần|đoạn|nội\s+dung|câu\s+trả\s+lời)?\s*(?:vừa\s+rồi|ở\s+trên|trên|đó|này|lúc\s+nãy|một\s+nửa)"
    r"|(?:rewrite|reformat|shorten|summarize|translate)\s+(?:the\s+)?(?:previous|last|above)\s+(?:answer|response|message)",
    re.IGNORECASE,
)
_CORRECTION_TURN_RE = re.compile(
    r"\b(?:nhầm\s+rồi|chứ\s+không\s+phải|không\s+phải\s+\d|sửa\s+(?:lại\s+)?thành|đổi\s+(?:lại\s+)?thành|tính\s+lại|đính\s+chính)\b",
    re.IGNORECASE,
)
_STRICT_JSON_RE = re.compile(
    r"(?:đúng\s+1\s+khối\s+json|chỉ\s+trả(?:\s+về|\s+lời)?\s+json|khối\s+json\s+hợp\s+lệ|valid\s+json\s+only|return\s+only\s+json)",
    re.IGNORECASE,
)
_MULTI_DOC_SIGNAL_RE = re.compile(
    r"\b(?:so\s+sánh|đối\s+chiếu|mâu\s+thuẫn|kết\s+hợp|toàn\s+bộ|tất\s+cả|từng|giữa|cùng\s+với|"
    r"các\s+cv|ứng\s+viên|phụ\s+lục|hồ\s+sơ|runbook|log\s+sự\s+cố|đề\s+cương|slide|"
    r"compare|comparison|across|conflict|contradict|combine|all)\b",
    re.IGNORECASE,
)


def _ensure_source_coverage(
    query: str,
    found: list[SourceChunk],
    all_chunks: list[SourceChunk],
    top_k: int,
    trace: dict | None = None,
) -> list[SourceChunk]:
    """Đảm bảo mọi tài liệu liên quan (2..8 nguồn) đều có ít nhất 1 đoạn đại diện khi đối chiếu đa tài liệu."""
    if not all_chunks or (trace and trace.get("source_focus_strict")):
        return found
    by_src: dict[str, list[SourceChunk]] = {}
    for ch in all_chunks:
        by_src.setdefault(ch.source_id, []).append(ch)
    if not (2 <= len(by_src) <= 8):
        return found
    if len(by_src) > 6 and not _MULTI_DOC_SIGNAL_RE.search(query or ""):
        return found
    present_sids = {c.source_id for c in found}
    missing_sids = [sid for sid in by_src if sid not in present_sids]
    if not missing_sids:
        return found
    from app.retrieval.hybrid import bm25_scores

    pool = [c for sid in missing_sids for c in by_src[sid]]
    multi = bool(_MULTI_DOC_SIGNAL_RE.search(query or ""))
    # 10/12: chấm chung với các đoạn đã tìm để so được điểm; câu không nêu nhiều tài liệu chỉ đệm nguồn có đoạn khớp ngang
    # đoạn tốt nhất (trước đây mọi tài liệu khác trong kho 2–6 nguồn đều bị chèn một đoạn, kéo ESG vào câu hỏi BCTN)
    bm = bm25_scores(query or "", pool if multi else [*pool, *found])
    floor = 0.0 if multi else 0.6 * max((bm.get(c.chunk_id, 0.0) for c in found), default=0.0)
    out = list(found)
    seen_cids = {c.chunk_id for c in out}
    pinned = list((trace or {}).get("source_coverage_pinned") or [])
    for sid in missing_sids:
        best = max(by_src[sid], key=lambda c: (bm.get(c.chunk_id, 0.0), -c.index))
        if not multi and bm.get(best.chunk_id, 0.0) < floor:
            continue
        if best.chunk_id not in seen_cids:
            out.append(SourceChunk(**{**best.__dict__, "score": bm.get(best.chunk_id, 0.0) or best.score or 0.01}))
            seen_cids.add(best.chunk_id)
            if best.chunk_id not in pinned:
                pinned.append(best.chunk_id)
    if trace is not None and pinned:
        trace["source_coverage_pinned"] = pinned
    cap = min(12, max(top_k, len(by_src) + 3))
    return out[:cap]
def _pin_named_document_content(
    query: str, found: list[SourceChunk], all_chunks: list[SourceChunk], trace: dict, per_source: int = 2
) -> list[SourceChunk]:
    """Câu nêu ≥2 số hiệu văn bản: mỗi văn bản trong source_focus giữ `per_source` đoạn khớp nội dung nhất (BM25 trên
    câu đã bỏ số hiệu), để bảng mức lương không thua các đoạn "thay thế Nghị định 74/2024…" chỉ nhờ trùng số hiệu."""
    focus = list(trace.get("source_focus") or [])
    # 09/12 (X13): câu so sánh hai văn bản gọi theo năm ("Luật GDĐT 2005 và 2023") cũng cần đoạn của từng văn bản
    comparing = bool(re.search(r"\b(?:so sánh|đối chiếu|khác nhau|compare|versus|vs\.?)\b", query or "", re.I))
    if len(focus) < 2 or (len(set(_DOC_NUMBER_IN_QUERY.findall(query or ""))) < 2 and not comparing):
        return found
    from app.retrieval.hybrid import bm25_scores

    content = " ".join(_DOC_NUMBER_IN_QUERY.sub(" ", query).split())
    out, seen = list(found), {c.chunk_id for c in found}
    pinned = list(trace.get("source_coverage_pinned") or [])
    for sid in focus:
        pool = [c for c in all_chunks if c.source_id == sid]
        bm = bm25_scores(content, pool)
        for best in sorted(pool, key=lambda c: (-bm.get(c.chunk_id, 0.0), c.index))[:per_source]:
            if bm.get(best.chunk_id, 0.0) <= 0:
                continue
            if best.chunk_id not in seen:
                out.append(SourceChunk(**{**best.__dict__, "score": bm[best.chunk_id]}))
                seen.add(best.chunk_id)
            if best.chunk_id not in pinned:
                pinned.append(best.chunk_id)
    if pinned:
        trace["source_coverage_pinned"] = pinned
    return out


def _pin_year_table_rows(query: str, found: list[SourceChunk], all_chunks: list[SourceChunk], trace: dict, limit: int = 2,
                         label_query: str | None = None) -> list[SourceChunk]:
    """Câu hỏi nêu năm + nhãn dòng bảng ("lương tối thiểu vùng I năm 2026"): ghim đoạn có dòng bảng đó của văn bản mang năm ấy.
    09/12: câu tính lương S3 (Hỏi nhanh) lấy 10 đoạn nhưng thiếu bảng "Vùng I 5.310.000" của NĐ 293 (tệp …_2026) nên trả "không có thông tin"."""
    from app.core.answer_checks import matching_table_rows

    years = set(re.findall(r"\b(?:19|20)\d{2}\b", query or ""))
    if not years:
        return found
    seen = {c.chunk_id for c in found}
    # năm áp dụng trong tên tệp, bỏ năm thuộc số hiệu ("399-2026-ND-CP_…_2027" là văn bản cho năm 2027, không phải 2026)
    def doc_years(c: SourceChunk) -> set[str]:
        return set(re.findall(r"(?:19|20)\d{2}", re.sub(r"\d+-(?:19|20)\d{2}", " ", c.source_name or "")))

    focus = set(trace.get("source_focus") or [])
    # 10/12: tài liệu đang tập trung đã mang năm đó (BCTN FPT 2025) thì không ghim bảng của tài liệu khác cùng năm (ESG 2025);
    # chưa mang (câu "Theo BLLĐ 2019 … lương tối thiểu năm 2026", R1 S3R1) thì vẫn ghim văn bản của năm ấy
    focus_years = {y for c in all_chunks if c.source_id in focus for y in doc_years(c)}
    hits = [c for c in all_chunks if c.chunk_id not in seen
            and (hit_years := years & doc_years(c))
            and (c.source_id in focus or not (hit_years & focus_years))
            and matching_table_rows(label_query or query, c.text)]
    if not hits:
        return found
    hits = sorted(hits, key=lambda c: (c.source_id, c.index))[:limit]
    trace["source_coverage_pinned"] = list(dict.fromkeys([*(trace.get("source_coverage_pinned") or []), *(c.chunk_id for c in hits)]))
    return [*found[:1], *hits, *found[1:]]


_PAGE_MARK_AT = re.compile(r"^\s*\[(?:Trang|Page|Slide)\s+(\d+)\]")
_ARTICLE_HEAD = re.compile(r"(?m)^\s*(?:\[(?:Trang|Page)\s+\d+\]\s*)?(?:#{1,6}\s*)?Điều\s+(\d{1,3})\s*[.:]")


def _annotate_locators(chunks: list[SourceChunk], all_chunks: list[SourceChunk]) -> list[SourceChunk]:
    """Gắn trang (kế thừa từ đoạn trước như nút xem trang) và Điều đang hiệu lực cho đoạn đưa vào lời nhắc.
    10/12 (bộ HV, chấm khắt khe): đoạn giữa Điều 12 không có chữ "Điều 12" nên mô hình tự đặt "Điều 13"; đoạn không có mốc
    "[Trang N]" thì lời nhắc không có trang nên mô hình ghi trang của đoạn khác."""
    want = {c.source_id for c in chunks}
    info: dict[str, tuple[int | None, list[str]]] = {}
    by_src: dict[str, list[SourceChunk]] = {}
    for c in all_chunks:
        if c.source_id in want:
            by_src.setdefault(c.source_id, []).append(c)
    for sid, seq in by_src.items():
        page, art = None, None
        for c in sorted(seq, key=lambda x: x.index):
            m = _PAGE_MARK_AT.match(c.text or "")
            page = int(m.group(1)) if m else page
            heads = _ARTICLE_HEAD.findall(c.text or "")
            starts_with_head = bool(heads) and bool(re.match(r"\s*(?:\[(?:Trang|Page)\s+\d+\]\s*)?(?:#{1,6}\s*)?Điều\s+\d", c.text or ""))
            arts = ([] if (starts_with_head or art is None) else [art]) + heads
            info[c.chunk_id] = (page, list(dict.fromkeys(arts))[:4])
            art = heads[-1] if heads else art
    out = []
    for c in chunks:
        page, arts = info.get(c.chunk_id, (None, []))
        prov = dict(c.provenance or {})
        if page and not prov.get("page_start"):
            prov["page_inherited"] = page
        if arts:
            prov["articles_in_effect"] = arts
        out.append(replace(c, provenance=prov) if prov != (c.provenance or {}) else c)
    return out


def _pin_code_rows(query: str, found: list[SourceChunk], all_chunks: list[SourceChunk], trace: dict, limit: int = 3) -> list[SourceChunk]:
    """Câu hỏi nêu "mã N" (mã ngành, mã học phần): ghim đoạn có dòng bảng đúng mã đó (chịu lỗi đọc chữ phần ngoặc).
    10/12 (HV26 trên máy chủ): "102(VJJ)" bị đọc thành "102(VI])" nên tìm kiếm không thấy, trả "Không có thông tin"."""
    from app.core.answer_checks import _ROW_CODE, _find_code_row, order_items
    codes = list(dict.fromkeys(m.group(1).replace(" ", "") for m in _ROW_CODE.finditer(query or "")))
    # 12/12: danh sách mua nhiều nhóm hàng nằm ở nhiều bảng giá; ghim đủ các bảng có món được hỏi
    bought = {code for _q, code, *_ in order_items(query, "\n".join(c.text or "" for c in all_chunks if "|" in (c.text or "")))}
    if bought:
        have = {c.chunk_id for c in found}
        tables = [c for c in all_chunks if c.chunk_id not in have and re.search(r"(?i)đơn giá|giá bán", c.text or "")
                  and any(re.search(rf"(?m)^[ \t|]*{re.escape(code)}\s*\|", c.text or "") for code in bought)]
        if tables:
            trace["source_coverage_pinned"] = list(dict.fromkeys([*(trace.get("source_coverage_pinned") or []), *(c.chunk_id for c in tables)]))
            found = [*found, *tables[:4]]
    if not codes:
        return found
    seen = {c.chunk_id for c in found}
    hits: list[SourceChunk] = []
    for code in codes[:4]:
        for c in all_chunks:
            lines = [ln for ln in (c.text or "").splitlines() if ln.count("|") >= 2]
            if lines and _find_code_row(code, lines):
                if c.chunk_id not in seen:
                    hits.append(c)
                    seen.add(c.chunk_id)
                break  # đoạn đầu tiên khớp; mã thường chỉ xuất hiện một lần trong bảng
    hits = hits[:limit]
    if not hits:
        return found
    trace["source_coverage_pinned"] = list(dict.fromkeys([*(trace.get("source_coverage_pinned") or []), *(c.chunk_id for c in hits)]))
    return [*found, *hits]


def _lead_order_prices(goal: str, query: str, found: list[SourceChunk], all_chunks: list[SourceChunk], trace: dict) -> list[SourceChunk]:
    """Việc tính báo giá: đưa các đoạn bảng giá của mọi món lên đầu để trần token không cắt mất.
    13/12: đoạn giá Ghim bấm bị cắt, mã không tính được và mô hình tự đặt giá (6.930.000 thay vì 5.180.000)."""
    from app.core.answer_checks import _ORDER_ASK, order_price_chunks

    lead = order_price_chunks(query, all_chunks) if _ORDER_ASK.search(goal or "") else []
    if not lead:
        return found
    ids = {c.chunk_id for c in lead}
    top = max((c.score or 0.0 for c in found), default=0.0) + 0.001
    trace["source_coverage_pinned"] = list(dict.fromkeys([*(c.chunk_id for c in lead), *(trace.get("source_coverage_pinned") or [])]))
    return [*(replace(c, score=top) for c in lead), *(c for c in found if c.chunk_id not in ids)]


def _pin_quoted_dates(query: str, found: list[SourceChunk], all_chunks: list[SourceChunk], trace: dict, limit: int = 2) -> list[SourceChunk]:
    """Câu hỏi nêu nguyên một ngày ("Có phải 25/02/2026 không?"): ghim đoạn tài liệu chứa đúng ngày đó (kể cả ghi bằng chữ
    "25 tháng 02 năm 2026") để đối chiếu được ngày thuộc văn bản/năm học nào. 10/12 (HV34): chỉ lấy bảng K29, thiếu thông báo học phí."""
    if not re.search(r"có phải|phải không|đúng không|có đúng|is it|correct", query or "", re.I):
        return found  # chỉ câu hỏi xác nhận một ngày; câu chỉ kể ngày (ngày ký hợp đồng…) không ghim thêm đoạn
    seen = {c.chunk_id for c in found}
    pats = [re.compile(rf"\b0?{int(d)}/0?{int(m)}/{y}\b|\b0?{int(d)}\s+tháng\s+0?{int(m)}\s+năm\s+{y}\b")
            for d, m, y in re.findall(r"\b(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})\b", query or "")]
    if not pats:
        return found
    hits = [c for c in all_chunks if c.chunk_id not in seen and any(p.search(" ".join((c.text or "").split())) for p in pats)][:limit]
    if not hits:
        return found
    trace["source_coverage_pinned"] = list(dict.fromkeys([*(trace.get("source_coverage_pinned") or []), *(c.chunk_id for c in hits)]))
    return [*found, *hits]


_FOLLOWUP_STOP = frozenset({
    "còn", "thì", "sao", "như", "thế", "nào", "vậy", "với", "cho", "hỏi", "mình", "tôi", "bạn", "của", "và", "là", "có", "được", "không", "nhé", "nha",
    "what", "about", "how", "the", "and", "for", "with", "is", "are", "it", "this", "that",
})


def _follow_up_keeps_new_focus(query: str) -> bool:
    """Câu hỏi tiếp nối đủ nội dung riêng (>= 4 từ) thì truy xuất theo câu mới, không ghép câu cũ (BUG-CHAT-02).
    Ngưỡng 3 từng làm "Còn công việc khác thì sao?" (công/việc/khác) bỏ mất chủ đề "thử việc" → lấy nhầm Điều 29."""
    toks = [w for w in re.findall(r"[A-Za-zÀ-ỹĐđ0-9]+", (query or "").casefold()) if w not in _FOLLOWUP_STOP and len(w) >= 2]
    return len(toks) >= 4


def _evidence_with_source(c) -> str:
    """Bằng chứng cho hậu kiểm/Reviewer kèm tên tài liệu (như nhánh nhanh): số hiệu "293/2025" chỉ nằm ở tên tệp
    từng bị báo nhầm "không có nguyên văn trong tài liệu" (S3, 08/12/2026)."""
    name = getattr(c, "source_name", None)
    return f"[Tài liệu: {name}] {c.text}" if name else c.text


def _localized_upgrade_hint(lang: str | None) -> str:
    if lang == "en":
        return (
            "\n\n> **Tip (Quick Ask):** This request involves multi-step analysis or cross-checking, so **Quick Ask** returns only direct grounded points. "
            "Switch to **Orchestrate** mode for full multi-agent planning and synthesis."
        )
    if lang == "fr":
        return (
            "\n\n> **Astuce (Demande rapide) :** Cette demande nécessite une analyse multi-étapes ; le mode **Demande rapide** fournit les éléments directs. "
            "Passez en mode **Orchestration** pour une analyse multi-agents complète."
        )
    if lang == "ja":
        return (
            "\n\n> **ヒント（クイック質問）：** 複数ステップの分析や比較が必要なため、クイック質問では直接の根拠のみ回答しています。"
            "詳細なマルチエージェント分析には**オーケストレーション**モードをご利用ください。"
        )
    return (
        "\n\n> **Gợi ý (Hỏi nhanh):** Yêu cầu này gồm nhiều bước phân tích/đối chiếu chuyên sâu nên chế độ **Hỏi nhanh** chỉ trả phần có căn cứ trực tiếp. "
        "Bạn có thể chuyển sang chế độ **Điều phối** để hệ thống lập kế hoạch và phân công tác tử xử lý đầy đủ."
    )


class LLMBudgetExceededError(RuntimeError):
    """Vượt trần số lượt gọi mô hình ngôn ngữ cho phép trong một lượt chạy (AI-GUARD-01)."""


class _BudgetedProvider:
    """Bọc provider để giới hạn số lần gọi LLM phía máy chủ trong mỗi lượt chạy (AI-GUARD-01)."""

    def __init__(self, inner, max_calls: int):
        self._inner = inner
        self.max_calls = max(1, int(max_calls))
        self.calls = 0
        self.call_log: list[dict] = []  # mỗi lượt gọi: token vào/ra, lý do dừng (đo tràn num_ctx)
        self.effective_num_ctx: int | None = getattr(inner, "num_ctx", None)
        if callable(getattr(inner, "generate_grounded", None)):
            self.generate_grounded = self._generate_grounded
        if callable(getattr(inner, "generate_structured", None)):
            self.generate_structured = self._generate_structured

    def __getattr__(self, name: str):
        return getattr(self._inner, name)

    def _record_ctx(self, res):
        ctx = getattr(res, "num_ctx", None)
        if ctx is not None:
            self.effective_num_ctx = int(ctx)
        usage = getattr(res, "usage", None)
        if usage is not None:
            self.call_log.append({"in": usage.input_tokens, "out": usage.output_tokens,
                                  "done": getattr(res, "done_reason", "") or "", "ctx": ctx})
        return res

    async def generate(self, *args, **kwargs):
        if self.calls >= self.max_calls:
            raise LLMBudgetExceededError(f"max_llm_calls ({self.max_calls}) exceeded")
        self.calls += 1
        return self._record_ctx(await self._inner.generate(*args, **kwargs))

    async def _generate_grounded(self, *args, **kwargs):
        if self.calls >= self.max_calls:
            raise LLMBudgetExceededError(f"max_llm_calls ({self.max_calls}) exceeded")
        self.calls += 1
        return self._record_ctx(await self._inner.generate_grounded(*args, **kwargs))

    async def _generate_structured(self, *args, **kwargs):
        if self.calls >= self.max_calls:
            raise LLMBudgetExceededError(f"max_llm_calls ({self.max_calls}) exceeded")
        self.calls += 1
        return self._record_ctx(await self._inner.generate_structured(*args, **kwargs))


def _max_llm_calls_per_run() -> int:
    try:
        return max(1, int(os.getenv("MAX_LLM_CALLS_PER_RUN", "12") or 12))
    except ValueError:
        return 12


def _run_wall_timeout_s() -> float:
    try:
        val = float(os.getenv("RUN_WALL_TIMEOUT_S", "240") or 240)
        return val if val > 0 else 240.0
    except ValueError:
        return 240.0


def corpus_languages(chunks: list[SourceChunk]) -> set[str]:
    """Ngôn ngữ của từng tài liệu trong kho (mỗi tài liệu xét tối đa 4 đoạn đầu)."""
    by_source: dict[str, list[SourceChunk]] = {}
    for c in chunks:
        group = by_source.setdefault(c.source_id, [])
        if len(group) < 4:
            group.append(c)
    return {_detect_corpus_lang(group) for group in by_source.values()}


def names_other_language_doc(query: str, chunks: list[SourceChunk], query_lang: str) -> bool:
    """Câu hỏi nêu tên riêng chữ Latinh (Lewis, RAG, NIST) có trong tên một tài liệu khác ngôn ngữ câu hỏi."""
    q_tokens = {t.casefold() for t in re.findall(r"\b[A-Za-z][A-Za-z0-9-]{2,}\b", query or "")}
    if not q_tokens:
        return False
    by_source: dict[str, list[SourceChunk]] = {}
    for c in chunks:
        group = by_source.setdefault(c.source_id, [])
        if len(group) < 4:
            group.append(c)
    for group in by_source.values():
        if _detect_corpus_lang(group) != query_lang:
            name_tokens = {t.casefold() for t in re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", group[0].source_name or "")}
            if q_tokens & name_tokens:
                return True
    return False


def _doc_names_of(chunks: list[SourceChunk], limit: int = 4) -> list[str]:
    """Tên tệp tài liệu duy nhất (chỉ tên file sạch, không chứa nội dung đoạn) để hiển thị trong Văn phòng 3D."""
    names: list[str] = []
    seen: set[str] = set()
    for c in chunks:
        name = str(c.source_name or "").strip()
        if name and name not in seen:
            seen.add(name)
            names.append(name)
            if len(names) >= limit:
                break
    return names


def _product_fallback_plan(query: str, extraction, candidate: TaskPlan | None) -> TaskPlan:
    """Kế hoạch dự phòng an toàn CHỈ cho chế độ sản phẩm khi bộ kiểm tra hình thức vẫn từ chối sau sửa & neo.
    Giữ lại các nhiệm vụ có nghĩa từ planner hoặc tách tối đa 4 nhiệm vụ theo obligations để câu hỏi khó không bị crash."""
    allowed = list(active_domains())
    default_dom = active_pack()["default_domain"]
    tasks: list[Task] = []
    if candidate is not None and candidate.tasks:
        valid_ids = {t.task_id for t in candidate.tasks if t.task_id}
        seen_ids: set[str] = set()
        for idx, t in enumerate(candidate.tasks[:6], 1):
            tid = t.task_id if (t.task_id and t.task_id not in seen_ids) else f"T{idx}"
            seen_ids.add(tid)
            dom = t.domain if t.domain in allowed else default_dom
            deps = [d for d in (t.depends_on or []) if d in valid_ids and d != tid and d in seen_ids]
            goal = str(t.goal or "").strip() or query[:200]
            needs = [str(n).strip() for n in (t.evidence_needs or []) if str(n).strip()] or [goal[:120]]
            tasks.append(Task(task_id=tid, goal=goal, domain=dom, depends_on=deps, evidence_needs=needs))
    elif extraction is not None and getattr(extraction, "obligations", None):
        for idx, ob in enumerate(extraction.obligations[:4], 1):
            desc = str(ob.description or "").strip() or query[:200]
            doms = detect_domains(desc)
            dom = doms[0] if doms and doms[0] in allowed else default_dom
            tasks.append(Task(task_id=f"T{idx}", goal=desc, domain=dom, depends_on=[], evidence_needs=[desc[:120]]))
    if not tasks:
        tasks = [Task(task_id="T1", goal=query, domain=default_dom, depends_on=[], evidence_needs=[query[:120]])]
    return TaskPlan(
        request=query,
        obligations=list(getattr(extraction, "obligations", ()) or ()),
        concerns=list(getattr(extraction, "concerns", ()) or ()),
        tasks=tasks,
    )


def _partial_failure_answer(task_results: list[TaskResult], *, timed_out: bool = False, budget_exceeded: bool = False,
                            model_offline: bool = False) -> str:
    """Thông báo thân thiện khi lượt chạy lỗi giữa chừng (OBS-W3-P82-01): không rò exception thô, giữ phần đã xong."""
    if model_offline and not any(str(r.answer).strip() for r in task_results):
        return "Mô hình AI chưa chạy hoặc không kết nối được nên chưa trả lời được câu này. Hãy báo quản trị viên kiểm tra Ollama rồi gửi lại."
    reason = (
        "quá thời gian xử lý cho phép"
        if timed_out
        else ("đạt giới hạn số lượt gọi mô hình cho phép" if budget_exceeded else "gặp sự cố tạm thời khi xử lý tác vụ tiếp theo")
    )
    completed_parts = [
        str(r.answer).strip()
        for r in task_results
        if str(r.answer or "").strip() and r.status != "FAILED"
    ]
    if completed_parts:
        joined = "\n\n".join(completed_parts)
        return (
            f"{joined}\n\n"
            f"> **Lưu ý:** Phiên xử lý {reason}; các kết quả đã hoàn tất ở trên vẫn được giữ lại để bạn tham khảo."
        )
    return f"Hệ thống chưa thể hoàn tất câu trả lời do {reason}. Vui lòng thử lại hoặc chia nhỏ câu hỏi."


_VI_UNIQUE_CHARS = re.compile(r"[ăâêôơưđĂÂÊÔƠƯĐáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]")
_VI_ONLY_MARKERS = re.compile(r"[ăơưđĂƠƯĐấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữựảãạẻẽẹỉĩịỏõọủũụỳỷỹỵ]")
_FR_MARKERS = re.compile(
    r"\b(?:r[eé]pondez|fran[cç]ais|quel|quelle|quels|quelles|combien|pourquoi|comment|"
    r"chiffre\s+d['’]affaires|b[eé]n[eé]fice|bonjour|merci|veuillez|expliquez|selon)\b",
    re.IGNORECASE,
)
_VI_ASCII_MARKERS = re.compile(
    r"\b(?:bao nhieu|la gi|khong|duoc|ngay phep|phep nam|phep ton|chinh thuc|quy dinh|cho toi|giup toi|"
    r"vua roi|nhung|cua|trong kho|tai lieu|thang|nam|trieu|ty|bnhiu|dc|toi da|chuyen sang)\b",
    re.IGNORECASE,
)


def reply_language_of(query: str) -> str:
    """Nhận diện ngôn ngữ câu hỏi (vi/en/fr/ja/ko/zh) chuẩn xác cho chế độ sản phẩm & Studio;
    tôn trọng yêu cầu ngôn ngữ tường minh của người dùng và không nhầm tiếng Pháp có dấu (é/à/ê/ç) sang tiếng Việt."""
    q = (query or "").strip()
    low = q.casefold()
    # 1. Yêu cầu ngôn ngữ tường minh của người dùng được ưu tiên tuyệt đối
    if re.search(r"\b(?:in english|reply in english|answer in english|bằng tiếng anh|trả lời tiếng anh)\b", low):
        return "en"
    if re.search(r"\b(?:en fran[cç]ais|in french|bằng tiếng pháp|trả lời tiếng pháp)\b", low):
        return "fr"
    if re.search(r"(?:日本語で|in japanese|bằng tiếng nhật|trả lời tiếng nhật)", low):
        return "ja"
    if re.search(r"(?:한국어로|in korean|bằng tiếng hàn|trả lời tiếng hàn)", low):
        return "ko"
    if re.search(r"(?:用中文|in chinese|bằng tiếng trung|trả lời tiếng trung)", low):
        return "zh"
    if re.search(r"\b(?:bằng tiếng việt|in vietnamese|tiếng việt)\b", low):
        return "vi"
    # 2. Chữ viết phi Latin (Nhật / Hàn / Trung)
    if re.search(r"[\u3040-\u30ff]", q):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", q):
        return "ko"
    if re.search(r"[\u4e00-\u9fff]", q):
        return "zh"
    # 3. Ký tự đặc trưng chỉ tiếng Việt có (ă, ơ, ư, đ, dấu hỏi/ngã/nặng/mũ kép)
    if _VI_ONLY_MARKERS.search(q):
        return "vi"
    # 4. Tiếng Pháp (tránh bị nhận nhầm dấu é/à/ê sang tiếng Việt)
    if "ç" in low or "œ" in low or _FR_MARKERS.search(q):
        return "fr"
    # 5. Dấu thanh tiếng Việt còn lại (khi không phải tiếng Pháp)
    if _VI_UNIQUE_CHARS.search(q):
        return "vi"
    # 6. Tiếng Việt không dấu / teencode
    if _VI_ASCII_MARKERS.search(low):
        return "vi"
    # 7. Tiếng Anh hoặc mặc định tiếng Việt
    return "en" if detect_language(q) == "en" else "vi"


def _named_sources(query: str, chunks: list[SourceChunk], source_ids: list[str] | None, **kw) -> list[str] | None:
    """focus_sources, nhưng bỏ khi nội dung tài liệu khác khớp câu hỏi hơn hẳn (BM25 ≥ 1,4 lần): cụm trùng tên tệp chỉ là chủ đề.
    12/12 (demo): "điều kiện đơn vị thực tập tốt nghiệp" bị khóa vào tệp "Gợi ý đề tài thực tập tốt nghiệp…", bỏ qua Sổ tay."""
    focused = focus_sources(query, chunks, source_ids, **kw)
    if not focused:
        return focused
    from app.retrieval.hybrid import bm25_scores

    scope = [c for c in chunks if source_ids is None or c.source_id in source_ids]
    bm = bm25_scores(query, scope)
    inside = max((bm.get(c.chunk_id, 0.0) for c in scope if c.source_id in focused), default=0.0)
    outside = max((bm.get(c.chunk_id, 0.0) for c in scope if c.source_id not in focused), default=0.0)
    return None if outside >= 1.4 * inside else focused


class ResearchPipeline:
    def __init__(
        self,
        source_store: SourceStore,
        run_store: RunStore,
        candidate_index=None,
        retrieval_backend: str = "lexical",
    ):
        self.source_store = source_store
        self.run_store = run_store
        self.candidate_index = candidate_index
        self.retrieval_backend = retrieval_backend if candidate_index else "lexical"
        self.planning = PlanningRetriever()

    def _retrieve_candidates(
        self,
        query: str,
        chunks: list[SourceChunk],
        *,
        top_k: int,
        min_score: float,
        source_ids: list[str] | None,
        fallback_trace: dict | None = None,
        hybrid: bool = False,
    ) -> list[SourceChunk]:
        variants = build_query_variants(query)
        if hybrid and active_pack_name() == OFFICE_PACK:
            # Đợt 8 + sửa 25/11: câu nêu tên tài liệu ("theo nội quy", "quy chế 2026") ưu tiên tìm trong tài liệu đó trước.
            # Tránh "làm mù" tài liệu thứ hai khi hỏi chéo (vd. chính sách + bảng Excel, SRS + Kiến trúc): giữ tối đa nửa
            # ngân sách top_k (hoặc toàn bộ đoạn khớp mạnh) từ tài liệu được nêu, đồng thời bổ sung chỗ trống từ các tài liệu
            # khác cùng phạm vi (vẫn loại văn bản mang năm khác nếu câu hỏi chỉ rõ năm).
            focused = _named_sources(query, chunks, source_ids)
            if focused:
                focused_set = set(focused)
                first = self._retrieve_hybrid(
                    query, variants, [c for c in chunks if c.source_id in focused_set],
                    top_k=top_k, min_score=min_score, source_ids=focused, trace=fallback_trace,
                )
                # Khi câu hỏi nêu rõ đích danh 1 tài liệu (vd. "Theo số liệu trong Lecture 9...") và tài liệu đó đã khớp mạnh (bm25 >= 3.0),
                # trả thẳng đoạn từ tài liệu đó để không bơm nhầm các bài giảng/tài liệu khác vào làm tràn num_ctx.
                # Ngoại lệ: câu hỏi đối chiếu đa tài liệu (JD + CV, Hợp đồng + Phụ lục, Log + Runbook) KHÔNG được khóa mù nguồn còn lại!
                if (
                    len(focused) == 1
                    and len(first) >= 2
                    and float((fallback_trace or {}).get("bm25_max") or 0.0) >= 3.0
                    and not _MULTI_DOC_SIGNAL_RE.search(query or "")
                    and not asks_other_kind(query, chunks, focused)
                ):
                    if fallback_trace is not None:
                        fallback_trace["source_focus"] = focused
                        fallback_trace["source_focus_strict"] = True
                    return continue_articles(first[:top_k], chunks)
                q_years = {m.group(0) for m in re.finditer(r"\b(19|20)\d{2}\b", query)}
                other_chunks = [c for c in chunks if c.source_id not in focused_set]
                if q_years and other_chunks:
                    # V9: chỉ loại bản cũ CÙNG HỌ (vd. Quy chế 2024 khi đã có Quy chế 2026), KHÔNG loại báo cáo năm trước khác chủ đề (vd. Excel Q4/2025 chứa Sheet ngân sách 2026)
                    all_titles = {c.source_id: c.source_name for c in chunks}
                    other_chunks = [
                        c for c in other_chunks
                        if not (
                            ({m.group(0) for m in re.finditer(r"\b(19|20)\d{2}\b", re.sub(r"[_\-.]", " ", c.source_name))} - q_years)
                            and has_same_family_for_years(c.source_name, all_titles, q_years, exclude_sid=c.source_id)
                        )
                    ]
                other_ids = list(dict.fromkeys(c.source_id for c in other_chunks))
                rest = (
                    self._retrieve_hybrid(
                        query, variants, other_chunks,
                        top_k=max(2, top_k - min(len(first), max(1, top_k - 2))),
                        min_score=min_score, source_ids=other_ids, trace=None,
                    )
                    if other_chunks else []
                )
                seen = {c.chunk_id for c in first}
                top_first = max((c.score or 0.0 for c in first), default=0.0)
                strong_rest = [c for c in rest if c.chunk_id not in seen and (c.score or 0.0) >= 0.75 * top_first]
                keep_first = max(1, top_k - min(2, len(strong_rest))) if strong_rest else top_k
                merged = first[:keep_first] + [c for c in rest if c.chunk_id not in seen]
                if fallback_trace is not None:
                    fallback_trace["source_focus"] = focused
                return _ensure_source_coverage(query, continue_articles(merged[:top_k], chunks), chunks, top_k, fallback_trace)
            else:
                # câu nhiều vế chỉ nêu một tài liệu (vòng khóa 1: "theo nội quy, tạm ứng 6 triệu…" lấy nhầm PayNhanh):
                # không lọc hẳn (vế kia có thể ở tài liệu khác) nhưng đưa đoạn của tài liệu được nêu lên trước
                preferred = _named_sources(query, chunks, source_ids, allow_multi_part=True) or _DOC_HINT.get()
                if preferred and source_ids is not None:
                    preferred = [p for p in preferred if p in source_ids]
                if preferred:
                    first = self._retrieve_hybrid(query, variants, [c for c in chunks if c.source_id in preferred], top_k=top_k,
                                                  min_score=min_score, source_ids=preferred, trace=None)
                    rest = self._retrieve_hybrid(query, variants, chunks, top_k=top_k, min_score=min_score, source_ids=source_ids,
                                                 trace=fallback_trace)
                    seen = {c.chunk_id for c in first}
                    half = max(1, top_k // 2)
                    merged = first[:half] + [c for c in rest if c.chunk_id not in seen]
                    if fallback_trace is not None:
                        fallback_trace["source_prefer"] = preferred
                    return _ensure_source_coverage(query, continue_articles(merged[:top_k], chunks), chunks, top_k, fallback_trace)
        if hybrid:
            # chỉ chế độ sản phẩm (Đợt 3): vector + BM25 + tiêu đề mục; A/B/C không đi nhánh này
            found = self._retrieve_hybrid(query, variants, chunks, top_k=top_k, min_score=min_score, source_ids=source_ids, trace=fallback_trace)
            return _ensure_source_coverage(query, continue_articles(found, chunks), chunks, top_k, fallback_trace)
        if self.candidate_index is None:
            merged: dict[str, SourceChunk] = {}
            for variant in variants:
                for chunk in retrieve(variant.text, chunks, top_k=top_k, min_score=min_score):
                    current = merged.get(chunk.chunk_id)
                    if current is None or (chunk.score or 0.0) > (current.score or 0.0):
                        merged[chunk.chunk_id] = chunk
            return sorted(merged.values(), key=lambda c: c.score or 0.0, reverse=True)[:top_k]

        # CandidateIndex applies owner/source filters in the vector query before top-k.
        # Hydrate only canonical chunks already scoped by the owner source store.
        chunks_by_id = {chunk.chunk_id: chunk for chunk in chunks}
        matches_by_id = {}
        for variant in variants:
            for match in self.candidate_index.candidates(variant.text, limit=top_k, source_ids=source_ids):
                existing = matches_by_id.get(str(match.payload.get("chunk_id") or ""))
                if existing is None or match.score > existing.score:
                    matches_by_id[str(match.payload.get("chunk_id") or "")] = match
        matches = sorted(matches_by_id.values(), key=lambda match: match.score, reverse=True)[:top_k]
        candidates: list[SourceChunk] = []
        for match in matches:
            chunk_id = str(match.payload.get("chunk_id") or "")
            chunk = chunks_by_id.get(chunk_id)
            if chunk is None or match.score < min_score:
                continue
            candidates.append(SourceChunk(**{**chunk.__dict__, "score": match.score}))
        if candidates:
            return candidates

        # The index is derived and can miss paraphrases. Fall back only over the
        # already owner-scoped canonical chunks supplied by the source store.
        # Keep the same top-k and score gate; normalize only generic query fillers.
        fallback_map: dict[str, SourceChunk] = {}
        for variant in variants:
            lexical_query = " ".join(sorted(terms(variant.text) - _LEXICAL_FALLBACK_FILLERS)) or variant.text
            for chunk in retrieve(lexical_query, chunks, top_k=top_k, min_score=min_score):
                current = fallback_map.get(chunk.chunk_id)
                if current is None or (chunk.score or 0.0) > (current.score or 0.0):
                    fallback_map[chunk.chunk_id] = chunk
        fallback = sorted(fallback_map.values(), key=lambda c: c.score or 0.0, reverse=True)[:top_k]
        if fallback_trace is not None:
            fallback_trace.update(
                backend="lexical",
                reason="no_vector_candidate_met_min_score",
                candidate_count=len(fallback),
            )
        return fallback

    async def _retrieve_async(self, product: bool, *args, **kwargs):
        """Như _retrieve_candidates; ô chat sản phẩm chạy ở luồng phụ (thực nghiệm giữ nguyên chạy thẳng)."""
        if not product:
            return self._retrieve_candidates(*args, **kwargs)

        def run():
            with _RETRIEVE_LOCK:
                return self._retrieve_candidates(*args, **kwargs)
        return await asyncio.to_thread(run)

    async def _retrieve_multi_aspect(
        self,
        is_hybrid: bool,
        subqueries: list[str],
        all_chunks: list[SourceChunk],
        *,
        top_k: int,
        min_score: float,
        source_ids: list[str] | None,
        fallback_trace: dict | None = None,
    ) -> list[SourceChunk]:
        """Truy xuất cân bằng theo từng khía cạnh/nhu cầu (tránh pha loãng vector & BM25 winner-takes-all)."""
        cleaned = [sq.strip() for sq in subqueries if str(sq or "").strip()]
        if len(cleaned) <= 1:
            return await self._retrieve_async(
                is_hybrid,
                cleaned[0] if cleaned else "",
                all_chunks,
                top_k=top_k,
                min_score=min_score,
                source_ids=source_ids,
                fallback_trace=fallback_trace,
                hybrid=is_hybrid,
            )
        per_aspect_k = max(4, (top_k + len(cleaned) - 1) // len(cleaned) + 1)
        lists_out: list[list[SourceChunk]] = []
        traces_out: list[dict] = []
        for sq in cleaned[:5]:
            tr: dict = {}
            cands = await self._retrieve_async(
                is_hybrid,
                sq,
                all_chunks,
                top_k=per_aspect_k,
                min_score=min_score,
                source_ids=source_ids,
                fallback_trace=tr,
                hybrid=is_hybrid,
            )
            lists_out.append(cands)
            traces_out.append(tr)

        merged: list[SourceChunk] = []
        seen: set[str] = set()
        aspect_priority_ids: list[str] = []
        max_len = max((len(lst) for lst in lists_out), default=0)
        for depth in range(max_len):
            for lst in lists_out:
                if depth < len(lst):
                    ch = lst[depth]
                    if ch.chunk_id not in seen:
                        seen.add(ch.chunk_id)
                        merged.append(ch)
                        if depth == 0:
                            aspect_priority_ids.append(ch.chunk_id)
                        if len(merged) >= top_k:
                            break
            if len(merged) >= top_k:
                break

        # 09/12: đoạn khớp từ khóa vượt trội của cả câu (BM25 hạng 1 ≥ 1,4 × hạng 2) không được rơi khi xen kẽ các khía cạnh
        # (X12: "December 2018 dump … 21M documents" nằm cuối một đoạn về giải mã, vector xếp thấp, BM25 31,8 so với 21,1)
        from app.retrieval.hybrid import bm25_scores
        srcs = {c.source_id for c in merged}
        pool = [c for c in all_chunks if c.source_id in srcs and (source_ids is None or c.source_id in source_ids)]
        bm = bm25_scores(cleaned[0], pool) if pool else {}
        top2 = sorted(bm, key=lambda k: (-bm[k], k))[:2]
        if top2 and top2[0] not in seen and (len(top2) == 1 or bm[top2[0]] >= 1.4 * bm[top2[1]]):
            merged.insert(1, next(c for c in pool if c.chunk_id == top2[0]))
            aspect_priority_ids.append(top2[0])
            merged = merged[:top_k]

        if fallback_trace is not None and traces_out:
            base = dict(traces_out[0])
            base["bm25_max"] = max(float(t.get("bm25_max") or 0.0) for t in traces_out)
            base["multi_aspect_queries"] = len(cleaned[:5])
            pinned_all: list[str] = []
            bm25_only_all: list[str] = []
            for t in traces_out:
                for cid in t.get("locator_pinned") or ():
                    if cid not in pinned_all:
                        pinned_all.append(cid)
                for cid in t.get("from_bm25_only") or ():
                    if cid not in bm25_only_all:
                        bm25_only_all.append(cid)
            if pinned_all:
                base["locator_pinned"] = pinned_all
            if bm25_only_all:
                base["from_bm25_only"] = bm25_only_all
            if aspect_priority_ids:
                base["aspect_priority_ids"] = aspect_priority_ids
            fallback_trace.update(base)
        if is_hybrid:
            return _ensure_source_coverage(cleaned[0], merged[:top_k], all_chunks, top_k, fallback_trace)
        return merged[:top_k]

    def _retrieve_hybrid(self, query, variants, chunks, *, top_k, min_score, source_ids, trace):
        q_lang = detect_language(query)
        # kho trộn Việt–Anh: mở rộng song ngữ theo ngôn ngữ của tài liệu khác câu hỏi (trước đây chỉ xét 4 đoạn đầu kho)
        others = sorted(lang for lang in corpus_languages(chunks) if lang != q_lang)
        corpus_lang = others[0] if others else q_lang
        bi = build_product_bilingual_query(query, target_lang=corpus_lang) if others else ""
        active_variants = list(variants)
        if bi:
            active_variants.append(RetrievalQueryVariant("product_bilingual", bi, corpus_lang))
        vector_ranked: list[str] = []
        if self.candidate_index is not None:
            best: dict[str, float] = {}
            for variant in active_variants:
                for match in self.candidate_index.candidates(variant.text, limit=top_k * HYBRID_POOL, source_ids=source_ids):
                    cid = str(match.payload.get("chunk_id") or "")
                    if match.score >= min_score and match.score > best.get(cid, -1.0):
                        best[cid] = match.score
            vector_ranked = sorted(best, key=lambda cid: (-best[cid], cid))
        lexical_q = f"{query} {bi}".strip() if bi else query
        fused, info = hybrid_fuse(lexical_q, chunks, vector_ranked, top_k)
        if trace is not None:
            trace.update(backend="hybrid", **info)
            if bi:
                trace["bilingual_expansion"] = bi
        return fused

    async def _translate_search_keywords(self, provider, query: str, *, target_lang: str, metrics: RunMetrics) -> str:
        """Dịch nhanh câu hỏi sang từ khóa tìm kiếm bằng ngôn ngữ tài liệu (JSON schema + giới hạn 64 token)."""
        import json
        lang_label = "English" if target_lang == "en" else "Vietnamese"
        sys_p = (
            "Convert the query into 3 to 8 concise search keywords and close synonyms in the target language. "
            'Return JSON {"keywords": "<space-separated keywords>"}.'
        )
        usr_p = f"Target language: {lang_label}\nQuery: {query[:300]}"
        schema = {
            "type": "object",
            "properties": {"keywords": {"type": "string"}},
            "required": ["keywords"],
            "additionalProperties": False,
        }
        try:
            structured = getattr(provider, "generate_structured", None)
            if callable(structured) and getattr(provider, "supports_per_call_output_tokens", False):
                res = await structured(system=sys_p, user=usr_p, response_schema=schema, max_output_tokens=64)
            else:
                gen = getattr(provider, "generate", None)
                if not callable(gen):
                    return ""
                res = await gen(system=sys_p, user=usr_p)
            metrics.add_usage(res.usage)
            raw = (res.text or "").strip()
            try:
                kw_raw = str(json.loads(raw).get("keywords") or "")
            except Exception:
                kw_raw = raw
            cleaned = re.sub(r"[^A-Za-zÀ-ỹĐđ0-9_.\s-]", " ", kw_raw)
            words = cleaned.split()[:12]
            return " ".join(words)
        except Exception:
            return ""

    async def _expand_cross_lingual_and_gate(
        self,
        *,
        provider,
        product_mode: bool,
        knowledge_on: bool,
        has_docs: bool,
        bound: bool,
        query_for_gate: str,
        retrieval_q: str,
        answer_language: str | None,
        all_chunks: list[SourceChunk],
        candidates: list[SourceChunk],
        retrieval_trace: dict,
        top_k: int,
        min_score: float,
        source_ids: list[str] | None,
        metrics: RunMetrics,
        event,
        task_id: str | None = None,
    ) -> tuple[list[SourceChunk], dict]:
        """Mở rộng truy vấn xuyên ngôn ngữ tầng 2 (khi BM25 < 0.5) và chạy cổng kiểm định độ liên quan trước LLM."""
        if not (knowledge_on and has_docs and candidates):
            return candidates, retrieval_trace
        q_lang = answer_language or "vi"
        gate_q, gate_lang = query_for_gate, q_lang
        bm25_max = float(retrieval_trace.get("bm25_max") or 0.0)
        # Kho trộn ngôn ngữ (luật tiếng Việt + bài báo tiếng Anh): trước đây ngôn ngữ kho lấy từ 4 đoạn đầu kho nên câu hỏi tiếng Việt
        # về bài báo tiếng Anh không bao giờ được dịch từ khóa ("bộ truy xuất của Lewis 2020 là gì" → Không có bằng chứng).
        # Xét ngôn ngữ từng tài liệu: kho có cả ngôn ngữ câu hỏi lẫn ngôn ngữ khác là kho trộn, bất kể thứ tự đoạn.
        langs = corpus_languages(all_chunks)
        others = sorted(lang for lang in langs if lang != q_lang)
        mixed = bool(others) and q_lang in langs
        c_lang = q_lang if mixed or not others else others[0]
        names_other = mixed and names_other_language_doc(query_for_gate, all_chunks, q_lang)
        touches_other = mixed and (names_other or any(_detect_corpus_lang([c]) != q_lang for c in candidates[:top_k]))
        event("cross_lingual_check", query_lang=q_lang, corpus_lang=c_lang, other_langs=others, names_other_doc=names_other,
              touches_other=touches_other, bm25_max=bm25_max, **({"task_id": task_id} if task_id else {}))
        if (q_lang != c_lang and bm25_max < 2.0) or (mixed and (bm25_max < 2.0 or touches_other)):
            target_lang = c_lang if q_lang != c_lang else others[0]
            translated_kw = await self._translate_search_keywords(
                provider, query_for_gate, target_lang=target_lang, metrics=metrics
            )
            if translated_kw and mixed:  # thêm thuật ngữ từ điển song ngữ (tất định) vào từ khóa mô hình dịch
                glossary = build_product_bilingual_query(query_for_gate, target_lang=target_lang)
                translated_kw = " ".join(dict.fromkeys(f"{translated_kw} {glossary}".split()))[:400]
            if translated_kw:
                r2 = time.perf_counter()
                expanded_trace: dict = {}
                expanded_cands = await self._retrieve_async(
                    product_mode,
                    translated_kw if mixed else f"{retrieval_q} {translated_kw}",
                    all_chunks,
                    top_k=top_k,
                    min_score=min_score,
                    source_ids=source_ids,
                    fallback_trace=expanded_trace,
                    hybrid=bool(product_mode),
                )
                metrics.retrieval_latency_ms += int((time.perf_counter() - r2) * 1000)
                if expanded_cands and mixed:
                    # giữ kết quả gốc (tài liệu cùng ngôn ngữ), xen kẽ kết quả của từ khóa đã dịch
                    merged, seen = [], set()
                    # câu hỏi nêu đích danh tài liệu khác ngôn ngữ (Lewis, NIST): kết quả từ khóa đã dịch đứng trước và được ưu tiên giữ
                    for pair in (zip_longest(expanded_cands, candidates) if names_other else zip_longest(candidates, expanded_cands)):
                        for c in pair:
                            if c is not None and c.chunk_id not in seen:
                                seen.add(c.chunk_id)
                                merged.append(c)
                    candidates = merged[: max(top_k, len(candidates)) + 4]
                    if names_other:
                        retrieval_trace = {**retrieval_trace, "from_bm25_only": [], "aspect_priority_ids": [c.chunk_id for c in expanded_cands[:4]]}
                    retrieval_trace = {**retrieval_trace, "cross_lingual_added": [c.chunk_id for c in expanded_cands],
                                       "bm25_max": max(bm25_max, float(expanded_trace.get("bm25_max") or 0.0))}
                elif expanded_cands:
                    candidates = expanded_cands
                    retrieval_trace = expanded_trace
                if not mixed:
                    gate_q, gate_lang = translated_kw, c_lang
                ev_kw = {"task_id": task_id} if task_id else {}
                event(
                    "cross_lingual_query_expansion",
                    query_lang=q_lang,
                    corpus_lang=c_lang,
                    expanded=translated_kw,
                    bm25_max=retrieval_trace.get("bm25_max"),
                    **ev_kw,
                )
        if not bound:
            is_rel, rel_reason = has_relevant_document_evidence(
                gate_q,
                candidates,
                bound=bound,
                retrieval_trace=retrieval_trace,
                query_lang=gate_lang,
            )
            ev_kw = {"task_id": task_id} if task_id else {}
            event(
                "evidence_relevance_gate",
                relevant=is_rel,
                reason=rel_reason,
                candidate_count=len(candidates),
                bm25_max=retrieval_trace.get("bm25_max"),
                **ev_kw,
            )
            if not is_rel:
                candidates = []
        return candidates, retrieval_trace

    async def _run_with_timeout(self, query: str, condition: str, provider_name: str | None, **kwargs) -> dict:
        run_wall_timeout = _run_wall_timeout_s()
        run_state: dict = {"tasks": [], "task_results": [], "finalize": None, "event": None, "provenance": None}
        try:
            return await asyncio.wait_for(
                self._run(query, condition, provider_name, run_state=run_state, **kwargs),
                timeout=run_wall_timeout,
            )
        except asyncio.TimeoutError:
            fin = run_state.get("finalize")
            ev = run_state.get("event")
            prov = run_state.get("provenance")
            if isinstance(prov, dict):
                prov["error_type"] = "TimeoutError"
            if callable(ev):
                ev("run_failed", lifecycle_status="FAILED", error_type="TimeoutError", error="run_wall_timeout")
            if callable(fin):
                kept_tasks: list[Task] = list(run_state["tasks"])
                kept_results: list[TaskResult] = list(run_state["task_results"])
                partial_answer = _partial_failure_answer(kept_results, timed_out=True)
                status = "PARTIAL" if kept_results else "FAILED"
                return fin(status, partial_answer, kept_tasks, kept_results)
            raise

    async def run(self, query: str, condition: str = "A", provider_name: str | None = None, *,
                  domain_pack: str | None = None, **kwargs) -> dict:
        """Chạy một lượt với bộ lĩnh vực của không gian; None = Phần mềm (hành vi và prompt như cũ)."""
        if kwargs.get("product_mode"):
            from app.core.answer_checks import order_from_documents
            items, doc = order_from_documents(query, self.source_store.chunks(kwargs.get("source_ids")))
            if items:  # danh sách mua nằm trong tệp: đưa vào yêu cầu như khi người hỏi tự dán; lượt chạy vẫn lưu câu gốc
                kwargs["shown_query"] = query
                query = f"{query}\n\nDanh sách hàng trong tệp {doc}:\nTên hàng | Số lượng\n{items}"
        with use_pack(domain_pack):
            examples = kwargs.pop("routing_examples", None)  # Đợt 8: chỉ bộ "work" (ô chat sản phẩm) dùng
            pack = active_pack_name()
            if pack not in SELECTION_PACKS:
                kwargs.pop("forced_agent", None)
                return await self._run_with_timeout(query, condition, provider_name, **kwargs)
            # Bộ "work" (đợt 5): chọn tác tử theo ý nghĩa + nạp kiến thức ngành theo loại tài liệu trong phạm vi hỏi
            doc_types = self._doc_types(kwargs.get("source_ids"))
            embedder = getattr(self.candidate_index, "embedder", None)
            forced = kwargs.pop("forced_agent", None)
            if forced and forced not in PACK_DESCRIPTIONS[pack]:
                forced = None  # nút hỏi lại của bộ khác (đổi PRODUCT_AGENT_PACK giữa chừng): chọn lại theo ý nghĩa, không báo lỗi
            try:
                selection = (forced_selection(forced, pack) if forced
                             else await asyncio.to_thread(select_agents, query, getattr(embedder, "embed", None), examples, pack))
            except ValueError:
                raise
            except Exception as exc:  # mô hình nhúng lỗi: chọn theo từ khóa, ghi lại lý do
                selection = {**select_agents(query, None, pack=pack), "embed_error": type(exc).__name__}
            selection["doc_types"] = sorted(doc_types)
            hint_token = None
            if pack == OFFICE_PACK:
                try:
                    sids = kwargs.get("source_ids")
                    hint_token = _DOC_HINT.set(_named_sources(query, self.source_store.chunks(sids) if sids else self.source_store.chunks(
                        [x["source_id"] for x in self.source_store.list_sources()]), sids, allow_multi_part=True))
                except Exception:  # gợi ý chỉ để ưu tiên; lỗi thì bỏ qua
                    hint_token = None
            try:
                with use_work_context(doc_types, selection["agents"]):
                    return await self._run_with_timeout(query, condition, provider_name, agent_selection=selection, **kwargs)
            finally:
                if hint_token is not None:
                    _DOC_HINT.reset(hint_token)

    def _doc_types(self, source_ids: list[str] | None) -> set[str]:
        lister = getattr(self.source_store, "list_sources", None)
        if not callable(lister):
            return set()
        wanted = set(source_ids) if source_ids is not None else None
        return {s.get("doc_type") for s in lister() if s.get("doc_type") and (wanted is None or s["source_id"] in wanted)}

    async def _run(
        self,
        query: str,
        condition: str = "A",
        provider_name: str | None = None,
        *,
        source_ids: list[str] | None = None,
        conversation_context: ConversationContext | str | None = None,
        conversation_id: str | None = None,
        product_mode: bool = False,
        product_chat_mode: str | None = None,
        owner_user_id: str | None = None,
        space_id: str | None = None,
        long_term_memory_block: str = "",
        long_term_memory_ids: list[str] | None = None,
        checkpoint_session_factory=None,
        resume_from: dict | None = None,
        reply_in_query_language: bool = False,
        agent_selection: dict | None = None,
        run_state: dict | None = None,
        shown_query: str | None = None,
    ) -> dict:
        condition = condition.upper()
        mode_requested = (
            product_chat_mode if product_chat_mode in {"quick", "orchestrate"} else "orchestrate"
        ) if product_mode else None
        route_effective = f"research_{condition}" if not product_mode else "pending"
        answer_language = reply_language_of(query) if (product_mode or reply_in_query_language) else None
        if condition not in CONDITIONS:
            raise ValueError(f"Unknown condition {condition}")
        if isinstance(conversation_context, str):
            conversation_context = ConversationContext(text=conversation_context)
        elif not isinstance(conversation_context, ConversationContext):
            conversation_context = ConversationContext()
        if source_ids is not None:
            source_ids = [str(source_id) for source_id in source_ids]
            validator = getattr(self.source_store, "validate_source_selection", None)
            if callable(validator):
                validator(source_ids)
        cfg = RuntimeConfig.from_env()
        cfg.assert_condition(condition)
        prior_calls = int((resume_from or {}).get("prior_llm_calls") or 0)
        prior_tokens = int((resume_from or {}).get("prior_tokens") or 0)
        attempt_no = int((resume_from or {}).get("attempt_no") or 1)
        max_llm_calls = max(24 if product_mode else 1, _max_llm_calls_per_run() - prior_calls)
        if product_mode and os.getenv("MAX_LLM_CALLS_PER_RUN") is None:
            max_llm_calls = max(28, max_llm_calls)
        run_wall_timeout = _run_wall_timeout_s()
        provider = _BudgetedProvider(get_provider(provider_name), max_llm_calls)
        started = time.perf_counter()
        metrics = RunMetrics(peak_rss_mb=process_rss_mb(), gpu_memory_mb=gpu_memory_mb())
        cpu_start = cpu_times()
        events: list[dict] = []
        run_id = str((resume_from or {}).get("run_id") or ("run_" + uuid.uuid4().hex[:12]))
        cancel_token = register_run(run_id, owner_user_id)
        created_at = datetime.now(timezone.utc).isoformat()
        flags = self._flags(condition)
        source_snapshot = self.source_store.snapshot_id()
        lifecycle_status = "PENDING"
        effective = {
            "condition": condition,
            "mode_requested": mode_requested,
            "route_effective": route_effective,
            "implementation_profile": cfg.implementation_profile,
            "flags": flags,
            "task_top_k": cfg.task_top_k,
            "planning_top_k": cfg.planning_top_k,
            "max_context_tokens": cfg.max_context_tokens,
            "effective_num_ctx": provider.effective_num_ctx,
            "max_output_tokens": cfg.max_output_tokens,
            "task_plan_max_output_tokens": cfg.task_plan_max_output_tokens,
            "max_run_tokens": cfg.max_run_tokens,
            "retry_limit": cfg.retry_limit,
            "retrieval_min_score": cfg.retrieval_min_score,
            "retrieval_backend": self.retrieval_backend,
            "planning_scorer_version": PLANNING_SCORER_VERSION,
            "domain_pack": active_pack_name(),
            "task_plan_prompt_version": TASK_PLAN_PROMPT_VERSION,
            "task_plan_schema_version": "canonical-task-plan-explicit-coverage-v2",
            "conversation_id": conversation_id,
            "conversation_context": conversation_context.to_trace(),
        }
        policy = context_policy()
        effective["context_policy"] = policy
        if product_mode:
            effective["synthesis_max_output_tokens"] = cfg.synthesis_max_output_tokens
        embedder = getattr(self.candidate_index, "embedder", None)
        provenance = build_provenance(
            provider_name=provider.name,
            model=provider.model,
            embedding_version=getattr(embedder, "version", None) if embedder else "lexical",
            context_policy=policy,
            num_ctx=provider.effective_num_ctx,
        )

        def event(stage: str, **data):
            events.append({"stage": stage, "ts": datetime.now(timezone.utc).isoformat(), **data})
            # ô chat sản phẩm (stream): báo bước đang làm; chỉ gửi tên bước và mã nhiệm vụ, không gửi nội dung
            # thêm cờ trạng thái để văn phòng 3D Trực tiếp diễn giống Xem lại (23/11); không gửi nội dung trả lời/tài liệu
            brief = {k: data[k] for k in ("run_id", "task_id", "domain", "classification", "mode_requested", "route_effective",
                                          "agents", "has_documents", "document_bound",
                                          "source", "review_status", "waves", "limit",
                                          # công cụ của chuyên gia, Reviewer trả bài (23/11): chỉ tên công cụ, số lượng, trạng thái
                                          "tool", "added", "before", "after", "revision",
                                          # 26/11 Văn phòng 3D + Hội thoại nội bộ: chỉ tên file sạch & mục tiêu ngắn (không chứa nội dung tài liệu)
                                          "doc_names", "task_goal") if k in data}
            if isinstance(data.get("unsupported"), list):
                brief["unsupported"] = len(data["unsupported"])  # chỉ số lượng: danh sách chứa câu trích từ câu trả lời
            elif isinstance(data.get("unsupported"), int):
                brief["unsupported"] = data["unsupported"]
            # chỉ số lượng (23/11): văn phòng biết RAG có tìm thấy đoạn nào không, kế hoạch có mấy việc con
            if isinstance(data.get("selected"), list):
                brief["selected_count"] = len(data["selected"])
            if isinstance(data.get("tasks"), list):
                brief["task_count"] = len(data["tasks"])
            elif isinstance(data.get("task_count"), int):
                brief["task_count"] = data["task_count"]
            # 25/11 văn phòng 3D: chỉ số lượng cho các cơ chế điều phối (khử trùng lặp, ngân sách ngữ cảnh, đối chiếu)
            if isinstance(data.get("candidates"), list):
                brief["candidate_count"] = len(data["candidates"])
            if isinstance(data.get("dropped"), list):
                brief["dropped_count"] = len(data["dropped"])
            for k in ("removed", "checked", "total_tokens"):
                if isinstance(data.get(k), int) and not isinstance(data.get(k), bool):
                    brief[k] = data[k]
            if isinstance(data.get("limits"), dict):
                brief["budget_tasks"] = len(data["limits"])
            if isinstance(data.get("result"), dict) and data["result"].get("task_id"):
                brief["task_id"] = data["result"]["task_id"]
                brief["result"] = {k: data["result"][k] for k in ("task_id", "domain", "status") if data["result"].get(k)}
                if data["result"].get("domain"):
                    brief["domain"] = data["result"]["domain"]  # tác tử làm việc này (văn phòng 3D biết ai vừa xong)
            # 26/11 (V5): gửi status ngắn ở run_finished (COMPLETE/PARTIAL/NO_EVIDENCE/FAILED) để Integrator chốt đúng trạng thái
            if stage == "run_finished" and isinstance(data.get("status"), str):
                brief["status"] = data["status"]
            emit({"type": "progress", "stage": stage, **brief})

        doc_versions: dict = {"dropped": [], "notes": []}

        def make_run(status: str | None, answer: str, tasks: list[Task], task_results: list[TaskResult]) -> dict:
            # OBS-B93-01: gom danh sách citations duy nhất ở cấp ngoài cùng để khớp hợp đồng API /api/chat
            effective["route_effective"] = route_effective
            effective["effective_num_ctx"] = provider.effective_num_ctx
            effective["llm_call_log"] = list(provider.call_log)
            if isinstance(provenance.get("model"), dict):
                provenance["model"]["num_ctx"] = provider.effective_num_ctx
            top_citations: list[str] = []
            seen_cites: set[str] = set()
            for r in task_results:
                for cid in (r.citations or []):
                    if cid not in seen_cites:
                        seen_cites.add(cid)
                        top_citations.append(cid)
            return {
                "run_id": run_id,
                "created_at": created_at,
                "condition": condition,
                "mode_requested": mode_requested,
                "route_effective": route_effective,
                "implementation_profile": cfg.implementation_profile,
                "provider": provider.name,
                "model": provider.model,
                "query": shown_query or query,
                "conversation_id": conversation_id,
                "conversation_context": conversation_context.to_trace(),
                "lifecycle_status": lifecycle_status,
                "status": status,
                "answer": answer,
                "citations": top_citations,
                "source_snapshot_id": source_snapshot,
                "config_hash": cfg.config_hash(),
                "tasks": [asdict(t) for t in tasks],
                "task_results": [asdict(r) for r in task_results],
                "metrics": metrics.to_dict(),
                "events": events,
                "effective_config": effective,
                "provenance": provenance,
            }

        def persist_lifecycle(status: str) -> None:
            nonlocal lifecycle_status
            lifecycle_status = status
            self.run_store.save(make_run(None, "", [], []))

        def finalize(status: str, answer: str, tasks: list[Task], task_results: list[TaskResult]) -> dict:
            nonlocal lifecycle_status
            if doc_versions["notes"] and status in {"COMPLETE", "PARTIAL"}:
                used = {str(i).rsplit("_c", 1)[0] for i in [*re.findall(r"src_[0-9a-f]+_c\d+", answer or ""), *(c for r in task_results for c in r.citations or [])]}
                answer = add_version_note(answer or "", doc_versions, used)
            if product_mode and status not in {"FAILED", "CANCELLED"} and not str(answer or "").strip():
                answer = (
                    "Không thể trả lời yêu cầu này hoặc chưa tìm thấy thông tin phù hợp trong tài liệu hiện có. "
                    "Vui lòng diễn đạt lại câu hỏi cụ thể hơn về tài liệu cần tra cứu."
                )
            metrics.latency_ms = int((time.perf_counter() - started) * 1000)
            metrics.peak_rss_mb = max(filter(lambda x: x is not None, [metrics.peak_rss_mb, process_rss_mb()]), default=None)
            metrics.gpu_memory_mb = gpu_memory_mb()
            metrics.cpu_percent = cpu_busy_percent(cpu_start)
            metrics.model_rss_mb = model_rss_mb()
            if status == "CANCELLED":
                lifecycle_status = "CANCELLED"
            else:
                lifecycle_status = "FAILED" if status == "FAILED" else "COMPLETED"
            if product_mode:
                if str(route_effective or "").startswith("deterministic_"):
                    effective["answer_source"] = "deterministic"
                elif task_results:
                    srcs = {str(getattr(r, "source", "documents") or "documents") for r in task_results}
                    if srcs == {GENERAL}:
                        effective["answer_source"] = GENERAL
                    elif BOTH in srcs or (GENERAL in srcs and len(srcs) > 1):
                        effective["answer_source"] = BOTH
                    else:
                        effective["answer_source"] = "documents"
            run = make_run(status, answer, tasks, task_results)
            self.run_store.save(run)
            return run

        if agent_selection is not None:
            effective["agent_selection"] = agent_selection
        persist_lifecycle("PENDING")
        if agent_selection is not None:
            event("agent_selection", **agent_selection)
        event(
            "run_started",
            run_id=run_id,
            lifecycle_status=lifecycle_status,
            answer_language=answer_language,
            condition=condition,
            mode_requested=mode_requested,
            provider=provider.name,
            model=provider.model,
            effective_num_ctx=provider.effective_num_ctx,
            implementation_profile=cfg.implementation_profile,
            source_snapshot_id=source_snapshot,
            config_hash=cfg.config_hash(),
            flags=flags,
        )
        event("conversation_context", **conversation_context.to_trace())
        persist_lifecycle("RUNNING")
        event("lifecycle_transition", from_status="PENDING", to_status="RUNNING")
        effective["max_llm_calls"] = max_llm_calls
        effective["run_wall_timeout_s"] = run_wall_timeout
        effective["attempt_no"] = attempt_no
        if product_mode and long_term_memory_ids:
            effective["long_term_memory"] = {"memory_ids": list(long_term_memory_ids), "is_rag_evidence": False}
            event("long_term_memory_applied", memory_ids=list(long_term_memory_ids), is_rag_evidence=False)
        if product_mode and checkpoint_session_factory is not None and owner_user_id and resume_from is None:
            try:
                save_run_snapshot(
                    checkpoint_session_factory,
                    run_id=run_id,
                    owner_user_id=owner_user_id,
                    space_id=space_id,
                    conversation_id=conversation_id,
                    attempt_no=attempt_no,
                    snapshot={
                        "query": query,
                        "condition": condition,
                        "mode_requested": mode_requested,
                        "source_ids": source_ids,
                        "source_snapshot_id": source_snapshot,
                        "config_hash": cfg.config_hash(),
                        "domain_pack": active_pack_name(),
                        "tasks": [],
                    },
                )
            except Exception:
                _log.warning("Bỏ qua lỗi phụ", exc_info=True)
        tasks: list[Task] = run_state["tasks"] if run_state is not None else []
        task_results: list[TaskResult] = run_state["task_results"] if run_state is not None else []
        if run_state is not None:
            run_state["finalize"] = finalize
            run_state["event"] = event
            run_state["provenance"] = provenance
        try:
            product_help = product_help_response(query) if product_mode else None
            source_cits = conversation_context.last_citations if product_mode else None
            if product_help is None and source_cits is not None:
                # 10/12: hỏi nguồn của câu trả lời trước: trả từ trích dẫn thật của lượt đó, không truy xuất lại, không gắn nhãn "tài liệu không có"
                product_help = ("source_lookup", source_answer(list(source_cits)))
            if product_mode and product_help is None and is_library_question(query):
                # câu hỏi về chính kho ("kho có những tài liệu gì", "mỗi tệp nói về nội dung chính gì"):
                # trả lời từ danh sách tài liệu thật + dòng mở đầu thật của từng tệp (không gọi mô hình, không đếm thiếu).
                rows = [s for s in self.source_store.list_sources() if source_ids is None or s["source_id"] in source_ids]
                previews: dict[str, str] = {}
                try:
                    for ch in self.source_store.chunks([r["source_id"] for r in rows] if rows else None):
                        if ch.source_id not in previews and (ch.text or "").strip():
                            first_ln = next(
                                (ln.strip().lstrip("#*-• ").strip() for ln in ch.text.splitlines() if len(ln.strip().lstrip("#*-• ")) >= 8),
                                "",
                            )
                            if first_ln:
                                previews[ch.source_id] = first_ln[:130] + ("…" if len(first_ln) > 130 else "")
                except Exception:
                    previews = {}
                product_help = ("library", library_answer(rows, DOC_TYPES, previews=previews))
            if product_help is not None:
                intent, answer = product_help
                route_effective = "deterministic_library" if intent == "library" else "deterministic_intent"
                task = Task(task_id="T1", goal=query, domain="general")
                cited = [str(c["chunk_id"]) for c in (source_cits or ())] if intent == "source_lookup" else []
                result = TaskResult(
                    task_id=task.task_id,
                    domain=task.domain,
                    status="COMPLETE",
                    answer=answer,
                    evidence_ids=cited,
                    citations=cited,
                )
                event(
                    "product_help_response",
                    intent=intent,
                    mode_requested=mode_requested,
                    route_effective=route_effective,
                    source_grounding_required=False,
                )
                event("task_completed", result=asdict(result))
                event("run_finished", status="COMPLETE", lifecycle_status="COMPLETED")
                return finalize("COMPLETE", answer, [task], [result])

            # 28/11: "bản 2026 thay đổi gì so với 2024" → công cụ So sánh phiên bản (mã tính), không để mô hình tự liệt kê
            if product_mode and condition != "A" and is_version_compare_question(query):
                by_src: dict[str, list[SourceChunk]] = {}
                try:
                    for ch in self.source_store.chunks(source_ids):
                        by_src.setdefault(ch.source_id, []).append(ch)
                except Exception:
                    by_src = {}
                for chs in by_src.values():
                    chs.sort(key=lambda c: c.index)
                docs = [(sid, chs[0].source_name, "\n\n".join(c.text for c in chs)) for sid, chs in by_src.items()]
                pair = pick_pair(docs, query)
                compared = version_answer(pair[0], pair[1], by_src, query) if pair else None
                if compared is not None:
                    answer, cited = compared
                    route_effective = "deterministic_version_compare"
                    task = Task(task_id="T1", goal=query, domain="general")
                    result = TaskResult(task_id="T1", domain="general", status="COMPLETE", answer=answer,
                                        evidence_ids=cited, citations=cited)
                    event("product_help_response", intent="version_compare", mode_requested=mode_requested,
                          route_effective=route_effective, source_grounding_required=False)
                    event("task_completed", result=asdict(result))
                    event("run_finished", status="COMPLETE", lifecycle_status="COMPLETED")
                    return finalize("COMPLETE", answer, [task], [result])

            norm_in = (
                normalize_user_input(
                    query,
                    has_conversation_context=bool(conversation_context.text),
                )
                if product_mode
                else None
            )
            effective_query = norm_in.normalized if norm_in is not None else query
            retrieval_base_query = norm_in.retrieval_query if norm_in is not None else query
            if norm_in is not None:
                effective["input_normalization"] = norm_in.to_trace()
                if norm_in.changes:
                    event("input_normalized", **norm_in.to_trace())
                if norm_in.clarification is not None:
                    route_effective = "deterministic_clarification"
                    task = Task(task_id="T1", goal=query, domain="general")
                    result = TaskResult(task_id="T1", domain="general", status="PARTIAL", answer=norm_in.clarification)
                    event("product_help_response", intent="clarification", mode_requested=mode_requested, route_effective=route_effective, source_grounding_required=False)
                    event("task_completed", result=asdict(result))
                    event("run_finished", status="PARTIAL", lifecycle_status="COMPLETED")
                    return finalize("PARTIAL", norm_in.clarification, [task], [result])
                if norm_in.deterministic_answer is not None:
                    route_effective = "deterministic_calc"
                    task = Task(task_id="T1", goal=query, domain="general")
                    result = TaskResult(task_id="T1", domain="general", status="COMPLETE", answer=norm_in.deterministic_answer)
                    event("product_help_response", intent="deterministic_calc", mode_requested=mode_requested, route_effective=route_effective, source_grounding_required=False)
                    event("task_completed", result=asdict(result))
                    event("run_finished", status="COMPLETE", lifecycle_status="COMPLETED")
                    return finalize("COMPLETE", norm_in.deterministic_answer, [task], [result])

            cancel_token.check()
            understanding = understand_request(effective_query) if product_mode else None
            # Chỉ ở chế độ sản phẩm: câu hỏi tiếp nối ngắn được hiểu theo câu hỏi trước (không phải bằng chứng).
            follow_up = resolve_follow_up(effective_query, conversation_context) if product_mode else None
            if follow_up:
                event("follow_up_resolved", previous_request=follow_up, is_rag_evidence=False)
            # BUG-CHAT-02: Nếu câu nối tiếp đã có >=3 từ nội dung riêng (vd. "còn làm thêm cuối tuần thì tính hệ số sao?"),
            # giữ nguyên câu mới làm trọng tâm truy xuất (chỉ kèm mã văn bản/năm đang hoạt động nếu thiếu) để tránh từ khóa câu cũ kéo chệch RAG!
            if follow_up and product_mode and _follow_up_keeps_new_focus(retrieval_base_query):
                # 10/12: câu mới đã nêu thực thể riêng (Điều 5, NĐ 145/2020, FPT…) thì không ghép thực thể của câu trước
                own_entity = _ENTITY_CODE_RE.search(retrieval_base_query) or re.search(r"\b[A-ZĐ][A-ZĐ0-9]{2,5}\b", retrieval_base_query)
                ent_tail = "" if own_entity else " ".join(
                    e for e in conversation_context.state.active_entities[-2:]
                    if e.casefold() not in retrieval_base_query.casefold()
                ).strip()
                simple_retrieval_query = f"{retrieval_base_query} {ent_tail}".strip() if ent_tail else retrieval_base_query
            else:
                simple_retrieval_query = (
                    "\n".join((retrieval_base_query, follow_up)) if follow_up
                    else (retrieval_base_query if product_mode else _retrieval_query_with_conversation_context(query, conversation_context))
                )
            _route_domains = [
                d for d in (understanding.domains if understanding is not None else ())
                if d != "general" and not (active_pack_name() == OFFICE_PACK and d == "analyst")
            ]
            simple_product_request = bool(
                product_mode
                and condition != "A"
                and understanding is not None
                and is_simple_project_question(effective_query, _route_domains)
            )
            force_quick_path = bool(product_mode and mode_requested == "quick")
            upgrade_suggested = bool(force_quick_path and condition != "A" and not simple_product_request)
            if product_mode and condition != "A":
                route = (
                    "SIMPLE_PROJECT_QUESTION"
                    if (simple_product_request or force_quick_path)
                    else "COMPLEX_PROJECT_REQUEST"
                )
                if force_quick_path:
                    route_effective = "quick_direct_rag_with_upgrade_hint" if upgrade_suggested else "quick_direct_rag"
                else:
                    route_effective = "orchestrate_fast_rag" if simple_product_request else "orchestrate_multi_agent"
                effective["request_route"] = route
                effective["upgrade_suggested"] = upgrade_suggested
                event(
                    "product_request_routing",
                    classification=route,
                    mode_requested=mode_requested,
                    route_effective=route_effective,
                    upgrade_suggested=upgrade_suggested,
                    path=("simple_grounded_rag" if (simple_product_request or force_quick_path) else "s3_planning"),
                    planner_required=not (simple_product_request or force_quick_path),
                    condition=condition,
                    detected_domains=list(understanding.domains),
                )
                event("request_understanding", **understanding.to_dict())

            all_chunks = self.source_store.chunks(source_ids)
            if product_mode:
                # 13/12: hai bản của cùng một quy chế (7% và 8%) cùng nằm trong phạm vi: chỉ đọc bản đang áp dụng
                doc_versions = current_versions(shown_query or query, all_chunks)
                if doc_versions["dropped"]:
                    stale = set(doc_versions["dropped"])
                    all_chunks = [c for c in all_chunks if c.source_id not in stale]
                    source_ids = list(dict.fromkeys(c.source_id for c in all_chunks))
                    event("current_versions_selected", **doc_versions)
            # Bước điều phối "chọn nguồn tri thức" (23/11): chỉ ô chat sản phẩm; điều kiện A và thực nghiệm giữ nguyên.
            knowledge_on = bool(product_mode and condition != "A")
            has_docs = bool(all_chunks)
            corpus_names = list(dict.fromkeys(c.source_name for c in all_chunks)) if has_docs else None
            sources_only_constraint = bool(product_mode and "sources_only" in conversation_context.state.active_constraints)
            bound = knowledge_on and (sources_only_constraint or doc_bound(effective_query, _DOC_HINT.get() if has_docs else None, corpus_names=corpus_names))
            if knowledge_on:
                effective["knowledge_source"] = {"has_documents": has_docs, "document_bound": bound}
                event("knowledge_source_policy", has_documents=has_docs, document_bound=bound)

            async def by_source(task_id, domain, question, evidence, run_docs, *, stream=False, search=None, bm25_max: float = 0.0):
                """Chọn nguồn cho một việc: tài liệu (run_docs như cũ), kiến thức chung, hoặc cả hai.
                Câu gắn với tài liệu không bao giờ chuyển sang kiến thức chung."""
                if not knowledge_on:
                    return await run_docs(None, evidence)
                source = choose_source(question, len(evidence), bound=bound)
                try:
                    role = profile(domain)["name"]
                except Exception:
                    role = "General Assistant"

                in_org = bool(getattr(self.source_store, "space_id", None))

                async def general(had_docs):
                    return await answer_general(provider, question, metrics, task_id=task_id, domain=domain, role=role,
                                                reply_language=answer_language, had_documents=had_docs,
                                                max_output_tokens=cfg.synthesis_max_output_tokens,
                                                user_request=query, stream=stream, in_org=in_org)

                if source == GENERAL:
                    result = await general(has_docs)
                else:
                    hint = BOTH_HINT if source == BOTH else None
                    result = await run_docs(hint, evidence)
                    if search is not None and result.status != "COMPLETE" and agent_tools_enabled():
                        # công cụ của tác tử (23/11): thiếu thông tin thì tự tìm thêm tài liệu theo điều còn thiếu, làm lại một lần
                        extra = await search(tool_query(question, result.missing_information))
                        event("agent_tool", task_id=task_id, domain=domain, tool="search", added=len(extra))
                        if extra:
                            evidence = [*evidence, *extra]
                            again = await run_docs(hint, evidence)
                            event("agent_tool_result", task_id=task_id, domain=domain, tool="search", before=result.status, after=again.status)
                            if status_rank(again.status) > status_rank(result.status):
                                result = again
                    if result.status == "NO_EVIDENCE" and evidence and (not stream or bm25_max >= 1.5):
                        # việc con có đoạn tài liệu (hoặc khớp BM25 rõ) mà tác tử vẫn báo không có: hỏi lại một lần tập trung 4 đoạn đầu
                        # 09/12 (X01): thêm 3 đoạn khớp từ khóa nhất; 4 đoạn đầu theo vector bỏ sót Điều 35 ("báo trước 45 ngày")
                        from app.retrieval.hybrid import bm25_scores
                        bm_q = bm25_scores(question, evidence)
                        by_bm = sorted(evidence, key=lambda c: -bm_q.get(c.chunk_id, 0.0))
                        focus_ev = list({c.chunk_id: c for c in [*evidence[:2], *by_bm[:3]]}.values())
                        retry_q = f"{query}\n\n(Phần cần trả lời: {question})" if query != question else query
                        retry = await answer_vanilla(provider, retry_q, focus_ev, metrics,
                                                     reply_language=answer_language, product=True,
                                                     max_output_tokens=cfg.synthesis_max_output_tokens)
                        event("knowledge_source_retry", task_id=task_id, status=retry.status, bm25_max=bm25_max)
                        if retry.status != "NO_EVIDENCE":
                            retry.task_id, retry.domain = task_id, domain
                            result = retry
                    # nhiệm vụ con do planner viết lại thường mất chữ "bao nhiêu/mức/thời hạn": xét cả câu hỏi gốc của người dùng
                    if result.status == "NO_EVIDENCE" and not bound and not asks_document_fact(question, bool(evidence)) \
                            and not asks_document_fact(query, bool(evidence)):
                        result = await general(True)  # tài liệu có nhưng không nói tới: trả lời phổ thông, nói rõ tài liệu không có
                    elif source == BOTH and "Kiến thức chung:" in result.answer:
                        result.source = BOTH
                event("knowledge_source", task_id=task_id, domain=domain, source=result.source, evidence_chunks=len(evidence))
                return result

            if condition == "A" or ((simple_product_request or force_quick_path) and resume_from is None):
                cancel_token.check()
                # BUG-CHAT-02: Yêu cầu viết lại / rút gọn / đổi định dạng câu trả lời vừa rồi -> truyền thẳng câu trả lời trước của trợ lý
                is_reformat_prev = bool(
                    knowledge_on
                    and conversation_context.last_assistant_answer
                    and _REFORMAT_PREV_RE.search(effective_query)
                )
                # BUG-CHAT-08: Câu hỏi kiến thức phổ thông ngoài lề, debug code/SQL hoặc hỏi nhớ bối cảnh hội thoại -> không kéo RAG HR lạc đề
                is_direct_general = bool(knowledge_on and is_direct_general_or_meta(effective_query, bound=bound))
                if is_reformat_prev or is_direct_general:
                    r0 = time.perf_counter()
                    task = Task(task_id="T1", goal=effective_query, domain="general")
                    if is_reformat_prev:
                        gen_prompt = (
                            f"{effective_query}\n\n"
                            f"[CÂU TRẢ LỜI TRƯỚC CẦN VIẾT LẠI / ĐỊNH DẠNG LẠI — giữ nguyên dữ kiện và số liệu đúng từ nội dung này, chỉ đổi hình thức theo yêu cầu mới]:\n"
                            f"{conversation_context.last_assistant_answer}"
                        )
                        suppress_lbl = True
                    else:
                        conv_ctx_for_meta = conversation_context.recent_turns_snippet(1400) if conversation_context.text else ""
                        is_meta_q = bool(re.search(r"\b(nhớ|tên|vị\s+trí|lúc\s+nãy|remember\s+my)\b", effective_query, re.I))
                        gen_prompt = (
                            f"{effective_query}\n\n[LỊCH SỬ HỘI THOẠI HIỆN TẠI]:\n{conv_ctx_for_meta}"
                            if (is_meta_q and conv_ctx_for_meta)
                            else effective_query
                        )
                        suppress_lbl = is_meta_q
                    result = await answer_general(
                        provider,
                        gen_prompt,
                        metrics,
                        task_id="T1",
                        domain="general",
                        role="General Assistant",
                        reply_language=answer_language,
                        had_documents=has_docs,
                        max_output_tokens=cfg.synthesis_max_output_tokens,
                        user_request=query,
                        stream=True,
                        in_org=bool(getattr(self.source_store, "space_id", None)),
                        suppress_label=suppress_lbl,
                    )
                    metrics.generation_latency_ms += int((time.perf_counter() - r0) * 1000)
                    event("knowledge_source", task_id="T1", domain="general", source=GENERAL, evidence_chunks=0)
                    event("task_completed", result=asdict(result))
                    tasks[:] = [task]
                    task_results[:] = [result]
                    answer = result.answer
                else:
                    r0 = time.perf_counter()
                    retrieval_trace: dict = {}
                    quick_aspects = _extract_quick_aspects(simple_retrieval_query) if product_mode else []
                    if product_mode and len(quick_aspects) >= 2:
                        candidates = await self._retrieve_multi_aspect(
                            True,
                            quick_aspects,
                            all_chunks,
                            top_k=max(cfg.task_top_k, 10),
                            min_score=cfg.retrieval_min_score,
                            source_ids=source_ids,
                            fallback_trace=retrieval_trace,
                        )
                    else:
                        candidates = await self._retrieve_async(
                            product_mode,
                            simple_retrieval_query,
                            all_chunks,
                            top_k=cfg.task_top_k,
                            min_score=cfg.retrieval_min_score,
                            source_ids=source_ids,
                            fallback_trace=retrieval_trace,
                            hybrid=product_mode,
                        )
                    metrics.retrieval_latency_ms += int((time.perf_counter() - r0) * 1000)
                    candidates, retrieval_trace = await self._expand_cross_lingual_and_gate(
                        provider=provider,
                        product_mode=product_mode,
                        knowledge_on=knowledge_on,
                        has_docs=has_docs,
                        bound=bound,
                        query_for_gate=effective_query,
                        retrieval_q=simple_retrieval_query,
                        answer_language=answer_language,
                        all_chunks=all_chunks,
                        candidates=candidates,
                        retrieval_trace=retrieval_trace,
                        top_k=cfg.task_top_k,
                        min_score=cfg.retrieval_min_score,
                        source_ids=source_ids,
                        metrics=metrics,
                        event=event,
                    )
                    if product_mode:
                        candidates = _pin_named_document_content(simple_retrieval_query, candidates, all_chunks, retrieval_trace)
                        candidates = _pin_year_table_rows(simple_retrieval_query, candidates, all_chunks, retrieval_trace)
                        candidates = _pin_quoted_dates(simple_retrieval_query, candidates, all_chunks, retrieval_trace)
                        candidates = _pin_code_rows(simple_retrieval_query, candidates, all_chunks, retrieval_trace)
                        candidates = _lead_order_prices(query, query, candidates, all_chunks, retrieval_trace)
                        candidates = _annotate_locators(candidates, all_chunks)
                    metrics.retrieved_chunks += len(candidates)
                    bm25_prio = set(
                        (retrieval_trace.get("from_bm25_only") or [])
                        + (retrieval_trace.get("locator_pinned") or [])
                        + (retrieval_trace.get("aspect_priority_ids") or [])
                        + (retrieval_trace.get("source_coverage_pinned") or [])
                    ) or None
                    effective_ev_budget = cfg.max_context_tokens
                    if product_mode:
                        _nctx = max(2048, int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096))
                        effective_ev_budget = min(
                            max(cfg.max_context_tokens, int(_nctx * 0.50)),
                            max(1000, int(_nctx * 0.55)),
                        )
                    selected, budget_dropped = apply_token_budget(candidates, effective_ev_budget, priority_ids=bm25_prio)
                    metrics.selected_chunks += len(selected)
                    metrics.dropped_chunks += len(budget_dropped)
                    metrics.context_chars += sum(len(c.text) for c in selected)
                    metrics.context_tokens_est += sum(estimate_tokens(c.text) for c in selected)
                    # 23/11+26/11 (V5): tính người trả lời TRƯỚC khi phát vanilla_retrieval để RAG gửi hồ sơ tới đúng chuyên gia ngành (không gửi nhầm Integrator)
                    answerer = simple_answerer(agent_selection) if product_mode and condition != "A" else "general"
                    event(
                        "vanilla_retrieval",
                        domain=answerer,
                        retrieval_backend=self.retrieval_backend,
                        retrieval_fallback=retrieval_trace or None,
                        candidates=[c.chunk_id for c in candidates],
                        selected=[c.chunk_id for c in selected],
                        doc_names=_doc_names_of(selected),
                        dropped=budget_dropped,
                        query_variants=[{"label": v.label, "language": v.language} for v in build_query_variants(simple_retrieval_query)],
                    )
                    task = Task(task_id="T1", goal=effective_query, domain=answerer)
                    if answerer != "general":
                        event("task_started", task_id="T1", domain=answerer, task_goal=effective_query[:120])
                    cancel_token.check()
                    g0 = time.perf_counter()
                    ltm_block = long_term_memory_block if product_mode else ""
                    is_correction_turn = bool(product_mode and _CORRECTION_TURN_RE.search(effective_query))
                    has_state_context = bool(
                        product_mode
                        and (
                            follow_up
                            or conversation_context.state.active_constraints
                            or conversation_context.state.facts
                            or conversation_context.recalled_turns
                            or ltm_block
                            or is_correction_turn
                        )
                    )
                    conv_snip = conversation_context.recent_turns_snippet(1400, drop_assistant=True) if has_state_context else ""
                    # BUG-CHAT-02/03: Ở nhánh RAG cho câu hỏi mới, chỉ giữ trạng thái cấu trúc (ràng buộc, dữ kiện đính chính)
                    # và câu [USER] trước — tuyệt đối không bơm nguyên văn đoạn [ASSISTANT] cũ để model 4B không chép lặp câu trả lời cũ!
                    if conv_snip:
                        conv_snip = "\n".join(
                            ln for ln in conv_snip.splitlines()
                            if not ln.lstrip().startswith("[ASSISTANT]") and "(ASSISTANT)" not in ln
                        ).strip()
                    correction_guard = (
                        "[LƯU Ý ĐÍNH CHÍNH SỐ LIỆU]: Người dùng vừa sửa số liệu mới ở câu này. "
                        "TUYỆT ĐỐI KHÔNG chép lại các con số trung gian hay kết quả tính toán từ lượt trước; "
                        "hãy tính lại toàn bộ từ đầu CHỈ dùng con số mới bằng [[= ... ]]."
                        if is_correction_turn
                        else ""
                    )
                    # Ngữ cảnh đặt TRƯỚC, câu hỏi hiện tại đặt CUỐI và gắn nhãn: model 4B từng trả lời lại câu cũ khi câu mới
                    # đứng đầu còn câu [USER] cũ đứng sau ("Còn làm thêm ngày nghỉ hằng tuần thì sao?" → lặp 300% ngày lễ).
                    answer_query = (
                        "\n\n".join(
                            part for part in (
                                (f"[TRẠNG THÁI & NGỮ CẢNH HỘI THOẠI — chỉ dùng để giữ ràng buộc, đại từ và dữ kiện người dùng đã đính chính; KHÔNG phải bằng chứng tài liệu]:\n{conv_snip}" if conv_snip else ""),
                                (f"(Ngữ cảnh chủ đề trước — CHỈ dùng để hiểu ý ngầm nếu câu hiện tại thiếu chủ ngữ, TUYỆT ĐỐI KHÔNG trả lời lại câu hỏi cũ này: {follow_up})" if (follow_up and not _follow_up_keeps_new_focus(retrieval_base_query)) else ""),
                                correction_guard,
                                ltm_block,
                                (f"{CURRENT_QUESTION_MARK} (chỉ trả lời đúng câu này; nếu là câu hỏi tiếp nối thì trả lời phần MỚI được hỏi, không lặp lại câu trả lời của lượt trước): {effective_query}"
                                 if (follow_up or conv_snip) else effective_query),
                            ) if part
                        )
                        if has_state_context else effective_query
                    )
                    role = profile(answerer) if answerer != "general" else None
                    result = await by_source(
                        "T1", answerer, answer_query, selected,
                        lambda hint, ev: answer_vanilla(provider, answer_query, ev, metrics, reply_language=answer_language, product=product_mode,
                                                    max_output_tokens=cfg.synthesis_max_output_tokens if product_mode else None, extra_hint=hint,
                                                    role=role),
                        stream=True,
                        bm25_max=float(retrieval_trace.get("bm25_max") or 0.0))
                    result.domain = answerer
                    # 23/11: Reviewer soát cả câu đơn giản (chỉ khi không ở chế độ Hỏi nhanh mặc định - AI-QCK-06)
                    if product_mode and condition != "A" and mode_requested != "quick" and reviewer_enabled() and result.source == "documents" \
                            and result.status != "NO_EVIDENCE" and selected and result.answer.strip():
                        event("review_started", task_id="T1")
                        r0 = time.perf_counter()
                        review = await review_answer(provider, result.answer, "\n".join(c.text for c in selected), metrics)
                        event("review_finished", task_id="T1", review_status=review["status"], checked=review["checked"],
                              unsupported=review["unsupported"], error=review.get("error"), latency_ms=int((time.perf_counter() - r0) * 1000))
                        if review["status"] == "ok" and review["unsupported"] and reviewer_revise_enabled():
                            event("review_revision", task_id="T1", unsupported=len(review["unsupported"]))
                            redo = await answer_vanilla(provider, answer_query, selected, metrics, reply_language=answer_language, product=True,
                                                        max_output_tokens=cfg.synthesis_max_output_tokens, role=role,
                                                        extra_hint=revision_note(review["unsupported"]))
                            if redo.answer.strip():
                                redo.task_id, redo.domain = "T1", answerer
                                result = redo
                    from app.core.answer_checks import order_items
                    if upgrade_suggested and result.answer.strip() and not _STRICT_JSON_RE.search(effective_query) \
                            and len(order_items(query, "\n".join(c.text or "" for c in selected))) < 2:  # báo giá đã tính đủ bằng mã
                        hint_msg = _localized_upgrade_hint(answer_language)
                        if "Điều phối" not in result.answer and "Orchestrate" not in result.answer and "Orchestration" not in result.answer and "オーケストレーション" not in result.answer:
                            result.answer = result.answer.rstrip() + hint_msg
                    if answerer != "general":
                        event("task_completed", result=asdict(result))
                    metrics.generation_latency_ms += int((time.perf_counter() - g0) * 1000)
                    tasks[:] = [task]
                    task_results[:] = [result]
                    answer = result.answer
            elif resume_from and resume_from.get("tasks"):
                cancel_token.check()
                route_effective = "orchestrate_resumed"
                tasks[:] = [Task(**t) for t in resume_from["tasks"]]
                resumed_verified = dict(resume_from.get("verified_tasks") or {})
                validate_tasks(tasks)
                ordered = topological_order(tasks)
                event(
                    "run_resumed",
                    resumed_from_run_id=run_id,
                    attempt_no=attempt_no,
                    skipped_verified_tasks=sorted(resumed_verified.keys()),
                    remaining_tasks=[t.task_id for t in ordered if t.task_id not in resumed_verified],
                )
                task_results.clear()
                completed: dict[str, TaskResult] = {}
                product_evidence: list[str] = []
                product_evidence_seen: set[str] = set()
                chunks_by_id = {c.chunk_id: c for c in all_chunks}
                # Khôi phục ngay các task đã được checkpoint xác thực (AI-JOB-08: không chạy lại LLM)
                for t in ordered:
                    cp = resumed_verified.get(t.task_id)
                    if cp and isinstance(cp.get("result"), dict):
                        res_obj = TaskResult(**cp["result"])
                        completed[t.task_id] = res_obj
                        task_results.append(res_obj)
                        for cid in (cp.get("evidence_ids") or res_obj.evidence_ids or []):
                            ch = chunks_by_id.get(cid)
                            if ch and cid not in product_evidence_seen:
                                product_evidence_seen.add(cid)
                                product_evidence.append(_evidence_with_source(ch))
                run_token_cap = max(PRODUCT_RUN_TOKEN_FLOOR, cfg.max_run_tokens) - prior_tokens
                per_task_budget = max(1400, cfg.max_context_tokens // max(1, len(tasks)))
                for task in ordered:
                    if task.task_id in completed:
                        continue
                    cancel_token.check()
                    event("task_started", task_id=task.task_id, domain=task.domain, task_goal=str(task.goal or "")[:120])
                    dep_ctx = " ".join(completed[d].answer for d in task.depends_on if d in completed)
                    dep_ctx = re.sub(r"\[?src_[0-9a-f]+_c\d+\]?", " ", dep_ctx)
                    dep_ctx = re.sub(r"\bEVIDENCE\b", " ", dep_ctx)
                    dep_ctx = " ".join(dep_ctx.split())[:180].strip()
                    retr_q = f"{_task_query(task, query)} {dep_ctx}".strip()
                    _resume_kw = {"hybrid": bool(product_mode)}
                    candidates = await self._retrieve_async(
                        product_mode,
                        retr_q,
                        all_chunks,
                        top_k=cfg.task_top_k,
                        min_score=cfg.retrieval_min_score,
                        source_ids=source_ids,
                        fallback_trace={},
                        **_resume_kw,
                    )
                    selected, _ = apply_token_budget(candidates, per_task_budget)
                    upstream = [completed[d] for d in task.depends_on if d in completed]
                    res_obj = await by_source(
                        task.task_id, task.domain, task.goal, selected,
                        lambda hint, ev: execute_task(provider, task, ev, metrics, reply_language=answer_language, upstream=upstream,
                                                      product=product_mode, user_request=query if product_mode else None, extra_hint=hint,
                                                      other_goals=[t.goal for t in ordered if t.task_id != task.task_id] if product_mode else None),
                    )
                    completed[task.task_id] = res_obj
                    task_results.append(res_obj)
                    for c in selected:
                        if c.chunk_id not in product_evidence_seen:
                            product_evidence_seen.add(c.chunk_id)
                            product_evidence.append(_evidence_with_source(c))
                    event("task_completed", result=asdict(res_obj))
                    if checkpoint_session_factory is not None and owner_user_id:
                        try:
                            commit_task_checkpoint(
                                checkpoint_session_factory,
                                run_id=run_id,
                                owner_user_id=owner_user_id,
                                space_id=space_id,
                                conversation_id=conversation_id,
                                attempt_no=attempt_no,
                                task_id=task.task_id,
                                status=res_obj.status,
                                result_dict=asdict(res_obj),
                                evidence_ids=[c.chunk_id for c in selected],
                                llm_calls_used=prior_calls + metrics.llm_calls,
                                tokens_used=prior_tokens + metrics.input_tokens + metrics.output_tokens,
                            )
                        except Exception:
                            _log.warning("Bỏ qua lỗi phụ", exc_info=True)
                    if metrics.input_tokens + metrics.output_tokens > max(1000, run_token_cap):
                        event("run_budget_exceeded", total_tokens=prior_tokens + metrics.input_tokens + metrics.output_tokens)
                        break
                skipped = budget_skipped_results(ordered, completed) if product_mode else []
                if skipped:
                    event("tasks_skipped_budget", task_ids=[r.task_id for r in skipped])
                    task_results.extend(skipped)
                cancel_token.check()
                event("synthesis_started", task_count=len(task_results))
                _nctx_s = max(2048, int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096))
                if product_mode:
                    synth_limit = min(2600, max(cfg.synthesis_max_output_tokens, 1400 + 300 * len(task_results))) if _nctx_s >= 8192 else cfg.synthesis_max_output_tokens
                else:
                    synth_limit = None
                answer = await synthesize(
                    provider, query, task_results, metrics, reply_language=answer_language,
                    max_output_tokens=synth_limit, evidence_text="\n".join(product_evidence) if product_mode else None,
                )
            else:
                cancel_token.check()
                planning_request = (
                    "\n\n".join((f"CURRENT USER REQUEST:\n{query}",
                                 f"PREVIOUS USER REQUEST (reference only; not source evidence):\n{follow_up}"))
                    if follow_up else _planning_request_with_conversation_context(query, conversation_context)
                )
                if understanding is None:
                    understanding = understand_request(query)
                    event("request_understanding", **understanding.to_dict())
                extraction_started = time.perf_counter()
                try:
                    extraction = await extract_obligations_and_concerns(
                        provider, query, metrics
                    )
                except Exception as exc:
                    metrics.generation_latency_ms += int(
                        (time.perf_counter() - extraction_started) * 1000
                    )
                    event(
                        "obligation_concern_extraction",
                        status="FAILED",
                        error_type=type(exc).__name__,
                        error=_safe_warning(exc),
                    )
                    raise ValueError(
                        "Obligation and concern extraction failed: "
                        f"{type(exc).__name__}"
                    ) from exc
                metrics.generation_latency_ms += int(
                    (time.perf_counter() - extraction_started) * 1000
                )
                event(
                    "obligation_concern_extraction",
                    status="COMPLETE",
                    obligations=[asdict(item) for item in extraction.obligations],
                    concerns=[asdict(item) for item in extraction.concerns],
                )

                planning_context = ""
                planning_hits = []
                fallback_reason = "planning_retrieval_disabled_by_condition"
                if flags["P"]:
                    retrieval_started = time.perf_counter()
                    planning_hits = (await asyncio.to_thread(self.planning.search, query, top_k=cfg.planning_top_k,
                                                             min_score=cfg.retrieval_min_score)
                                     if product_mode else
                                     self.planning.search(query, top_k=cfg.planning_top_k, min_score=cfg.retrieval_min_score))
                    metrics.retrieval_latency_ms += int(
                        (time.perf_counter() - retrieval_started) * 1000
                    )
                    planning_context = "\n\n".join(f"[{c.chunk_id}] {c.text}" for c in planning_hits)
                    fallback_reason = (
                        None
                        if planning_hits
                        else "no_planning_evidence_selected; continuing without retrieved planning context"
                    )
                event(
                    "planning_retrieval",
                    enabled=flags["P"],
                    scorer_version=PLANNING_SCORER_VERSION,
                    min_score=cfg.retrieval_min_score,
                    selected=[c.chunk_id for c in planning_hits],
                    selected_evidence=[
                        {"evidence_id": c.chunk_id, "score": c.score}
                        for c in planning_hits
                    ],
                    fallback_reason=fallback_reason,
                )

                g0 = time.perf_counter()
                plan_output_cap = max(1200, cfg.task_plan_max_output_tokens) if product_mode else cfg.task_plan_max_output_tokens
                planning_result = await decompose_plan(
                    provider,
                    planning_request,
                    planning_context,
                    metrics,
                    extraction=extraction,
                    max_repairs=1,
                    max_output_tokens=plan_output_cap,
                )
                metrics.generation_latency_ms += int((time.perf_counter() - g0) * 1000)
                plan = planning_result.plan
                event(
                    "planning_generation",
                    semantic_preservation_version=PLANNER_SEMANTICS_VERSION,
                    status=planning_result.status,
                    task_ids=[] if plan is None else [task.task_id for task in plan.tasks],
                    repair_attempted=planning_result.repair_attempted,
                    warnings=list(planning_result.warnings),
                )
                if planning_result.repair_attempted:
                    event(
                        "planning_repair",
                        phase="parse",
                        attempt=1,
                        accepted=plan is not None,
                        errors=list(planning_result.warnings),
                    )
                used_product_fallback = False
                if plan is None:
                    failure_details = planning_result.warnings or [
                        "TaskPlan generation did not produce a plan"
                    ]
                    event(
                        "plan_verification",
                        phase="initial",
                        valid=False,
                        skipped=True,
                        errors=failure_details,
                        repair_attempted=planning_result.repair_attempted,
                    )
                    if product_mode:
                        plan = _product_fallback_plan(query, extraction, None)
                        verification = verify_task_plan(plan)
                        used_product_fallback = True
                        event("plan_fallback", reason="task_plan_generation_failed", task_count=len(plan.tasks))
                    else:
                        event("planning_rejected", reason="task_plan_generation_failed")
                        raise ValueError("TaskPlan generation failed")

                if not used_product_fallback:
                    verification = verify_task_plan(plan)
                    repair_decision = decide_repair(
                        verification,
                        repair_attempted=planning_result.repair_attempted,
                    )
                    event(
                        "plan_verification",
                        phase="initial",
                        valid=verification.valid,
                        action=repair_decision.action,
                        errors=list(verification.errors),
                        covered_obligations=list(verification.covered_obligations),
                        missing_required_obligations=list(
                            verification.missing_required_obligations
                        ),
                        covered_concerns=list(verification.covered_concerns),
                        missing_concerns=list(verification.missing_concerns),
                        misrouted_concerns=list(verification.misrouted_concerns),
                        task_coverage=verification.task_coverage,
                        repair_attempted=planning_result.repair_attempted,
                    )

                    if repair_decision.action == "REPAIR":
                        repair_prompt = build_semantic_task_plan_repair_prompt(
                            plan,
                            verification.errors,
                            missing_concern_ids=tuple(dict.fromkeys(
                                (*verification.missing_concerns, *verification.misrouted_concerns)
                            )),
                            missing_obligation_ids=verification.missing_required_obligations,
                        )
                        repaired_plan = None
                        repaired_verification = None
                        repair_error_type = None
                        repair_error_message = None
                        repair_started = time.perf_counter()
                        try:
                            repaired_output = await generate_task_plan(
                                provider,
                                user=repair_prompt,
                                extraction=extraction,
                                max_output_tokens=plan_output_cap,
                            )
                            metrics.add_usage(repaired_output.usage)
                            repaired_plan = parse_task_plan_output(
                                repaired_output.text,
                                plan.request,
                                extraction,
                            )
                            repaired_plan = canonicalize_task_plan(repaired_plan)
                            repaired_verification = validate_repaired_plan(
                                plan, repaired_plan
                            )
                        except Exception as exc:
                            repair_error_type = type(exc).__name__
                            repair_error_message = str(exc)
                        finally:
                            metrics.generation_latency_ms += int(
                                (time.perf_counter() - repair_started) * 1000
                            )

                        repair_accepted = bool(
                            repaired_verification is not None
                            and repaired_verification.valid
                        )
                        event(
                            "planning_repair",
                            phase="semantic_verification",
                            attempt=1,
                            accepted=repair_accepted,
                            errors=(
                                []
                                if repaired_verification is None
                                else list(repaired_verification.errors)
                            ),
                            error_type=repair_error_type,
                        )
                        event(
                            "plan_verification",
                            phase="post_repair",
                            valid=repair_accepted,
                            task_coverage={} if repaired_verification is None else repaired_verification.task_coverage,
                            errors=(
                                [repair_error_message]
                                if repaired_verification is None
                                and repair_error_message
                                else []
                                if repaired_verification is None
                                else list(repaired_verification.errors)
                            ),
                        )
                        if not repair_accepted:
                            # Bước sửa tất định: chép nguyên văn nghĩa vụ vào nhiệm vụ rồi kiểm tra lại bằng đúng bộ kiểm tra cũ.
                            anchored, anchored_verification, anchor_changes = anchor_and_verify(repaired_plan or plan)
                            event("plan_anchoring", source=("repaired" if repaired_plan else "initial"), accepted=anchored_verification.valid,
                                  changes=anchor_changes, errors=list(anchored_verification.errors), task_coverage=anchored_verification.task_coverage,
                                  tasks=[asdict(t) for t in anchored.tasks])
                            if not anchored_verification.valid:
                                if product_mode:
                                    repaired_plan = _product_fallback_plan(query, extraction, anchored)
                                    repaired_verification = anchored_verification
                                    used_product_fallback = True
                                    event("plan_fallback", reason="task_plan_failed_verification_after_repair", task_count=len(repaired_plan.tasks))
                                else:
                                    event(
                                        "planning_rejected",
                                        reason="task_plan_failed_verification_after_repair",
                                    )
                                    raise ValueError(
                                        "TaskPlan failed verification after one bounded repair"
                                    )
                            else:
                                repaired_plan, repaired_verification = anchored, anchored_verification
                        plan = repaired_plan
                        verification = repaired_verification
                    elif repair_decision.action == "REJECT":
                        anchored, anchored_verification, anchor_changes = anchor_and_verify(plan)
                        event("plan_anchoring", source="initial", accepted=anchored_verification.valid,
                              changes=anchor_changes, errors=list(anchored_verification.errors), task_coverage=anchored_verification.task_coverage)
                        if not anchored_verification.valid:
                            if product_mode:
                                plan = _product_fallback_plan(query, extraction, anchored)
                                verification = anchored_verification
                                used_product_fallback = True
                                event("plan_fallback", reason="task_plan_verification_failed", task_count=len(plan.tasks))
                            else:
                                event(
                                    "planning_rejected",
                                    reason="task_plan_verification_failed",
                                    errors=list(verification.errors),
                                )
                                raise ValueError("TaskPlan verification failed")
                        else:
                            plan, verification = anchored, anchored_verification

                tasks[:] = list(plan.tasks)
                event("decomposition", tasks=[asdict(t) for t in tasks])
                if flags["N"]:
                    tasks, removed = normalize_tasks(tasks)
                    metrics.duplicate_tasks_removed += removed
                    event("normalization", removed=removed, tasks=[asdict(t) for t in tasks])
                    normalized_plan = TaskPlan(
                        request=plan.request,
                        obligations=list(plan.obligations),
                        concerns=list(plan.concerns),
                        tasks=tasks,
                    )
                    verification = verify_task_plan(normalized_plan)
                    event(
                        "plan_verification",
                        phase="post_normalization",
                        valid=verification.valid,
                        errors=list(verification.errors),
                        covered_obligations=list(verification.covered_obligations),
                        missing_required_obligations=list(
                            verification.missing_required_obligations
                        ),
                        covered_concerns=list(verification.covered_concerns),
                        missing_concerns=list(verification.missing_concerns),
                        misrouted_concerns=list(verification.misrouted_concerns),
                    )
                    if not verification.valid and not used_product_fallback:
                        if product_mode:
                            event("plan_fallback", reason="normalization_invalidated_task_plan", task_count=len(tasks))
                        else:
                            event(
                                "planning_rejected",
                                reason="normalization_invalidated_task_plan",
                                errors=list(verification.errors),
                            )
                            raise ValueError(
                                "Task normalization invalidated the verified TaskPlan"
                            )
                validate_tasks(tasks)
                ordered = topological_order(tasks)
                if product_mode and checkpoint_session_factory is not None and owner_user_id:
                    try:
                        save_run_snapshot(
                            checkpoint_session_factory,
                            run_id=run_id,
                            owner_user_id=owner_user_id,
                            space_id=space_id,
                            conversation_id=conversation_id,
                            attempt_no=attempt_no,
                            snapshot={
                                "query": query,
                                "condition": condition,
                                "mode_requested": mode_requested,
                                "source_ids": source_ids,
                                "source_snapshot_id": source_snapshot,
                                "config_hash": cfg.config_hash(),
                                "domain_pack": active_pack_name(),
                                "tasks": [asdict(t) for t in tasks],
                            },
                        )
                    except Exception:
                        _log.warning("Bỏ qua lỗi phụ", exc_info=True)
                event(
                    "validated_plan_handoff",
                    request=plan.request,
                    obligations=[asdict(item) for item in plan.obligations],
                    concerns=[asdict(item) for item in plan.concerns],
                    verification_valid=verification.valid,
                    task_coverage=verification.task_coverage,
                    tasks=[asdict(task) for task in tasks],
                    execution_order=[task.task_id for task in ordered],
                )
                task_results.clear()
                completed: dict[str, TaskResult] = {}
                product_evidence: list[str] = []  # đoạn đã đưa cho tác tử (khử trùng lặp theo chunk_id để Reviewer không bị cắt mất bằng chứng)
                product_evidence_seen: set[str] = set()
                per_task_budget = (
                    max(1400, cfg.max_context_tokens // max(1, len(tasks)))
                    if product_mode
                    else max(256, cfg.max_context_tokens // max(1, len(tasks)))
                )
                controller = ContextController(max_chars=per_task_budget * 3)
                budget_plan = None
                preview: dict[str, list[SourceChunk]] = {}
                preview_traces: dict[str, dict] = {}
                if flags["O"] and policy == "adaptive_qwen":
                    # Nhu cầu ước từ lượt truy xuất sơ bộ (chưa có ngữ cảnh phụ thuộc); giữ lại để tái dùng cho task độc lập (MA-03).
                    for task in ordered:
                        pt: dict = {}
                        sub_qs = _task_subqueries(task, query, len(ordered)) if product_mode else []
                        if product_mode and len(sub_qs) >= 2:
                            eff_k = min(12, max(cfg.task_top_k, len(sub_qs) * 2 + 2))
                            preview[task.task_id] = await self._retrieve_multi_aspect(
                                True,
                                sub_qs,
                                all_chunks,
                                top_k=eff_k,
                                min_score=cfg.retrieval_min_score,
                                source_ids=source_ids,
                                fallback_trace=pt,
                            )
                        else:
                            preview[task.task_id] = await self._retrieve_async(
                                product_mode,
                                _task_query(task, query),
                                all_chunks,
                                top_k=cfg.task_top_k,
                                min_score=cfg.retrieval_min_score,
                                source_ids=source_ids,
                                fallback_trace=pt,
                                hybrid=product_mode,
                            )
                        preview_traces[task.task_id] = pt
                    budget_total = max(cfg.max_context_tokens, 2200 * len(ordered)) if product_mode else cfg.max_context_tokens
                    budget_plan = plan_task_budgets(preview, budget_total)
                    event("adaptive_budget_plan", **budget_plan)
                async def run_one(task):
                    """Một việc con: tìm đoạn tài liệu, chọn theo ngân sách, giao tác tử. Không ghi vào kết quả chung."""
                    cancel_token.check()
                    event("task_started", task_id=task.task_id, domain=task.domain, task_goal=str(task.goal or "")[:120])  # Đợt 4+26/11 văn phòng 3D
                    raw_dep = " ".join(completed[d].answer for d in task.depends_on if d in completed)
                    dependency_context = re.sub(r"\[?src_[0-9a-f]+_c\d+\]?", " ", raw_dep)
                    dependency_context = re.sub(r"\bEVIDENCE\b", " ", dependency_context)
                    dependency_context = " ".join(dependency_context.split())[:180].strip()
                    retrieval_query = f"{_task_query(task, query)} {dependency_context}".strip()
                    r0 = time.perf_counter()
                    retrieval_trace: dict = {}
                    # MA-03: không lặp truy xuất 2 lần khi task độc lập đã có kết quả preview cùng query
                    if not dependency_context and task.task_id in preview:
                        candidates = list(preview[task.task_id])
                        retrieval_trace.update(preview_traces.get(task.task_id) or {})
                        retrieval_trace["reused_preview"] = True
                    else:
                        sub_qs = _task_subqueries(task, query, len(ordered)) if product_mode else []
                        if sub_qs and dependency_context:
                            # 13/12: câu ghép kết quả việc trước ("BÁO GIÁ … HOA MAI") từng kéo cả lượt tìm về tệp danh sách và bỏ sót quy định
                            # miễn phí giao hàng; luôn tìm bằng đúng mục tiêu của việc này trước
                            sub_qs = list(dict.fromkeys([str(task.goal).strip(), f"{sub_qs[0]} {dependency_context}".strip(), *sub_qs[1:]]))[:5]
                        if product_mode and len(sub_qs) >= 2:
                            eff_k = min(12, max(cfg.task_top_k, len(sub_qs) * 2 + 2))
                            candidates = await self._retrieve_multi_aspect(
                                True,
                                sub_qs,
                                all_chunks,
                                top_k=eff_k,
                                min_score=cfg.retrieval_min_score,
                                source_ids=source_ids,
                                fallback_trace=retrieval_trace,
                            )
                        else:
                            candidates = await self._retrieve_async(
                                product_mode,
                                retrieval_query,
                                all_chunks,
                                top_k=cfg.task_top_k,
                                min_score=cfg.retrieval_min_score,
                                source_ids=source_ids,
                                fallback_trace=retrieval_trace,
                                hybrid=product_mode,
                            )
                    metrics.retrieval_latency_ms += int((time.perf_counter() - r0) * 1000)
                    candidates, retrieval_trace = await self._expand_cross_lingual_and_gate(
                        provider=provider,
                        product_mode=product_mode,
                        knowledge_on=knowledge_on,
                        has_docs=has_docs,
                        bound=bound,
                        query_for_gate=task.goal,
                        retrieval_q=retrieval_query,
                        answer_language=answer_language,
                        all_chunks=all_chunks,
                        candidates=candidates,
                        retrieval_trace=retrieval_trace,
                        top_k=cfg.task_top_k,
                        min_score=cfg.retrieval_min_score,
                        source_ids=source_ids,
                        metrics=metrics,
                        event=event,
                        task_id=task.task_id,
                    )
                    if product_mode:  # như nhánh nhanh: câu nêu ≥2 số hiệu thì giữ bảng nội dung của từng văn bản được nêu
                        candidates = _pin_named_document_content(query, candidates, all_chunks, retrieval_trace)
                        # 10/12 (R1 S3R1-2): năm lấy từ mục tiêu tác tử; nhãn dòng bảng ("vùng I") khớp cả câu gốc vì planner hay viết mục tiêu bằng tiếng Anh
                        candidates = _pin_year_table_rows(task.goal, candidates, all_chunks, retrieval_trace,
                                                          label_query=f"{task.goal}\n{query}")
                        candidates = _pin_quoted_dates(query, candidates, all_chunks, retrieval_trace)
                        candidates = _pin_code_rows(query, candidates, all_chunks, retrieval_trace)
                        candidates = _lead_order_prices(task.goal, query, candidates, all_chunks, retrieval_trace)
                        candidates = _annotate_locators(candidates, all_chunks)
                    metrics.retrieved_chunks += len(candidates)
                    task_prio = set(
                        (retrieval_trace.get("locator_pinned") or [])
                        + (retrieval_trace.get("aspect_priority_ids") or [])
                        + (retrieval_trace.get("from_bm25_only") or [])
                        + (retrieval_trace.get("source_coverage_pinned") or [])
                    ) or None
                    if budget_plan is not None:
                        _nctx = max(2048, int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096))
                        _floor = 2200 if _nctx >= 8192 else 1500
                        task_lim = max(_floor, budget_plan["limits"][task.task_id]) if product_mode else budget_plan["limits"][task.task_id]
                        selected, dropped = TokenContextController(task_lim).select(candidates, priority_ids=task_prio if product_mode else None)
                    elif flags["O"]:
                        selected, dropped = controller.select(candidates)
                    else:
                        selected, dropped = candidates, []
                    if budget_plan is None:
                        selected, hard_dropped = apply_token_budget(selected, per_task_budget, priority_ids=task_prio if product_mode else None)
                        dropped = [*dropped, *hard_dropped]
                    metrics.selected_chunks += len(selected)
                    metrics.dropped_chunks += len(dropped)
                    metrics.context_chars += sum(len(c.text) for c in selected)
                    metrics.context_tokens_est += sum(estimate_tokens(c.text) for c in selected)
                    event(
                        "task_retrieval",
                        task_id=task.task_id,
                        domain=task.domain,
                        retrieval_backend=self.retrieval_backend,
                        retrieval_fallback=retrieval_trace or None,
                        candidates=[c.chunk_id for c in candidates],
                        selected=[c.chunk_id for c in selected],
                        doc_names=_doc_names_of(selected),
                        dropped=dropped,
                    )
                    g0 = time.perf_counter()
                    upstream = [completed[d] for d in task.depends_on if d in completed]
                    found_more: list[SourceChunk] = []

                    async def search_more(tool_q: str) -> list[SourceChunk]:
                        seen = {c.chunk_id for c in selected} | {c.chunk_id for c in found_more}
                        r1 = time.perf_counter()
                        more = await self._retrieve_async(product_mode, tool_q, all_chunks, top_k=cfg.task_top_k, min_score=cfg.retrieval_min_score,
                                                         source_ids=source_ids, fallback_trace={}, hybrid=product_mode)
                        metrics.retrieval_latency_ms += int((time.perf_counter() - r1) * 1000)
                        new = [c for c in more if c.chunk_id not in seen][:TOOL_SEARCH_CHUNKS]
                        found_more.extend(new)
                        return new

                    worker_user_req = query
                    if product_mode and (follow_up or conversation_context.state.active_constraints or conversation_context.recalled_turns):
                        hist_snip = conversation_context.recent_turns_snippet(650)
                        if hist_snip:
                            worker_user_req = f"{query}\n\n[NGỮ CẢNH HỘI THOẠI TRƯỚC ĐÓ]:\n{hist_snip}"
                    result = await by_source(
                        task.task_id, task.domain, task.goal, selected,
                        lambda hint, ev: execute_task(provider, task, ev, metrics, reply_language=answer_language, upstream=upstream,
                                                      product=product_mode, user_request=worker_user_req if product_mode else None, extra_hint=hint,
                                                      other_goals=[t.goal for t in ordered if t.task_id != task.task_id] if product_mode else None),
                        search=search_more if product_mode else None,
                        bm25_max=float(retrieval_trace.get("bm25_max") or 0.0))
                    metrics.generation_latency_ms += int((time.perf_counter() - g0) * 1000)
                    return result, [*selected, *found_more]

                run_token_cap = max(PRODUCT_RUN_TOKEN_FLOOR, cfg.max_run_tokens) if product_mode else cfg.max_run_tokens

                def record(task, result, selected) -> bool:
                    """Ghi kết quả theo thứ tự kế hoạch; trả True khi vượt ngân sách token của lượt."""
                    for c in selected:
                        if c.chunk_id not in product_evidence_seen:
                            product_evidence_seen.add(c.chunk_id)
                            product_evidence.append(_evidence_with_source(c))
                    completed[task.task_id] = result
                    task_results.append(result)
                    event("task_completed", result=asdict(result))
                    if product_mode and checkpoint_session_factory is not None and owner_user_id:
                        try:
                            commit_task_checkpoint(
                                checkpoint_session_factory,
                                run_id=run_id,
                                owner_user_id=owner_user_id,
                                space_id=space_id,
                                conversation_id=conversation_id,
                                attempt_no=attempt_no,
                                task_id=task.task_id,
                                status=result.status,
                                result_dict=asdict(result),
                                evidence_ids=[c.chunk_id for c in selected],
                                llm_calls_used=prior_calls + metrics.llm_calls,
                                tokens_used=prior_tokens + metrics.input_tokens + metrics.output_tokens,
                            )
                        except Exception:
                            _log.warning("Bỏ qua lỗi phụ", exc_info=True)
                    if metrics.input_tokens + metrics.output_tokens > run_token_cap:
                        event("run_budget_exceeded", total_tokens=metrics.input_tokens + metrics.output_tokens)
                        return True
                    return False

                parallel = task_parallel_limit() if product_mode else 1
                if parallel <= 1:
                    for task in ordered:
                        if record(task, *(await run_one(task))):
                            break
                else:
                    # Đợt 7: các việc không phụ thuộc nhau chạy cùng lúc, tối đa `parallel` việc; việc phụ thuộc chờ đợt trước.
                    waves = dependency_waves(ordered)
                    effective["task_parallel"] = parallel
                    event("parallel_execution", limit=parallel, waves=[[t.task_id for t in w] for w in waves])
                    gate = asyncio.Semaphore(parallel)

                    async def gated(task):
                        async with gate:
                            return await run_one(task)

                    for wave in waves:
                        outcomes = await asyncio.gather(*(gated(t) for t in wave))
                        if any([record(t, *o) for t, o in zip(wave, outcomes)]):
                            break
                skipped = budget_skipped_results(ordered, completed) if product_mode else []
                if skipped:
                    event("tasks_skipped_budget", task_ids=[r.task_id for r in skipped])
                    task_results.extend(skipped)
                cancel_token.check()
                event("synthesis_started", task_count=len(task_results))
                g0 = time.perf_counter()
                # Ô chat sản phẩm: nới giới hạn để câu trả lời nhiều ý không bị cắt; thực nghiệm giữ nguyên.
                _nctx_s = max(2048, int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096))
                if product_mode:
                    synth_limit = min(2600, max(cfg.synthesis_max_output_tokens, 1400 + 300 * len(task_results))) if _nctx_s >= 8192 else cfg.synthesis_max_output_tokens
                else:
                    synth_limit = None
                ltm_block = long_term_memory_block if product_mode else ""
                has_state_for_synth = bool(
                    product_mode
                    and (
                        follow_up
                        or conversation_context.state.active_constraints
                        or conversation_context.state.facts
                        or conversation_context.recalled_turns
                        or ltm_block
                    )
                )
                conv_snip_parts = [
                    conversation_context.recent_turns_snippet(1200) if has_state_for_synth else "",
                    ltm_block,
                ]
                conv_snip = "\n\n".join(p for p in conv_snip_parts if p) or None
                # 11/12 (đối chứng): kế hoạch chỉ còn một việc thì câu trả lời của Agent đó là câu trả lời cuối; gọi thêm bước
                # Tổng hợp chỉ chép lại. Bật PRODUCT_SINGLE_TASK_DIRECT=on (mặc định tắt, ô chat giữ nguyên).
                _direct = (product_mode and len(task_results) == 1 and task_results[0].status in ("COMPLETE", "PARTIAL")
                           and (task_results[0].answer or "").strip() and not has_state_for_synth
                           and os.getenv("PRODUCT_SINGLE_TASK_DIRECT", "off").strip().lower() in {"1", "on", "true", "yes"})
                if _direct:
                    event("synthesis_skipped", reason="single_task")
                    answer = task_results[0].answer
                else:
                    answer = await synthesize(provider, query, task_results, metrics, reply_language=answer_language, max_output_tokens=synth_limit,
                                              evidence_text="\n".join(product_evidence) if product_mode else None,
                                              conversation_snippet=conv_snip)
                metrics.generation_latency_ms += int((time.perf_counter() - g0) * 1000)
                if knowledge_on and task_results and all(r.source == GENERAL for r in task_results) \
                        and not any(m in answer for m in ("iến thức chung", "eneral knowledge")):
                    answer = f"{knowledge_label(answer_language, has_docs)}\n\n{answer}"  # bước tổng hợp bỏ nhãn: mã gắn lại
                # Reviewer đối chiếu từng ý với đoạn tài liệu đã dùng; phần kiến thức chung không có trong tài liệu nên không soát
                if product_mode and reviewer_enabled(complex_request=True) and all(r.source == "documents" for r in task_results):
                    event("review_started")
                    g0 = time.perf_counter()
                    review = await review_answer(provider, answer, "\n".join(product_evidence), metrics)
                    review_ms = int((time.perf_counter() - g0) * 1000)
                    metrics.generation_latency_ms += review_ms
                    event("review_finished", review_status=review["status"], checked=review["checked"],
                          unsupported=review["unsupported"], error=review.get("error"), latency_ms=review_ms)
                    if review["status"] == "ok" and review["unsupported"] and reviewer_revise_enabled():
                        # 23/11: Reviewer trả bài, Integrator viết lại một lần chỉ dựa trên kết quả các tác tử
                        event("review_revision", unsupported=len(review["unsupported"]))
                        event("synthesis_started", task_count=len(task_results), revision=True)
                        g0 = time.perf_counter()
                        revised = await synthesize(provider, query, task_results, metrics, reply_language=answer_language,
                                                   max_output_tokens=synth_limit, evidence_text="\n".join(product_evidence),
                                                   revision_note=revision_note(review["unsupported"]))
                        metrics.generation_latency_ms += int((time.perf_counter() - g0) * 1000)
                        if revised.strip() and not (revised.rstrip().endswith(":") and len(revised.strip()) < len(answer.strip()) * 0.7):
                            answer = revised
                    else:
                        answer = annotate(answer, review, answer_language)

            # 12/12 (demo A2): cảnh báo "Cần kiểm tra lại" của việc con không được rơi mất ở bước tổng hợp
            for r in task_results:
                for w in re.findall(r"^> \*\*Cần kiểm tra lại:\*\*.*$", r.answer or "", re.M):
                    if w not in (answer or ""):
                        answer = (answer or "").rstrip() + "\n\n" + w
            if product_mode and len(task_results) == 1 and task_results[0].source == "documents" and (_gap := only_gap(query, answer)):
                answer = task_results[0].answer = _gap
                task_results[0].status, task_results[0].citations = "NO_EVIDENCE", []
            status = "COMPLETE" if task_results and all(r.status == "COMPLETE" for r in task_results) else "PARTIAL"
            _ans_plain = re.sub(r"[*_`]+", "", answer or "")
            _GAP_MARKERS = (
                "không có thông tin",
                "không tìm thấy thông tin",
                "không được cung cấp",
                "không được đề cập",
                "không có dữ liệu",
                "chưa có dữ liệu",
                "tài liệu không đề cập",
                "tài liệu hiện có không đề cập",
                "tài liệu không nêu",
                "tài liệu không quy định",
                "chưa có thông tin",
                "chưa được quy định",
                "không đề cập đến",
                "không đề cập tới",
                "không có quy định về",
                "không đủ căn cứ",
                "không cung cấp dịch vụ",
                "không có dịch vụ",
                "không thấy đề cập",
                "không có trong tài liệu",
                "tài liệu không ghi",
                "tài liệu không chứa",
                "chưa thấy đề cập",
                "không quy định cụ thể",
                "không quy định mức",
            )
            # Bỏ qua câu chuyển nguồn kiểu "Phụ lục 01 không đề cập ..., nhưng Điều 3 trong hợp đồng chính quy định rõ."
            _CROSS_DOC_RESOLVED = (
                "nhưng điều",
                "nhưng mục",
                "nhưng hợp đồng",
                "nhưng tài liệu",
                "nhưng phụ lục",
                "quy định rõ",
                "được lấy từ",
                "được nêu tại",
                "được quy định tại",
            )
            _answer_declares_gap = any(
                any(m in s for m in _GAP_MARKERS) and not any(c in s for c in _CROSS_DOC_RESOLVED)
                for s in (seg.strip().casefold() for seg in re.split(r"(?<=[.!?])\s+|\n+", _ans_plain) if seg.strip())
            )
            _INTERNAL_MISSING = (
                "invalid citation locator",
                "no valid citation",
                "empty answer",
                "articles not found",
                "numbers not found",
                "reconciled no_evidence",
            )
            _has_real_missing = any(
                any(
                    m.strip() and not any(tag in m.casefold() for tag in _INTERNAL_MISSING)
                    for m in (r.missing_information or ())
                )
                for r in task_results
                if r.status == "PARTIAL"
            )
            if (
                product_mode
                and status == "COMPLETE"
                and _answer_declares_gap
                and any(r.source == "documents" for r in task_results)
                and not all(r.status == "NO_EVIDENCE" for r in task_results)
                and (len(task_results) <= 2 or any(r.status != "COMPLETE" for r in task_results))
            ):
                status = "PARTIAL"
            elif (
                product_mode
                and status == "PARTIAL"
                and len(task_results) > 1
                and any(r.status == "COMPLETE" for r in task_results)
                and not any(r.status in {"NO_EVIDENCE", "FAILED"} for r in task_results)
                and not (_has_real_missing and len(task_results) <= 3)
                and all(r.citations for r in task_results if r.source == "documents")
                and not any(r.invalid_citations for r in task_results)
                and "> **Cần kiểm tra lại:**" not in (answer or "")
                and "> **Lưu ý căn cứ:**" not in (answer or "")
                and "> **Reviewer:**" not in (answer or "")
                and (not _answer_declares_gap or (len(task_results) >= 4 and sum(1 for r in task_results if r.status == "COMPLETE") >= len(task_results) - 1))
            ):
                status = "COMPLETE"
            if task_results and all(r.status == "NO_EVIDENCE" for r in task_results):
                status = "NO_EVIDENCE"
            if product_mode:
                from app.core.answer_checks import drop_duplicate_tables
                answer = drop_duplicate_tables(strip_question_echo(answer, query))
                _sel = {str(i) for ev in events if ev.get("stage") in ("vanilla_retrieval", "task_retrieval") for i in ev.get("selected") or []}
                _sel_chunks = [c for c in all_chunks if c.chunk_id in _sel]
                answer = restore_units(expand_cross_refs(answer, _sel_chunks), _sel_chunks)
                answer = fix_doc_numbers(answer, "\n".join([c.text for c in _sel_chunks] + [c.source_name or "" for c in _sel_chunks]))
                _sel_srcs = {c.source_id for c in _sel_chunks}  # số hiệu luật thường ở đoạn đầu văn bản, không nằm trong đoạn đã chọn
                answer = fix_law_numbers(answer, "\n".join(c.text for c in all_chunks if c.source_id in _sel_srcs))
                answer = fix_doc_by_value(answer, [c for c in all_chunks if c.source_id in _sel_srcs])
                answer = name_lettered_sections(answer, _sel_chunks)
            # 30/11: ô chat sản phẩm ghi nguồn cho từng câu (một câu trả lời thường lấy ý từ nhiều trang)
            grounded = [r for r in task_results if r.source == "documents" and r.status != "NO_EVIDENCE"]
            if product_mode and attribution_enabled() and status != "NO_EVIDENCE" and len(grounded) == len(task_results) and grounded \
                    and not _STRICT_JSON_RE.search(query):
                read = list(dict.fromkeys(str(i) for ev in events if ev.get("stage") in ("vanilla_retrieval", "task_retrieval") for i in ev.get("selected") or []))
                cited = list(dict.fromkeys(str(c) for r in grounded for c in r.citations))
                by_id = {c.chunk_id: c for c in all_chunks}
                evidence = _annotate_locators([by_id[i] for i in dict.fromkeys(cited + read) if i in by_id], all_chunks)
                g0 = time.perf_counter()
                extra_allowed = numbers(query)
                for r in grounded:
                    extra_allowed.update(getattr(r, "computed_numbers", None) or ())
                # 09/12: "Tổng tiền làm thêm là 1.557.692,31" = tổng hai kết quả máy tính (865.384,62 + 692.307,69)
                comp = sorted({float(x) for x in extra_allowed if re.fullmatch(r"\d+(?:\.\d+)?", x) and float(x) >= 1000})[:12]
                extra_allowed |= {f"{a + b:.2f}" for i, a in enumerate(comp) for b in comp[i + 1:]}
                # số là kết quả phép tính nêu rõ trong câu trả lời, mọi toán hạng có trong tài liệu (5.700.000 − 5.310.000 = 390.000):
                # câu kết luận chứa số đó không bị ghi "Chưa thấy nguồn"
                extra_allowed |= _verified_arithmetic_results(answer, numbers("\n".join(c.text for c in evidence)) | extra_allowed)
                linked = await attach_sources(provider, answer, evidence, metrics, answer_language, extra_allowed=extra_allowed, given=query)
                metrics.generation_latency_ms += int((time.perf_counter() - g0) * 1000)
                event("sources_attached", attach_status=linked["status"], checked=linked["checked"], unsupported=len(linked["unsourced"]),
                      citations=linked["citations"], latency_ms=int((time.perf_counter() - g0) * 1000))
                if linked["status"] == "ok":
                    answer = linked["answer"]
                    if linked["unsourced"] and status == "COMPLETE":
                        status = "PARTIAL"  # 15/12 (kiểm toán QA-08): đã ghi "Chưa thấy nguồn" thì nhãn không được là "Đủ bằng chứng"
                    if len(grounded) == 1:  # một tác tử: nguồn đã đối chiếu thay nguồn mô hình tự khai
                        grounded[0].citations = list(linked["citations"])
                    else:
                        grounded[0].citations = list(dict.fromkeys([*grounded[0].citations, *(c for c in linked["citations"] if c not in cited)]))
            if product_mode and len(task_results) == 1 and (task_results[0].source == "documents" or space_id) and (
                    _unknown := unfounded_no(query, answer, "\n".join(c.text for c in _sel_chunks), general=task_results[0].source != "documents")):
                answer = task_results[0].answer = _unknown
                status = task_results[0].status = "NO_EVIDENCE"
                task_results[0].citations = []
                event("unfounded_no_replaced")
            if product_mode and status != "NO_EVIDENCE":
                from app.core.answer_checks import anchor_code_rows, backfill_code_rows
                _anchor_srcs = {c.source_id for c in all_chunks if c.chunk_id in set(re.findall(r"src_[0-9a-f]+_c\d+", answer))}
                _before_ids = set(re.findall(r"src_[0-9a-f]+_c\d+", answer))
                answer = backfill_code_rows(answer, query, [c for c in all_chunks if c.source_id in _anchor_srcs])
                _new_ids = [i for i in dict.fromkeys(re.findall(r"src_[0-9a-f]+_c\d+", answer)) if i not in _before_ids]
                if _new_ids and task_results:
                    event("table_rows_backfilled", chunks=_new_ids)
                    task_results[0].citations = list(dict.fromkeys([*task_results[0].citations, *_new_ids]))
                answer, _swaps = anchor_code_rows(answer, query, [c for c in all_chunks if c.source_id in _anchor_srcs])
                if _swaps:
                    event("citations_reanchored", swaps=_swaps)
                    for r in task_results:
                        r.citations = list(dict.fromkeys(_swaps.get(c, c) for c in r.citations))
            if product_mode:
                answer = bracket_chunk_ids(answer)
            lifecycle_status = "COMPLETED"
            event(
                "run_finished",
                status=status,
                lifecycle_status=lifecycle_status,
            )
            if product_mode:
                # đo đạc tài nguyên (nvidia-smi, tiến trình) và ghi lượt chạy vào CSDL là việc đồng bộ: chạy ở luồng phụ để sự kiện
                # run_finished tới trình duyệt ngay (đo 23/11: muộn 0,6–3,6 s và câu trả lời cuối tới chậm theo)
                return await asyncio.to_thread(finalize, status, answer, tasks, task_results)
            return finalize(status, answer, tasks, task_results)
        except RunCancelledError:
            cancel_token.confirm()
            kept_results = list(task_results)
            kept_tasks = list(tasks)
            lifecycle_status = "CANCELLED"
            event(
                "run_cancelled",
                lifecycle_status=lifecycle_status,
                cancel_confirmed=True,
                preserved_tasks=len(kept_results),
            )
            completed_parts = [
                str(r.answer).strip()
                for r in kept_results
                if str(r.answer or "").strip() and r.status != "FAILED"
            ]
            if completed_parts:
                cancel_answer = (
                    "\n\n".join(completed_parts)
                    + "\n\n> **Đã hủy lượt chạy theo yêu cầu:** Các phần đã hoàn tất ở trên được giữ nguyên; các bước còn lại đã dừng."
                )
                return finalize("PARTIAL", cancel_answer, kept_tasks, kept_results)
            return finalize("CANCELLED", "Lượt xử lý đã được hủy theo yêu cầu của bạn.", kept_tasks, kept_results)
        except Exception as exc:
            kept_results = list(task_results)
            kept_tasks = list(tasks)
            is_budget = isinstance(exc, LLMBudgetExceededError)
            is_timeout = isinstance(exc, (TimeoutError, asyncio.TimeoutError))
            provenance["error_type"] = type(exc).__name__
            lifecycle_status = "COMPLETED" if kept_results else "FAILED"
            event(
                "run_failed",
                lifecycle_status=lifecycle_status,
                error_type=type(exc).__name__,
                preserved_tasks=len(kept_results),
            )
            safe_answer = _partial_failure_answer(
                kept_results,
                timed_out=is_timeout,
                budget_exceeded=is_budget,
                model_offline=isinstance(exc, (httpx.ConnectError, ConnectionError)) or isinstance(exc.__cause__, (httpx.ConnectError, ConnectionError)),
            )
            final_status = "PARTIAL" if kept_results else "FAILED"
            return finalize(final_status, safe_answer, kept_tasks, kept_results)
        finally:
            unregister_run(run_id)

    @staticmethod
    def _flags(condition: str) -> dict[str, bool]:
        if condition in {"A", "B"}:
            return {"P": False, "N": False, "O": False}
        if condition == "C":
            return {"P": True, "N": True, "O": True}
        return {"P": condition != "C-P", "N": condition != "C-N", "O": condition != "C-O"}


# tài liệu được nêu tên trong câu hỏi của người dùng (một lượt chạy): việc con không nhắc lại tên vẫn ưu tiên tài liệu đó
_DOC_HINT: ContextVar[list[str] | None] = ContextVar("doc_hint", default=None)


# tác tử chung, không phải chuyên gia ngành: Tổng hợp, Số liệu (bộ office), Số liệu (bộ work)
_NOT_FIELD_EXPERTS = frozenset({"general", "analyst", "figures"})


def simple_answerer(selection: dict | None) -> str:
    """Người trả lời câu đơn giản: đúng một chuyên gia ngành được chọn (không mơ hồ) thì là người đó, còn lại là general."""
    if not selection or selection.get("ambiguous"):
        return "general"
    experts = [a for a in selection.get("agents") or [] if a not in _NOT_FIELD_EXPERTS]
    return experts[0] if len(experts) == 1 else "general"


def task_parallel_limit() -> int:
    """Số việc con chạy cùng lúc ở ô chat sản phẩm (PRODUCT_TASK_PARALLEL, mặc định 1 = lần lượt như cũ, tối đa 4)."""
    try:
        return max(1, min(4, int(os.getenv("PRODUCT_TASK_PARALLEL", "1"))))
    except ValueError:
        return 1


def dependency_waves(tasks: list) -> list[list]:
    """Chia việc đã sắp theo thứ tự phụ thuộc thành từng đợt: mỗi việc chỉ chờ các việc nó phụ thuộc ở đợt trước."""
    ids = {t.task_id for t in tasks}
    done: set[str] = set()
    remaining = list(tasks)
    waves: list[list] = []
    while remaining:
        wave = [t for t in remaining if all(d in done or d not in ids for d in t.depends_on)] or [remaining[0]]
        waves.append(wave)
        done.update(t.task_id for t in wave)
        remaining = [t for t in remaining if t not in wave]
    return waves


def _task_subqueries(task, query: str, n_tasks: int = 0) -> list[str]:
    """Tạo danh sách sub-query độc lập cho task có nhiều evidence_needs/locator, tránh nối phẳng gây pha loãng vector."""
    primary = _task_query(task, query)
    needs = [str(n).strip() for n in (getattr(task, "evidence_needs", None) or []) if str(n).strip()]
    from app.retrieval.hybrid import extract_query_locators

    task_locs = extract_query_locators(f"{task.goal} {' '.join(needs)}")
    out: list[str] = [primary]
    # Planner 4B hay viết nhiệm vụ bằng tiếng Anh (evidence_needs chỉ giữ tên văn bản tiếng Việt) nên BM25 khớp "Bộ luật …
    # 2019" ở đoạn hiệu lực thay vì điều luật được hỏi: thêm vế câu hỏi gốc tiếng Việt tương ứng làm một khía cạnh.
    goal_plain = re.sub(r"\b(?:Nghĩa vụ|Mối quan ngại|Yêu cầu)\s*:.*", " ", str(task.goal or ""), flags=re.S)
    # 09/12 (X07): tên văn bản tiếng Việt trong nhiệm vụ tiếng Anh ("... under Thông tư 08/2021/TT-BGDĐT ...") không làm nó thành tiếng Việt
    goal_plain = re.sub(r"(?:Bộ luật|Luật|Nghị định|Thông tư|Quyết định|Nghị quyết)(?:\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ]*)*|\S*\d+/\d{4}\S*", " ", goal_plain)
    _words = re.findall(r"[^\W\d_]+", goal_plain)
    # đếm từ có dấu thay vì reply_language_of: "Determine if Theo … requires …" bị nhận là tiếng Việt chỉ vì chữ "Theo"
    goal_is_en = len(_words) >= 4 and sum(bool(re.search(r"[À-ỹĐđ]", w)) for w in _words) < 0.15 * len(_words)
    if reply_language_of(query) == "vi" and goal_is_en:
        parts = [p.strip(" .;,-") for p in re.split(r"\(\d{1,2}\)", query)[1:] if len(p.strip()) >= 12]
        m = re.fullmatch(r"T(\d+)", str(getattr(task, "task_id", "") or ""))
        # shortcut: ghép nhiệm vụ Ti với vế (i) theo thứ tự, chỉ khi số vế đánh số bằng số nhiệm vụ; ngược lại dùng cả câu hỏi
        matched = bool(m and parts and len(parts) == n_tasks and int(m.group(1)) <= len(parts))
        vi_q = parts[int(m.group(1)) - 1] if matched else query
        # 09/12 (X07): khi chỉ 1 nhiệm vụ hoặc ghép đúng vế, câu tiếng Việt đứng trước để BM25/xen kẽ ưu tiên điều khoản đúng
        # (nhiệm vụ tiếng Anh kéo 3 trang bìa "Thông tư 08/2021" chiếm hết ngân sách 1.210 token, mất Điều 11 ngưỡng 1,4)
        out.insert(0, vi_q) if matched or n_tasks <= 1 else out.append(vi_q)
    goal_head = " ".join(str(task.goal or "").split()[:14])
    for need in needs[:4]:
        if need.casefold() in str(task.goal or "").casefold() and len(needs) == 1:
            continue
        sq = f"{need} ({goal_head})" if len(need.split()) < 4 and goal_head else need
        if sq not in out:
            out.append(sq)
    if len(task_locs) >= 2:
        for kind, val in task_locs[:4]:
            unit = "Slide" if kind == "page" else kind.capitalize()
            loc_q = f"{unit} {val} {goal_head}".strip()
            if loc_q not in out:
                out.append(loc_q)
    return out[:5]


def _extract_quick_aspects(query: str) -> list[str]:
    """Tách nhanh câu hỏi có nhiều ý/nhiều locator ở quick mode (0 LLM call)."""
    from app.retrieval.hybrid import extract_query_locators

    q = " ".join((query or "").split())
    if not q:
        return []
    locs = extract_query_locators(q)
    parts = [p.strip(" .;,-") for p in re.split(r"(?:\(\d{1,2}\)|;\s+|\?\s+(?=\S)|\s+và\s+(?=nêu|so sánh|liệt kê|phân biệt|tính|cho biết))", q, flags=re.I) if len(p.strip()) >= 12]
    aspects: list[str] = [q]
    if len(parts) >= 2:
        for p in parts[:3]:
            if p not in aspects:
                aspects.append(p)
    if len(locs) >= 2:
        for kind, val in locs[:3]:
            unit = "Slide" if kind == "page" else kind.capitalize()
            aspects.append(f"{unit} {val} {q[:120]}")
    # Câu nêu ≥2 số hiệu văn bản: số hiệu khớp mạnh đoạn "thay thế Nghị định 74/2024…" nên bảng nội dung bị đẩy xuống;
    # thêm khía cạnh bỏ số hiệu để tìm theo nội dung được hỏi.
    if len(set(_DOC_NUMBER_IN_QUERY.findall(q))) >= 2:
        content = " ".join(_DOC_NUMBER_IN_QUERY.sub(" ", q).split())
        if len(content) >= 12:
            aspects.insert(1, content)
    return aspects[:4]


_DOC_NUMBER_IN_QUERY = re.compile(
    r"(?i)(?:\b(?:Nghị định|Luật|Thông tư|Quyết định|Nghị quyết)\s+(?:số\s+)?)?\b\d{1,4}/(?:19|20)\d{2}/[\wĐđ-]+")


def _task_query(task, query: str) -> str:
    """Truy vấn tìm bằng chứng của một nhiệm vụ.

    V9: nếu mô hình nhỏ viết nhiệm vụ chủ yếu bằng tiếng Anh (kể cả khi plan_anchoring gắn tiền tố 'Nghĩa vụ:')
    trong khi câu hỏi gốc là tiếng Việt, ghép câu hỏi gốc tiếng Việt để BM25 vẫn khớp bảng/mục tiếng Việt trong Excel/Word.
    """
    text = f"{task.goal} {' '.join(task.evidence_needs)}".strip()
    stripped_anchor = re.sub(r"\b(?:Nghĩa vụ|Mối quan ngại|Yêu cầu)\s*:", " ", text, flags=re.IGNORECASE)
    if reply_language_of(query) == "vi" and reply_language_of(stripped_anchor) != "vi":
        return f"{text} {query}"
    # 09/12: nhiệm vụ tiếng Anh chen tên văn bản tiếng Việt ("Determine if Theo Thông tư 08/2021 ... academic warning") vẫn bị
    # nhận là tiếng Việt nên không ghép câu hỏi gốc → chỉ truy xuất được phần đầu thông tư, Điều phối báo không có bằng chứng
    # trong khi Hỏi nhanh trả đúng. Đo tỉ lệ chữ có dấu thay vì nhãn ngôn ngữ.
    letters = re.findall(r"[^\W\d_]", stripped_anchor)
    marked = re.findall(r"[À-ỹĐđ]", stripped_anchor)
    if reply_language_of(query) == "vi" and letters and len(marked) / len(letters) < 0.08:
        return f"{text} {query}"
    if active_pack()["plan_rules"] and reply_language_of(text) != reply_language_of(query):
        return f"{text} {query}"
    return text


def _retrieval_query_with_conversation_context(
    query: str, conversation_context: ConversationContext
) -> str:
    """Keep a new question primary; resolve references from the last user turn."""

    if not conversation_context.last_user_request or not re.search(
        r"\b(it|its|they|their|them|follow-up)\b|"
        r"\b(this|that|those|same|previous|earlier)\s+(one|approach|design|system|topic|question|request)\b|"
        r"\b(nó|đó|trước)\b",
        query, re.IGNORECASE,
    ):
        return query
    return f"{query}\n{conversation_context.last_user_request}"


def _planning_request_with_conversation_context(
    query: str, conversation_context: ConversationContext
) -> str:
    """Use bounded history only for query disambiguation, never as evidence."""

    # "Identify requirements and determine their domains" resolves within the
    # current request. It is not a reference to an earlier chat question.
    reference_probe = re.sub(
        r"\b(?:obligations?|concerns?|requirements?|tasks?)\b[^.!?\n]{0,160}\btheir\b",
        lambda match: re.sub(r"\btheir\b", "these", match.group(0), flags=re.IGNORECASE),
        query, flags=re.IGNORECASE,
    )
    if re.search(r"\b(?:previous|earlier|prior|above|last|those|these|same)\b", query, re.IGNORECASE):
        reference_probe = query
    if (
        not conversation_context.text
        or _retrieval_query_with_conversation_context(reference_probe, conversation_context) == reference_probe
    ):
        return query
    return (
        "CURRENT USER REQUEST:\n"
        f"{query}\n\n"
        "RECENT CONVERSATION CONTEXT (reference only; not source evidence):\n"
        f"{conversation_context.text}"
    )
