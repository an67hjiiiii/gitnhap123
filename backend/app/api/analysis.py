"""API cho chức năng phân tích của Studio: truy vết yêu cầu, gói thiết kế kỹ thuật và báo cáo đã lưu.

Tách khỏi /api/chat và các điều kiện nghiên cứu A/B/C; chỉ dùng lại truy xuất và mô hình cục bộ.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import re

import json
from collections import Counter
import secrets
from typing import Annotated, Any, Callable, Literal

import httpx
from fastapi import APIRouter, File, HTTPException, Query, Request, Response, UploadFile
from app.core.rate_limit import SlidingLimiter
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import text

from app.analysis.skill_suggest import suggest_skill
from app.analysis.work_items import split_handled, work_items
from app.analysis.skill_router import SKILLS, route_skill
from app.research.registry import product_agent_pack
from app.retrieval.text import document_text
from app.research.product_intents import is_library_question, is_source_question, product_help_response
from app.research.knowledge_source import doc_bound
from app.analysis.watch import replacement_pairs
from app.core import access
from app.core.secret_audit import log_secret_access
from app.research.agent_selection import PACK_CLARIFY, PACK_DESCRIPTIONS, clarify_options, select_agents
from app.analysis import versions
from app.research.learning import load_examples, record_example
from app.retrieval.hybrid import bm25_scores, fold
from app.research import attribution
from app.analysis import blind_rating, casework, consistency, domain_tools, design, evaluation, grounding, insights, reading, req_quality, security_review
from app.analysis.traceability import (Requirement, assign_agent, check_requirement, extract_checklist, extract_requirements, missing_term_groups,
                                       evidence_for, requirement_query)
from app.ingestion import office_pdf
from app.ingestion.documents import DocumentTypeError
from app.research.registry import PACKS, use_pack
from app.core.config import RuntimeConfig
from app.core.types import SourceChunk
from app.providers.factory import get_provider

ReportKind = Literal["traceability", "design", "security_review", "evaluation", "eval_set", "consistency", "doc_profile", "doc_compare", "mindmap", "req_quality",
                     "criteria", "condition_check", "procedure", "composer", "answer", "compare", "skill"]
Domain = Literal["database", "api_architecture", "security"]
PackName = Literal[tuple(PACKS)]  # type: ignore[valid-type]  # lĩnh vực của không gian; bỏ trống = Phần mềm
MAX_PAYLOAD_BYTES = 2_000_000
OVERVIEW_CITE_WINDOW = 120
# Kiểm chứng là thao tác tương tác; không giữ HTTP chờ nhiều lượt suy luận nối tiếp.
GROUNDING_MODEL_TIMEOUT_SECONDS = 25.0


class ExtractBody(BaseModel):
    source_id: str = Field(min_length=1, max_length=160)
    mode: Literal["coded", "list"] = "coded"  # coded: yêu cầu có mã FR-/NFR-...; list: dòng gạch đầu dòng/đánh số
    domain_pack: PackName | None = None


class RewriteBody(BaseModel):
    req_id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=4000)
    issues: list[str] = Field(default_factory=list, max_length=20)


class RequirementIn(BaseModel):
    req_id: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=600)
    body: str = Field(default="", max_length=2000)


class CheckBody(BaseModel):
    requirement: RequirementIn
    source_ids: list[str] = Field(min_length=1, max_length=50)
    top_k: int = Field(default=4, ge=1, le=8)
    agent: Domain | None = None  # bỏ trống: tự chọn theo chuyên môn của yêu cầu
    domain_pack: PackName | None = None


class ConditionBody(BaseModel):
    question: str = Field(min_length=5, max_length=1000)
    case: str = Field(min_length=3, max_length=3000)
    subject: str = Field("", max_length=60)  # loại đơn: "nghỉ phép", "tạm ứng"…
    source_ids: list[str] = Field(min_length=1, max_length=50)
    domain_pack: PackName | None = None


Op = Literal[">=", ">", "<=", "<", "="]


class ThresholdBody(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    source_ids: list[str] = Field(min_length=1, max_length=50)
    domain_pack: PackName | None = None


class RosterRule(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    op: Op
    value: float = Field(allow_inf_nan=False)
    column: int = Field(ge=0, lt=domain_tools.MAX_TABLE_COLS)
    year_min: int | None = Field(default=None, ge=1, le=10)  # ngưỡng chỉ áp cho năm học trong khoảng này
    year_max: int | None = Field(default=None, ge=1, le=10)


class RosterBody(BaseModel):
    rules: list[RosterRule] = Field(min_length=1, max_length=20)
    columns: list[str] = Field(min_length=1, max_length=domain_tools.MAX_TABLE_COLS)
    rows: list[list[str]] = Field(min_length=1, max_length=domain_tools.MAX_TABLE_ROWS)
    id_column: int | None = Field(default=None, ge=0, lt=domain_tools.MAX_TABLE_COLS)
    mode: Literal["all", "any"] = "all"  # any: cảnh báo / buộc thôi học (thỏa một ngưỡng là bị)
    year_column: int | None = Field(default=None, ge=0, lt=domain_tools.MAX_TABLE_COLS)


_QUIZ_ASK = re.compile(r"^\W*(hay\s+|giup\s+(toi|minh)\s+)?(tao|soan|lap|viet|ra)\s+(\d+\s+)?(cau hoi|bo cau hoi|de|cau)?\s*(trac nghiem)?\s*(on tap|kiem tra)?\s*(ve|cho|theo|tu)?\s*")


def quiz_topic(message: str) -> str:
    """Bỏ phần lệnh ("Tạo 5 câu hỏi trắc nghiệm ôn tập về") để chỉ còn chủ đề khi chọn đoạn tài liệu."""
    folded = fold(message)
    rest = _QUIZ_ASK.sub("", folded).strip()
    return rest or folded


class GenerateBody(BaseModel):
    kind: Literal["quiz", "faq"]
    source_ids: list[str] = Field(min_length=1, max_length=20)
    count: int = Field(default=8, ge=1, le=15)
    domain_pack: PackName | None = None
    topic: str | None = Field(default=None, max_length=500)  # ô chat: chỉ dùng các đoạn nói về chủ đề này


_FEEDBACK_AGENTS = tuple(sorted({a for desc in PACK_DESCRIPTIONS.values() for a in desc}))
FeedbackAgent = Literal[_FEEDBACK_AGENTS]  # type: ignore[valid-type]


class RoutingFeedbackBody(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    agent: FeedbackAgent


class CompareBody(BaseModel):
    old_source_id: str = Field(min_length=1, max_length=128)
    new_source_id: str = Field(min_length=1, max_length=128)


class SourcesBody(BaseModel):
    source_ids: list[str] = Field(min_length=1, max_length=100)
    domain_pack: PackName | None = None


class LookupBody(SourcesBody):
    question: str = Field(min_length=3, max_length=1000)


class ApproverBody(SourcesBody):
    request: str = Field(min_length=3, max_length=1000)


class EmployeeIn(BaseModel):
    name: str = Field(default="", max_length=120)
    months: float | None = Field(default=None, ge=0, le=720, allow_inf_nan=False)
    hourly: float | None = Field(default=None, ge=0, le=100_000_000, allow_inf_nan=False)
    weekday_hours: float = Field(default=0, ge=0, le=744, allow_inf_nan=False)
    rest_hours: float = Field(default=0, ge=0, le=744, allow_inf_nan=False)
    holiday_hours: float = Field(default=0, ge=0, le=744, allow_inf_nan=False)
    used_days: float = Field(default=0, ge=0, le=366, allow_inf_nan=False)


class PayComputeBody(BaseModel):
    rates: dict[str, float | None] = Field(default_factory=dict)
    employees: list[EmployeeIn] = Field(min_length=1, max_length=500)


class RouteBody(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    source_ids: list[str] | None = Field(default=None, max_length=200)
    skill: str | None = Field(default=None, max_length=32)  # người dùng gọi bằng "/": bỏ qua luật nhận ý định


class WorkStateBody(BaseModel):
    key: str = Field(pattern=r"^(replace|conflict|duplicate|quality):[\w:.-]{1,190}$", max_length=200)
    state: Literal["done", "ignored", "open"]


class ReportMeta(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    pinned: bool | None = None

    @field_validator("title")
    @classmethod
    def _not_blank(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Tiêu đề không được để trống.")
        return v


class SuggestBody(BaseModel):
    message: str = Field(min_length=3, max_length=400)


class ProcedureBody(BaseModel):
    topic: str = Field(min_length=3, max_length=400)
    source_ids: list[str] = Field(min_length=1, max_length=50)
    domain_pack: PackName | None = None


class DesignPoint(BaseModel):
    id: str = Field(min_length=1, max_length=8)
    text: str = Field(min_length=1, max_length=400)
    domain: Domain


class DesignRequest(BaseModel):
    request: str = Field(min_length=10, max_length=4000)


class SectionBody(DesignRequest):
    domain: Domain
    points: list[DesignPoint] = Field(min_length=1, max_length=design.MAX_POINTS)
    source_ids: list[str] = Field(default_factory=list, max_length=50)
    avoid_chunk_ids: list[str] = Field(default_factory=list, max_length=60)
    top_k: int = Field(default=4, ge=1, le=6)


class CoverageBody(DesignRequest):
    points: list[DesignPoint] = Field(min_length=1, max_length=design.MAX_POINTS)
    sections: dict[Domain, dict[str, Any]]


class EvalRunBody(BaseModel):
    question: str = Field(min_length=5, max_length=2000)
    # AUTO (đợt 7): "tự quyết" như ô chat sản phẩm — câu đơn giản trả lời thẳng, yêu cầu lớn chia nhiều tác tử theo loại việc
    condition: Literal["A", "B", "C", "C-P", "C-N", "C-O", "AUTO"]
    source_ids: list[str] | None = Field(default=None, max_length=50)
    key_points: list[str] = Field(default_factory=list, max_length=12)
    # Đợt 8 Văn phòng 3D: so bộ tác tử "work" và "office" trên cùng máy chủ; None = theo PRODUCT_AGENT_PACK
    agent_pack: Literal["work", "office"] | None = None


class EvalStatsBody(BaseModel):
    # điểm theo điều kiện, cùng thứ tự câu hỏi; None = chưa có điểm cho câu đó
    scores: dict[str, list[float | None]] = Field(min_length=1, max_length=6)
    pairs: list[tuple[str, str]] = Field(default_factory=list, max_length=15)


class CandidatesBody(BaseModel):
    source_ids: list[str] = Field(min_length=1, max_length=50)
    max_pairs: int = Field(default=15, ge=1, le=40)


class StatementIn(BaseModel):
    source_name: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=400)
    source_id: str | None = Field(default=None, max_length=160)  # để nhận ra hai văn bản có quan hệ thay thế


class JudgeBody(BaseModel):
    a: StatementIn
    b: StatementIn


class RunRef(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)


class SourceRef(BaseModel):
    source_id: str = Field(min_length=1, max_length=160)


class CompareDocsBody(BaseModel):
    old_source_id: str = Field(min_length=1, max_length=160)
    new_source_id: str = Field(min_length=1, max_length=160)
    summarize: bool = True


class FeedbackBody(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    rating: Literal[-1, 0, 1]  # 0 = bỏ đánh giá
    note: str = Field(default="", max_length=500)


class MindmapBody(BaseModel):
    source_id: str = Field(min_length=1, max_length=160)
    mode: Literal["outline", "ai"] = "outline"


class ExplainBody(BaseModel):
    source_name: str = Field(default="", max_length=200)
    selection: str = Field(min_length=2, max_length=1500)
    context: str = Field(default="", max_length=4000)


class DocxTemplate(BaseModel):
    """Thể thức xuất Word: hành chính (Nghị định 30/2020) hoặc tiểu luận / báo cáo học thuật + biểu đồ OOXML."""
    mode: Literal["admin", "academic", "letter", "petition"] = "admin"
    org: str = Field(default="", max_length=160)
    unit: str = Field(default="", max_length=160)
    place: str = Field(default="", max_length=80)
    kind: Literal["to_trinh", "bien_ban", "thong_bao", "bao_cao", "quyet_dinh", "cong_van", "tieu_luan", "de_cuong"] = "bao_cao"
    title: str = Field(default="", max_length=240)
    signer: str = Field(default="", max_length=120)
    advisor: str = Field(default="", max_length=120)
    include_charts: bool = True
    # thư, đơn: người nhận, người ký, điện thoại, email, ngày sinh, địa danh, ngày…
    details: dict[Annotated[str, StringConstraints(max_length=32)], Annotated[str, StringConstraints(max_length=300)]] = Field(default_factory=dict, max_length=16)
    lang: Literal["vi", "en"] = "vi"


class DocxBody(BaseModel):
    markdown: str = Field(min_length=1, max_length=400_000)
    template: DocxTemplate | None = None
    include_charts: bool = True


class RatingItemRef(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    key_points: list[str] = Field(default_factory=list, max_length=12)


class StudyBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    items: list[RatingItemRef] = Field(min_length=1, max_length=600)


class ScoreBody(BaseModel):
    key_points: list[bool] = Field(default_factory=list, max_length=12)
    correct: int
    complete: int
    grounded: int
    useful: int
    fabricated: bool = False
    note: str = Field(default="", max_length=1000)


class ReportUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    payload: dict[str, Any]

    @field_validator("title")
    @classmethod
    def _non_blank_title_opt(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Tiêu đề không được để trống.")
        return v


class ReportBody(BaseModel):
    kind: ReportKind
    title: str = Field(min_length=1, max_length=200)
    workspace_id: str | None = Field(default=None, max_length=64)
    payload: dict[str, Any]

    @field_validator("title")
    @classmethod
    def _non_blank_title(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Tiêu đề không được để trống.")
        return v


_REQUEST: contextvars.ContextVar[Request | None] = contextvars.ContextVar("analysis_request", default=None)


async def _until_disconnect(call, request: Request | None):
    """Chờ mô hình; người dùng bấm dừng/đóng trang thì hủy để không chiếm hàng đợi."""
    task = asyncio.ensure_future(call)
    while not (await asyncio.wait({task}, timeout=0.5))[0]:
        gone = request.scope.get("client_gone") if request is not None else None
        if gone is not None and gone.is_set():
            task.cancel()
            logging.getLogger(__name__).warning("Người dùng ngắt kết nối: hủy lời gọi mô hình của kỹ năng")
            raise HTTPException(499, "Người dùng đã dừng.")
    return task.result()


def build_router(
    *,
    current_user: Callable[[Request], dict],
    owner_pipeline: Callable[..., Any],
    session_factory: Callable[[], Any],
    provider_factory: Callable[[], Any] = get_provider,
) -> APIRouter:
    router = APIRouter(prefix="/api/studio", tags=["studio-analysis"])
    find_user = current_user

    def current_user(request: Request) -> dict:
        _REQUEST.set(request)  # để _llm biết người dùng đã ngắt kết nối
        return find_user(request)

    def _db():
        factory = session_factory()
        if factory is None:
            raise HTTPException(503, "Chức năng này cần APP_STORAGE_BACKEND=postgres.")
        return factory()

    def _personal_only(user: dict) -> None:
        if user.get("space_id"):
            raise HTTPException(400, "Chức năng này chỉ dùng trong không gian cá nhân.")

    @router.post("/traceability/extract")
    def extract(body: ExtractBody, request: Request) -> dict:
        user = current_user(request)
        chunks = sorted(owner_pipeline(user).source_store.chunks([body.source_id]), key=lambda c: c.index)
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu.")
        _audit(user, chunks)
        text = document_text(chunks)
        with use_pack(body.domain_pack):
            requirements = extract_checklist(text) if body.mode == "list" else extract_requirements(text)
            items = [r.to_dict() for r in requirements]
        return {"source_id": body.source_id, "source_name": chunks[0].source_name, "requirements": items}

    # ---------------- Soát chất lượng yêu cầu (ISO/IEC/IEEE 29148): luật xác định, không gọi mô hình
    @router.post("/req-quality")
    def requirement_quality(body: ExtractBody, request: Request) -> dict:
        user = current_user(request)
        chunks = sorted(owner_pipeline(user).source_store.chunks([body.source_id]), key=lambda c: c.index)
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu.")
        _audit(user, chunks)
        request.state.audit_target = chunks[0].source_name
        return {"source_id": body.source_id, "source_name": chunks[0].source_name,
                **req_quality.review_text(document_text(chunks))}

    @router.post("/req-quality/rewrite")
    async def requirement_rewrite(body: RewriteBody, request: Request) -> dict:
        current_user(request)
        try:
            return await _llm(req_quality.suggest_rewrite(provider_factory(), body.req_id, body.text, body.issues))
        except ValueError as exc:
            raise HTTPException(502, str(exc)) from exc

    @router.post("/traceability/check")
    async def check(body: CheckBody, request: Request) -> dict:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        chunks = pipeline.source_store.chunks(body.source_ids)
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu thiết kế đã chọn.")
        _audit(user, chunks)
        item = body.requirement
        # tác tử bảo mật chỉ có ở bộ Phần mềm: chỉ định agent thì chạy bộ Phần mềm
        with use_pack(None if body.agent else body.domain_pack):
            domains, agent = assign_agent(f"{item.title}\n{item.body}")
            requirement = Requirement(item.req_id.strip(), item.title.strip(), item.body.strip(), domains, body.agent or agent)
            evidence = evidence_for(pipeline, requirement_query(requirement), chunks, top_k=body.top_k,
                                    min_score=RuntimeConfig.from_env().retrieval_min_score, source_ids=body.source_ids)
            terms = security_review.EVIDENCE_TERMS.get(requirement.req_id) if requirement.agent == "security" and body.agent else None
            result = await _llm(check_requirement(provider_factory(), requirement, evidence, required_terms=terms))
        contract_terms = domain_tools.CONTRACT_TERMS.get(requirement.req_id)
        if contract_terms:
            full = " ".join(c.text for c in chunks)
            if missing_term_groups(full, [contract_terms]):
                # hợp đồng không có chữ nào của nội dung này: "chưa thấy", bất kể mô hình tự đánh giá thế nào;
                # lời giải thích cũng do mã viết để không trái với nhãn (28/11: nhãn "Chưa thấy" mà chữ ghi "đã quy định rõ")
                result = {**result, "status": "MISSING", "citations": [], "flags": [*result["flags"], "terms_absent"],
                          "note": f"Hợp đồng không có từ nào về nội dung này (ví dụ: {', '.join(contract_terms[:4])})."}
            elif result.get("status") == "COVERED" and (gap := domain_tools.contract_detail_gap(requirement.req_id, full)):
                result = {**result, "status": "PARTIAL", "note": gap, "flags": [*result["flags"], "detail_absent"]}
            result = {**result, "note": domain_tools.clean_note(result.get("note"))}
        return result

    # ---------------- Công cụ nghiệp vụ theo ngành: kiểm tra điều kiện, quy trình từng bước (analysis/casework.py)
    def _audit(user: dict, chunks: list[SourceChunk]) -> None:
        """Nhật ký Mật (đợt 9): kỹ năng đưa đoạn của tài liệu Mật cho AI đọc cũng được ghi như một lượt hỏi."""
        log_secret_access(session_factory(), str(user["user_id"]), {c.source_id for c in chunks}, "ASK")

    def _case_evidence(user: dict, query: str, source_ids: list[str]) -> list[SourceChunk]:
        pipeline = owner_pipeline(user)
        chunks = pipeline.source_store.chunks(source_ids)
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu đã chọn.")
        evidence = evidence_for(pipeline, query, chunks, top_k=6, min_score=RuntimeConfig.from_env().retrieval_min_score,
                                source_ids=source_ids)
        _audit(user, evidence)
        return evidence

    def _clarify_or_pipeline(user: dict, message: str) -> dict:
        """Không khớp kỹ năng: hai cách hiểu sát nhau thì hỏi lại bằng 2 nút (mục 3.4), không thì để pipeline."""
        embedder = getattr(getattr(owner_pipeline(user), "candidate_index", None), "embedder", None)
        if embedder is None:
            return {"route": "pipeline"}
        try:
            # Đợt 8: câu giống câu người dùng đã chọn cách hiểu thì không hỏi lại nữa
            examples = load_examples(session_factory(), str(user["user_id"]), user.get("space_id"))
            pack = product_agent_pack()
            options = clarify_options(message, select_agents(message, embedder.embed, examples, pack))
        except Exception:  # mô hình nhúng lỗi: không hỏi lại, pipeline tự chọn như cũ
            return {"route": "pipeline"}
        if not options:
            return {"route": "pipeline"}
        labels = PACK_CLARIFY[pack]
        a, b = (labels[o] for o in options)
        return {"route": "clarify", "question": f"Bạn muốn hỏi về {a} hay {b}?",
                "options": [{"agent": o, "label": labels[o]} for o in options]}

    @router.post("/skills/suggest")
    async def skills_suggest(body: SuggestBody, request: Request) -> dict:
        """Trang Kỹ năng: mô hình cục bộ chọn kỹ năng hợp với câu nói thường; chỉ gợi ý, không đọc tài liệu."""
        current_user(request)
        return {"key": await _llm(suggest_skill(provider_factory(), body.message.strip()))}

    @router.post("/route")
    def route(body: RouteBody, request: Request) -> dict:
        """Ô chat Tự động: chọn một kỹ năng nếu câu hỏi khớp rõ; không thì để pipeline (trả lời thẳng/nhiều tác tử)."""
        user = current_user(request)
        listed = owner_pipeline(user).source_store.list_sources()
        wanted = set(body.source_ids) if body.source_ids is not None else None
        rows = [s for s in listed if wanted is None or s["source_id"] in wanted]
        if body.skill is not None:
            if body.skill not in SKILLS:
                raise HTTPException(400, "Kỹ năng không có.")
            label, _, needs = SKILLS[body.skill]
            hit = {"skill": body.skill, "label": label, "reason": 'Bạn chọn bằng lệnh "/"', "doc_types": sorted(needs) if needs else None}
        else:
            hit = route_skill(body.message, [s.get("doc_type") for s in rows])
        if hit is None:
            if is_library_question(body.message):  # hỏi về chính kho: không hỏi lại lĩnh vực, pipeline trả danh sách tài liệu
                return {"route": "pipeline"}
            # 10/12: câu chào/giới thiệu/khả năng, câu hỏi nguồn của câu trả lời trước, câu gọi đúng tên đơn vị/tài liệu trong kho
            # đã rõ ý: hỏi lại "phần mềm hay kinh doanh" ở đây là thừa (Q003, Q008, Q009 Điều phối)
            if (product_help_response(body.message) or is_source_question(body.message)
                    or doc_bound(body.message, corpus_names=[str(s.get("source_name") or "") for s in rows])):
                return {"route": "pipeline"}
            return _clarify_or_pipeline(user, body.message)
        need = set(hit.pop("doc_types") or [])
        # kỹ năng cần loại tài liệu: chỉ đưa tài liệu đúng loại (hợp đồng, văn bản pháp quy) vào kỹ năng
        ids = [s["source_id"] for s in rows if not need or s.get("doc_type") in need]
        if body.skill is None:
            # Tự động định tuyến (user không gõ "/"): nếu thiếu điều kiện phạm vi tài liệu thì trả về pipeline tự nhiên
            # thay vì ép vào skill rồi báo lỗi đỏ chặn lượt hỏi.
            if not ids:
                return _clarify_or_pipeline(user, body.message)
            if hit["skill"] == "compare" and len(ids) != 2:
                return {"route": "pipeline"}
        return {"route": "skill", **hit, "source_ids": ids}

    @router.post("/casework/conditions")
    async def conditions(body: ConditionBody, request: Request) -> dict:
        user = current_user(request)
        evidence = _case_evidence(user, f"{body.question}\n{body.case}"[:900], body.source_ids)
        with use_pack(body.domain_pack or "general"):
            return await _llm(casework.check_conditions(provider_factory(), body.question.strip(), body.case.strip(), evidence, body.subject.strip()))

    @router.post("/casework/procedure")
    async def procedure(body: ProcedureBody, request: Request) -> dict:
        user = current_user(request)
        evidence = _case_evidence(user, body.topic, body.source_ids)
        with use_pack(body.domain_pack or "general"):
            return await _llm(casework.extract_procedure(provider_factory(), body.topic.strip(), evidence))

    # ---------------- Công cụ riêng theo ngành (analysis/domain_tools.py)
    def _all_chunks(user: dict, source_ids: list[str]) -> list[SourceChunk]:
        chunks = owner_pipeline(user).source_store.chunks(source_ids)
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu đã chọn.")
        _audit(user, chunks)
        return sorted(chunks, key=lambda c: (c.source_id, c.index))

    @router.post("/tools/table")
    async def tool_table(request: Request, file: UploadFile = File(...)) -> dict:
        current_user(request)
        data = await file.read(MAX_PAYLOAD_BYTES + 1)
        if len(data) > MAX_PAYLOAD_BYTES:
            raise HTTPException(413, "Bảng vượt quá 2 MB.")
        try:
            return domain_tools.parse_table(data, file.filename or "")
        except DocumentTypeError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/tools/thresholds")
    async def tool_thresholds(body: ThresholdBody, request: Request) -> dict:
        evidence = _case_evidence(current_user(request), body.topic, body.source_ids)
        with use_pack(body.domain_pack):
            return await _llm(domain_tools.extract_thresholds(provider_factory(), body.topic.strip(), evidence))

    @router.post("/tools/roster/evaluate")
    def tool_roster(body: RosterBody, request: Request) -> dict:
        current_user(request)
        try:
            return domain_tools.evaluate_roster([r.model_dump() for r in body.rules], body.columns, body.rows, body.id_column,
                                                body.mode, body.year_column)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/tools/generate")
    async def tool_generate(body: GenerateBody, request: Request) -> dict:
        chunks = _all_chunks(current_user(request), body.source_ids)
        if body.topic and body.topic.strip():
            # chủ đề từ ô chat ("về quy trình xử lý sự cố"): giữ các đoạn khớp từ khóa nhất, không có đoạn nào khớp thì dùng tất cả
            scores = bm25_scores(quiz_topic(body.topic), chunks)
            top = set(sorted(scores, key=lambda cid: -scores[cid])[:8])
            chunks = [c for c in chunks if c.chunk_id in top] or chunks
        with use_pack(body.domain_pack):
            return await _llm(domain_tools.generate_items(provider_factory(), body.kind, chunks, body.count))

    def _articles(user: dict, source_ids: list[str]) -> list[dict]:
        by_source: dict[str, list[SourceChunk]] = {}
        for c in _all_chunks(user, source_ids):
            by_source.setdefault(c.source_id, []).append(c)
        return [a for chunks in by_source.values() for a in domain_tools.split_articles(chunks[0].source_name, document_text(chunks))]

    @router.post("/tools/articles")
    def tool_articles(body: SourcesBody, request: Request) -> dict:
        return {"articles": _articles(current_user(request), body.source_ids)}

    @router.post("/tools/lookup")
    async def tool_lookup(body: LookupBody, request: Request) -> dict:
        articles = _articles(current_user(request), body.source_ids)
        if not articles:
            raise HTTPException(422, "Tài liệu đã chọn không chia theo Điều (không thấy dòng bắt đầu bằng \"Điều 1\", \"Điều 2\"…).")
        with use_pack(body.domain_pack):
            return await _llm(domain_tools.lookup_articles(provider_factory(), body.question.strip(), articles))

    @router.post("/tools/pay-rates")
    async def tool_pay_rates(body: SourcesBody, request: Request) -> dict:
        evidence = _case_evidence(current_user(request), "nghỉ phép năm số ngày phép thâm niên làm thêm giờ tỷ lệ lương ngày thường ngày nghỉ ngày lễ tối đa giờ mỗi tháng", body.source_ids)
        with use_pack(body.domain_pack):
            return await _llm(domain_tools.extract_pay_rates(provider_factory(), evidence))

    @router.post("/tools/pay-compute")
    def tool_pay_compute(body: PayComputeBody, request: Request) -> dict:
        current_user(request)
        unknown = set(body.rates) - set(domain_tools.PAY_FIELDS)
        if unknown or any(v is not None and (v < 0 or v != v) for v in body.rates.values()):
            raise HTTPException(422, "Hệ số không hợp lệ.")
        return domain_tools.compute_pay(body.rates, [e.model_dump() for e in body.employees])

    @router.post("/tools/approver")
    async def tool_approver(body: ApproverBody, request: Request) -> dict:
        evidence = _case_evidence(current_user(request), body.request, body.source_ids)
        with use_pack(body.domain_pack):
            return await _llm(domain_tools.find_approver(provider_factory(), body.request.strip(), evidence))

    @router.get("/tools/contract-criteria")
    def tool_contract_criteria(request: Request) -> dict:
        current_user(request)
        return {"criteria": [{"req_id": i, "title": t, "body": "", "group": g} for i, t, g in domain_tools.CONTRACT_CRITERIA]}

    @router.post("/tools/contract-risks")
    async def tool_contract_risks(body: SourcesBody, request: Request) -> dict:
        chunks = _all_chunks(current_user(request), body.source_ids)[:12]  # hợp đồng dài: đọc tối đa 12 đoạn, mỗi lượt 4 đoạn
        merged: dict = {}
        with use_pack(body.domain_pack):
            for i in range(0, len(chunks), 4):
                part = await _llm(domain_tools.contract_risks(provider_factory(), chunks[i:i + 4]))
                if not merged:
                    merged = {**part, "evidence": list(part["evidence"]), "risks": list(part["risks"])}
                    continue
                merged["evidence"] += part["evidence"]
                merged["risks"] += part["risks"]
                for k in ("removed", "input_tokens", "output_tokens", "latency_ms"):
                    merged[k] += part[k]
        order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        merged["risks"].sort(key=lambda r: order[r["level"]])
        text = " ".join(c.text for c in chunks).casefold()
        # nhận dạng cố định: không có chữ "hợp đồng" hay cặp "bên a"/"bên b" thì có thể chọn nhầm tài liệu
        merged["looks_like_contract"] = "hợp đồng" in text or ("bên a" in text and "bên b" in text)
        return merged

    @router.post("/routing-feedback")
    def routing_feedback(body: RoutingFeedbackBody, request: Request) -> dict:
        """Người dùng chọn lại tác tử cho một câu hỏi (Đợt 8): lưu làm ví dụ cho bộ chọn của ô chat sản phẩm."""
        user = current_user(request)
        saved = record_example(session_factory(), str(user["user_id"]), user.get("space_id"), body.query, body.agent, "reselect")
        return {"saved": saved}

    @router.post("/tools/compare")
    def tool_compare(body: CompareBody, request: Request) -> dict:
        """So sánh hai phiên bản theo Chương/Điều/Khoản (Đợt 4). Chỉ mã, không gọi mô hình; quyền như mọi công cụ khác."""
        if body.old_source_id == body.new_source_id:
            raise HTTPException(422, "Chọn hai tài liệu khác nhau để so sánh.")
        user = current_user(request)
        texts, names = {}, {}
        for sid in (body.old_source_id, body.new_source_id):
            cs = _all_chunks(user, [sid])
            texts[sid], names[sid] = document_text(cs), cs[0].source_name
        result = versions.compare_versions(texts[body.old_source_id], texts[body.new_source_id])
        if not result["old_units"] or not result["new_units"]:
            raise HTTPException(422, "Không tách được Điều hoặc mục trong một trong hai tài liệu (cần tiêu đề 'Điều N' hoặc tiêu đề mục).")
        return {**result, "old": {"source_id": body.old_source_id, "source_name": names[body.old_source_id]},
                "new": {"source_id": body.new_source_id, "source_name": names[body.new_source_id]}}

    @router.post("/tools/validity")
    def tool_validity(body: SourcesBody, request: Request) -> dict:
        by_source: dict[str, list[SourceChunk]] = {}
        for c in _all_chunks(current_user(request), body.source_ids):
            by_source.setdefault(c.source_id, []).append(c)
        return domain_tools.document_validity([(sid, cs[0].source_name, document_text(cs)) for sid, cs in by_source.items()])

    async def _llm(call):
        try:
            return await _until_disconnect(call, _REQUEST.get())
        except (httpx.HTTPError, OSError, TimeoutError, RuntimeError) as exc:
            raise HTTPException(503, "Không gọi được mô hình ngôn ngữ cục bộ (Ollama).") from exc

    # ---------------- Rà soát bảo mật: danh mục tiêu chí; từng tiêu chí kiểm tra qua /traceability/check với agent=security
    @router.get("/security/controls")
    def security_controls(request: Request) -> dict:
        current_user(request)
        return {"standard": security_review.ASVS_VERSION, "controls": security_review.asvs_controls()}

    # ---------------- Gói thiết kế kỹ thuật
    @router.post("/design/points")
    async def design_points(body: DesignRequest, request: Request) -> dict:
        current_user(request)
        return await _llm(design.key_points(provider_factory(), body.request.strip()))

    @router.post("/design/section")
    async def design_section(body: SectionBody, request: Request) -> dict:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        points = [p.model_dump() for p in body.points]
        evidence, shared = [], 0
        if body.source_ids:
            chunks = pipeline.source_store.chunks(body.source_ids)
            if not chunks:
                raise HTTPException(404, "Không tìm thấy tài liệu tham chiếu đã chọn.")
            ranked = evidence_for(pipeline, design.section_query(body.request, body.domain, points), chunks,
                                  top_k=body.top_k * 3, min_score=RuntimeConfig.from_env().retrieval_min_score, source_ids=body.source_ids)
            evidence, shared = design.allocate_evidence(ranked, body.top_k, set(body.avoid_chunk_ids))
        result = await _llm(design.design_section(provider_factory(), body.request.strip(), body.domain, points, evidence))
        return {**result, "shared_chunks": shared}

    @router.post("/design/coverage")
    async def design_coverage(body: CoverageBody, request: Request) -> dict:
        current_user(request)
        return await _llm(design.coverage(provider_factory(), body.request.strip(), [p.model_dump() for p in body.points], body.sections))

    # ---------------- Kiểm tra mâu thuẫn giữa tài liệu (hoặc nội bộ 1 tài liệu)
    @router.post("/consistency/candidates")
    def consistency_candidates(body: CandidatesBody, request: Request) -> dict:
        user = current_user(request)
        chunks = sorted(owner_pipeline(user).source_store.chunks(body.source_ids), key=lambda c: (c.source_id, c.index))
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu có nội dung để kiểm tra.")
        _audit(user, chunks)
        statements = consistency.extract_statements(chunks)
        return {"statements": len(statements), "pairs": consistency.candidate_pairs(statements, max_pairs=body.max_pairs)}

    @router.post("/consistency/judge")
    async def consistency_judge(body: JudgeBody, request: Request) -> dict:
        user = current_user(request)
        result = await _llm(consistency.judge_pair(provider_factory(), body.a.model_dump(), body.b.model_dump()))
        if result.get("verdict") == "CONTRADICTION" and body.a.source_id and body.b.source_id and body.a.source_id != body.b.source_id:
            # chạy thật 19/11: mô hình coi "QĐ mới thay thế QĐ cũ, ngày hiệu lực khác nhau" là mâu thuẫn mức Cao
            by: dict[str, list[SourceChunk]] = {}
            for c in owner_pipeline(user).source_store.chunks([body.a.source_id, body.b.source_id]):
                by.setdefault(c.source_id, []).append(c)
            docs = [(sid, cs[0].source_name, "\n".join(c.text for c in sorted(cs, key=lambda c: c.index))) for sid, cs in by.items()]
            if frozenset((body.a.source_id, body.b.source_id)) in replacement_pairs(docs):
                result = {**result, "verdict": "UNRELATED", "flags": [*result.get("flags", []), "superseded"]}
        return result

    # ---------------- Phòng đánh giá thực nghiệm
    @router.post("/eval/run")
    async def eval_run(body: EvalRunBody, request: Request) -> dict:
        """Một lượt chạy nghiên cứu (lưu vết như /api/chat nhưng không tạo cuộc trò chuyện).

        Mọi điều kiện cùng bật nhắc trả lời theo ngôn ngữ câu hỏi để so sánh công bằng; thiết lập này nằm trong
        sự kiện run_started (answer_language) của từng lượt.
        """
        user = current_user(request)
        auto = body.condition == "AUTO"
        condition = "C" if auto else body.condition  # AUTO: pipeline sản phẩm tự chọn đường đi trên nền điều kiện C
        try:
            RuntimeConfig.from_env().assert_condition(condition)
        except ValueError as exc:
            raise HTTPException(400, f"Điều kiện {body.condition} chưa bật trong cấu hình hiện tại.") from exc
        try:
            run = await owner_pipeline(user).run(body.question.strip(), condition, source_ids=body.source_ids,
                                                 reply_in_query_language=True,
                                                 **({"product_mode": True, "domain_pack": body.agent_pack or product_agent_pack()} if auto else {}))
        except LookupError as exc:
            raise HTTPException(404, "Không tìm thấy tài liệu đã chọn.") from exc
        answer = evaluation.readable_answer(run.get("answer"))
        hits = evaluation.keypoint_hits(answer, body.key_points) if run.get("status") != "FAILED" else [False] * len(body.key_points)
        metrics = run.get("metrics") or {}
        return {
            "run_id": run.get("run_id"), "condition": body.condition, "status": run.get("status"), "answer": answer,
            "key_point_hits": hits, "key_point_coverage": (sum(hits) / len(hits)) if hits else None,
            "metrics": {k: metrics.get(k) for k in evaluation.METRIC_KEYS},
            "tasks": len(run.get("tasks") or []), "model": run.get("model"), "config_hash": run.get("config_hash"),
            "route": (run.get("effective_config") or {}).get("request_route"),
            # để chấm việc giao tác tử (chỉ tên, không nội dung tài liệu)
            "agents_selected": next((e.get("agents") for e in run.get("events") or [] if e.get("stage") == "agent_selection"), None),
            "task_domains": [t.get("domain") for t in run.get("tasks") or []],
            "review": next(({k: e.get(k) for k in ("review_status", "unsupported")} for e in run.get("events") or []
                            if e.get("stage") == "review_finished"), None),
        }

    @router.post("/eval/stats")
    def eval_stats(body: EvalStatsBody, request: Request) -> dict:
        current_user(request)
        lengths = {len(v) for v in body.scores.values()}
        if len(lengths) != 1 or max(lengths) > 1000:
            raise HTTPException(422, "Các điều kiện phải có cùng số câu hỏi (tối đa 1000).")
        missing = [c for pair in body.pairs for c in pair if c not in body.scores]
        if missing:
            raise HTTPException(422, f"Không có điểm của điều kiện: {', '.join(sorted(set(missing)))}")
        return {
            "conditions": {c: evaluation.describe([v for v in vals if v is not None]) for c, vals in body.scores.items()},
            "comparisons": [{"a": a, "b": b, **evaluation.compare_paired(body.scores[a], body.scores[b])} for a, b in body.pairs],
        }

    # ---------------- Đèn báo độ tin cậy, hồ sơ tài liệu, so sánh phiên bản
    def _chunks_of(user, source_id: str):
        chunks = sorted(owner_pipeline(user).source_store.chunks([source_id]), key=lambda c: c.index)
        if not chunks:
            raise HTTPException(404, "Không tìm thấy tài liệu.")
        _audit(user, chunks)
        return chunks

    @router.post("/grounding")
    async def grounding_check(body: RunRef, request: Request) -> dict:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        run = pipeline.run_store.get(body.run_id)
        if not run:
            raise HTTPException(404, "Không tìm thấy lượt chạy.")
        chunks = [SourceChunk(**item) for cid in grounding.run_evidence_ids(run)[:40] if (item := pipeline.source_store.chunk(cid))]
        out = grounding.ground_answer(evaluation.readable_answer(run.get("answer")), chunks)
        for row in out["sentences"]:
            row["by"] = "lexical"
        out["model_status"] = "not_needed"
        # so từ ngữ không hiểu được câu Việt với tài liệu Anh: hỏi mô hình cục bộ, lỗi thì giữ kết quả so từ ngữ
        # câu có lý do cụ thể (số lạ, ý phủ định, phép tính sai) thì giữ nguyên, không để mô hình nhỏ nâng lên "có căn cứ"
        rows = [r for r in out["sentences"] if r["level"] != "supported" and not r["note"]][:attribution.MAX_SENTENCES]
        order = {c: k for k, c in enumerate(x for r in run.get("task_results") or [] for x in r.get("citations") or [])}
        ranked = sorted(chunks, key=lambda c: order.get(c.chunk_id, len(order)))
        methods: dict[int, str] = {}
        found = None
        if rows:
            try:
                found = await asyncio.wait_for(
                    attribution.match_sentences(provider_factory(), [r["text"].replace("**", "") for r in rows],
                                                ranked, max_single=0, methods=methods),
                    timeout=GROUNDING_MODEL_TIMEOUT_SECONDS,
                )
                out["model_status"] = "unavailable" if found is None else "completed" if "model" in methods.values() else "not_needed"
            except TimeoutError:
                out["model_status"] = "timeout"
            except Exception:
                # Không mất kết quả tất định khi provider không khởi tạo được hoặc lỗi hạ tầng.
                out["model_status"] = "unavailable"
            if out["model_status"] in {"timeout", "unavailable"}:
                logging.getLogger(__name__).warning("grounding_model_fallback reason=%s", out["model_status"])
        names = {c.chunk_id: c.source_name for c in chunks}
        for index, (r, ids) in enumerate(zip(rows, found or [])):
            if ids:
                quote = grounding.best_quote(r["text"], next(c.text for c in chunks if c.chunk_id == ids[0]))
                r.update(level="supported", chunk_id=ids[0], source_name=names[ids[0]], missing_numbers=[], by=methods.get(index, "lexical"),
                         sources=[{"chunk_id": ids[0], "source_name": names[ids[0]], "role": "Căn cứ", "quote": quote}])
        out["counts"] = {lv: sum(r["level"] == lv for r in out["sentences"]) for lv in ("supported", "weak", "unsupported")}
        return out

    @router.post("/profile/local")
    def profile_local(body: SourceRef, request: Request) -> dict:
        """Phần chạy tại máy: chất lượng, thông tin nhạy cảm (đã che), thuật ngữ định nghĩa sẵn, tài liệu liên quan."""
        user = current_user(request)
        chunks = _chunks_of(user, body.source_id)
        everything = owner_pipeline(user).source_store.chunks(None)
        by_source: dict[str, list] = {}
        for c in everything:
            by_source.setdefault(c.source_id, []).append(c)
        names = {c.source_id: c.source_name for c in everything}
        request.state.audit_target = chunks[0].source_name
        doc = document_text(chunks)
        defined, pending = insights.glossary_candidates(doc)
        pii = insights.pii_scan(doc)
        return {"source_id": body.source_id, "source_name": chunks[0].source_name,
                "quality": insights.quality_report(chunks, [c for c in everything if c.source_id != body.source_id]),
                "pii": {"findings": pii["findings"], "counts": pii["counts"]},
                "glossary_defined": defined, "glossary_pending": len(pending),
                "related": insights.related_documents(body.source_id, by_source, names)}

    @router.post("/profile/masked")
    def profile_masked(body: SourceRef, request: Request) -> dict:
        chunks = _chunks_of(current_user(request), body.source_id)
        return {"source_name": chunks[0].source_name, "masked_text": insights.pii_scan(document_text(chunks))["masked_text"]}

    @router.post("/profile/summary")
    async def profile_summary(body: SourceRef, request: Request) -> dict:
        chunks = _chunks_of(current_user(request), body.source_id)
        return await _llm(insights.summarize(provider_factory(), chunks[0].source_name, chunks))

    @router.post("/profile/questions")
    async def profile_questions(body: SourceRef, request: Request) -> dict:
        chunks = _chunks_of(current_user(request), body.source_id)
        return await _llm(insights.suggest_questions(provider_factory(), chunks[0].source_name, chunks))

    @router.post("/profile/glossary")
    async def profile_glossary(body: SourceRef, request: Request) -> dict:
        chunks = _chunks_of(current_user(request), body.source_id)
        defined, pending = insights.glossary_candidates(document_text(chunks))
        model = await _llm(insights.define_terms(provider_factory(), pending))
        return {**model, "terms": defined + model["terms"]}

    @router.post("/compare-docs")
    async def compare_docs(body: CompareDocsBody, request: Request) -> dict:
        user = current_user(request)
        old, new = _chunks_of(user, body.old_source_id), _chunks_of(user, body.new_source_id)
        request.state.audit_target = f"{old[0].source_name} → {new[0].source_name}"
        diff = insights.compare_versions(document_text(old), document_text(new))
        summary = await _llm(insights.summarize_changes(provider_factory(), diff["changes"])) if body.summarize else None
        return {**diff, "old_name": old[0].source_name, "new_name": new[0].source_name, "summary": summary}

    # ---------------- Sơ đồ tư duy, bôi đen để hỏi, báo cáo từ câu trả lời, xuất Word, kiểm tra kho
    @router.post("/mindmap")
    async def mindmap(body: MindmapBody, request: Request) -> dict:
        chunks = _chunks_of(current_user(request), body.source_id)
        request.state.audit_target = chunks[0].source_name
        if body.mode == "outline":
            return {**reading.mindmap_outline(chunks[0].source_name, chunks), "source_id": body.source_id, "source_name": chunks[0].source_name}
        result = await _llm(reading.mindmap_ai(provider_factory(), chunks[0].source_name, chunks))
        if len(result["root"]["children"]) < 2:
            raise HTTPException(502, "Mô hình chưa lập được sơ đồ đủ nhánh; hãy thử lại hoặc dùng sơ đồ theo cấu trúc.")
        return {**result, "source_id": body.source_id, "source_name": chunks[0].source_name}

    @router.post("/related")
    def related(body: SourceRef, request: Request) -> dict:
        """Tài liệu cùng chủ đề (tại máy) cho trình đọc tài liệu."""
        everything = owner_pipeline(current_user(request)).source_store.chunks(None)
        by_source: dict[str, list] = {}
        for c in everything:
            by_source.setdefault(c.source_id, []).append(c)
        if body.source_id not in by_source:
            raise HTTPException(404, "Không tìm thấy tài liệu.")
        return {"related": insights.related_documents(body.source_id, by_source, {c.source_id: c.source_name for c in everything}, limit=6)}

    @router.post("/explain")
    async def explain(body: ExplainBody, request: Request) -> dict:
        current_user(request)
        try:
            return await _llm(reading.explain_selection(provider_factory(), body.source_name, body.selection.strip(), body.context))
        except ValueError as exc:
            raise HTTPException(502, str(exc)) from exc

    @router.post("/answer-report")
    async def answer_report(body: RunRef, request: Request) -> dict:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        run = pipeline.run_store.get(body.run_id)
        if not run:
            raise HTTPException(404, "Không tìm thấy lượt chạy.")
        answer = evaluation.readable_answer(run.get("answer"))
        if not answer.strip() or run.get("status") in {"FAILED", "NO_EVIDENCE"}:
            raise HTTPException(422, "Lượt chạy này không có câu trả lời dựa trên tài liệu để viết báo cáo.")
        # nguồn đã đối chiếu với câu trả lời; chưa có (lượt cũ) thì lấy các đoạn đã đọc
        used = next((e.get("citations") for e in run.get("events") or [] if e.get("stage") == "sources_attached" and e.get("attach_status") == "ok"), None) or grounding.run_evidence_ids(run)[:8]
        evidence = [SourceChunk(**item) for cid in used[:12] if (item := pipeline.source_store.chunk(cid))]
        question = str(run.get("query") or "")
        # Câu hỏi tiếp nối ("Mất bao lâu?") cần kèm câu hỏi trước để báo cáo tự đủ nghĩa.
        prev = next((e.get("previous_request") for e in run.get("events") or [] if e.get("stage") == "follow_up_resolved"), None)
        if prev:
            question = f"{question} (tiếp theo câu hỏi: {prev})"
        request.state.audit_target = body.run_id  # nhật ký không ghi nội dung câu hỏi
        try:
            return await _llm(reading.answer_report(provider_factory(), question, answer, evidence))
        except ValueError as exc:
            raise HTTPException(502, str(exc)) from exc

    def _docx_bytes(body: DocxBody) -> bytes:
        tpl = body.template.model_dump() if body.template else None
        include_charts = tpl.get("include_charts", body.include_charts) if tpl else body.include_charts
        return reading.markdown_to_docx(body.markdown, tpl, include_charts=bool(include_charts))

    @router.post("/export/pdf")
    def export_pdf(body: DocxBody, request: Request) -> Response:
        """Cùng bản Word đó đổi sang PDF. Máy chủ không có LibreOffice thì trả 503 để giao diện dùng hộp thoại in."""
        current_user(request)
        if not office_pdf.soffice():
            raise HTTPException(503, "Máy chủ chưa có LibreOffice để tạo PDF.")
        try:
            pdf = office_pdf.to_pdf(_docx_bytes(body), ".docx")
        except (RuntimeError, OSError, ValueError) as exc:
            logging.getLogger(__name__).warning("Không tạo được PDF: %s", exc)
            raise HTTPException(503, "Chưa tạo được PDF. Bạn thử lại hoặc tải Word.") from exc
        return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="van-ban.pdf"'})

    @router.post("/export/docx")
    def export_docx(body: DocxBody, request: Request) -> Response:
        current_user(request)
        return Response(
            _docx_bytes(body),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="bao-cao.docx"'},
        )

    def _library(user: dict, workspace_id: str | None) -> tuple[dict, dict[str, list], dict[str, str], list[dict]]:
        """(chất lượng, đoạn theo tài liệu, tên, hiệu lực) của kho đang mở; thư mục cá nhân thì chỉ xét tài liệu trong đó."""
        store = owner_pipeline(user).source_store
        inside = None
        if workspace_id:
            _personal_only(user)
            with _db() as db:
                if db.execute(text("SELECT 1 FROM studio_workspaces WHERE workspace_id = :w AND owner_user_id = :o"),
                              {"w": workspace_id, "o": str(user["user_id"])}).scalar() is None:
                    raise HTTPException(404, "Không tìm thấy không gian làm việc.")
                inside = set(db.execute(text("SELECT item_id FROM studio_workspace_items WHERE workspace_id = :w AND item_type = 'source'"),
                                        {"w": workspace_id}).scalars())
        by_source: dict[str, list] = {}
        for c in store.chunks(None):
            if inside is None or c.source_id in inside:
                by_source.setdefault(c.source_id, []).append(c)
        sources = [x for x in store.list_sources() if inside is None or x["source_id"] in inside]
        names = {x["source_id"]: x["source_name"] for x in sources}
        texts = [(sid, names.get(sid, sid), document_text(cs)) for sid, cs in by_source.items()]
        out = reading.library_quality(sources, by_source, versions=replacement_pairs(texts))
        validity = domain_tools.document_validity(texts)["documents"]
        old = {d["source_id"]: d for d in validity if d["status"] == "REPLACED"}
        for doc in out["docs"]:
            it = old.get(doc["source_id"])
            if it:
                newer = next((d["source_id"] for d in validity if it["number"] and it["number"] in d["replaces"]), None)
                doc["issues"].append({"level": "medium", "code": "replaced", "message": f"{it['status_note']}.", "other_id": newer})
        out["with_issues"] = sum(bool(d["issues"]) for d in out["docs"])
        return out, by_source, names, validity

    @router.get("/library-quality")
    def library_quality(request: Request, workspace_id: str | None = None) -> dict:
        """Có workspace_id (thư mục cá nhân): chỉ xét tài liệu của không gian đó, kể cả khi dò trùng."""
        return _library(current_user(request), workspace_id)[0]

    # ---------------- Việc cần xem xét: tính từ tình trạng thật của kho (analysis/work_items.py)
    @router.get("/work-items")
    def list_work_items(request: Request, workspace_id: str | None = None) -> dict:
        user = current_user(request)
        out, by_source, names, validity = _library(user, workspace_id)
        with _db() as db:
            states = dict(db.execute(text("SELECT item_key, state FROM studio_work_item_states WHERE owner_user_id = :o"), {"o": str(user["user_id"])}).all())
        return split_handled(work_items(out, by_source, names, validity), states)

    @router.put("/work-items/state")
    def set_work_item_state(body: WorkStateBody, request: Request) -> dict:
        owner = str(current_user(request)["user_id"])
        with _db() as db:
            if body.state == "open":
                db.execute(text("DELETE FROM studio_work_item_states WHERE owner_user_id = :o AND item_key = :k"), {"o": owner, "k": body.key})
            else:
                db.execute(text("INSERT INTO studio_work_item_states (owner_user_id, item_key, state) VALUES (:o, :k, :s) "
                                "ON CONFLICT (owner_user_id, item_key) DO UPDATE SET state = EXCLUDED.state, updated_at = now()"),
                           {"o": owner, "k": body.key, "s": body.state})
            db.commit()
        return {"key": body.key, "state": body.state}

    @router.get("/admin/feedback")
    def admin_feedback(request: Request, limit: int = 200) -> dict:
        user = current_user(request)
        if str(user.get("role", "")).upper() != "ADMIN":
            raise HTTPException(403, "Chức năng này dành cho quản trị hệ thống.")
        with _db() as db:
            rows = db.execute(text(
                "SELECT f.run_id, f.rating, f.note, f.created_at, COALESCE(u.email, u.username) AS user_label, "
                # ADMIN hệ thống không đọc câu hỏi, câu trả lời của lượt chạy thuộc không gian tổ chức
                "CASE WHEN r.space_id IS NULL THEN r.query ELSE '(không gian tổ chức)' END AS query, "
                "CASE WHEN r.space_id IS NULL THEN r.answer END AS answer, r.status, r.condition FROM studio_feedback f "
                "LEFT JOIN users u ON u.user_id = f.owner_user_id LEFT JOIN runs r ON r.run_id = f.run_id "
                "ORDER BY f.created_at DESC LIMIT :l"), {"l": max(1, min(limit, 1000))}).mappings().all()
            totals = {int(k): int(v) for k, v in db.execute(text("SELECT rating, COUNT(*) FROM studio_feedback GROUP BY rating")).all()}
        items = [{"run_id": r["run_id"], "rating": r["rating"], "note": r["note"], "created_at": r["created_at"].isoformat(),
                  "user": r["user_label"] or "", "query": r["query"] or "", "status": r["status"] or "", "condition": r["condition"] or "",
                  "answer": evaluation.readable_answer(r["answer"])[:600]} for r in rows]
        return {"up": totals.get(1, 0), "down": totals.get(-1, 0), "items": items}

    # ---------------- Chấm mù nhiều người
    def _study(db, *, study_id: str | None = None, code: str | None = None):
        row = db.execute(text("SELECT study_id, owner_user_id, title, code, items, failed, created_at FROM studio_rating_studies WHERE "
                              + ("study_id = :v" if study_id else "code = :v")), {"v": study_id or (code or "").strip().upper()}).mappings().first()
        if not row:
            raise HTTPException(404, "Không tìm thấy đợt chấm. Kiểm tra lại mã.")
        return row

    @router.post("/rating/studies")
    def create_study(body: StudyBody, request: Request) -> dict:
        user = current_user(request)
        _personal_only(user)  # người chấm nhận câu trả lời qua mã: không đưa nội dung tổ chức ra ngoài
        store = owner_pipeline(user).run_store
        rows = []
        for ref in body.items:
            run = store.get(ref.run_id)
            if not run:
                raise HTTPException(404, f"Không tìm thấy lượt chạy {ref.run_id}.")
            answer = evaluation.readable_answer(run.get("answer"))
            # lượt "tự quyết" chạy trên nền C nhưng có bước định tuyến của ô chat: gắn nhãn AUTO để mở mã sau khi chấm cho đúng
            condition = "AUTO" if (run.get("effective_config") or {}).get("request_route") else (run.get("condition") or "?")
            rows.append({"run_id": ref.run_id, "condition": condition, "question": str(run.get("query") or ""),
                         "answer": answer, "status": run.get("status"), "key_points": ref.key_points,
                         "auto_hits": evaluation.keypoint_hits(answer, ref.key_points) if ref.key_points else None})
        items, failed = blind_rating.build_items(rows)
        if not items:
            raise HTTPException(422, "Không có câu trả lời nào để chấm (mọi lượt đều thất bại).")
        study_id = "rs_" + secrets.token_hex(8)
        with _db() as db:
            for _ in range(5):
                code = blind_rating.new_code()
                if not db.execute(text("SELECT 1 FROM studio_rating_studies WHERE code = :c"), {"c": code}).first():
                    break
            db.execute(text("INSERT INTO studio_rating_studies (study_id, owner_user_id, title, code, items, failed) "
                            "VALUES (:i, :o, :t, :c, CAST(:it AS jsonb), CAST(:f AS jsonb))"),
                       {"i": study_id, "o": str(user["user_id"]), "t": body.title.strip(), "c": code,
                        "it": json.dumps(items, ensure_ascii=False), "f": json.dumps(failed, ensure_ascii=False)})
            db.commit()
        request.state.audit_target = body.title.strip()
        return {"study_id": study_id, "code": code, "items": len(items), "failed_runs": len(failed)}

    @router.get("/rating/studies")
    def list_studies(request: Request) -> list[dict]:
        owner = str(current_user(request)["user_id"])
        with _db() as db:
            rows = db.execute(text(
                "SELECT s.study_id, s.title, s.code, s.created_at, jsonb_array_length(s.items) AS items, jsonb_array_length(s.failed) AS failed, "
                "COUNT(r.item_id) AS ratings, COUNT(DISTINCT r.rater_user_id) AS raters FROM studio_rating_studies s "
                "LEFT JOIN studio_ratings r ON r.study_id = s.study_id WHERE s.owner_user_id = :o "
                "GROUP BY s.study_id ORDER BY s.created_at DESC"), {"o": owner}).mappings().all()
        return [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows]

    @router.get("/rating/studies/{study_id}/results")
    def study_results(study_id: str, request: Request) -> dict:
        owner = str(current_user(request)["user_id"])
        with _db() as db:
            st = _study(db, study_id=study_id)
            if st["owner_user_id"] != owner:
                raise HTTPException(404, "Không tìm thấy đợt chấm.")
            rows = db.execute(text("SELECT r.item_id, r.scores, r.note, COALESCE(u.email, u.username, r.rater_user_id) AS rater "
                                   "FROM studio_ratings r LEFT JOIN users u ON u.user_id = r.rater_user_id WHERE r.study_id = :s"),
                              {"s": study_id}).mappings().all()
        ratings = [{"item_id": r["item_id"], "rater": r["rater"], "scores": r["scores"], "note": r["note"]} for r in rows]
        result = blind_rating.aggregate(st["items"], st["failed"], ratings)
        cond = {it["item_id"]: it["condition"] for it in st["items"]}
        result["notes"] = [{"condition": cond.get(r["item_id"]), "note": r["note"]} for r in ratings if r["note"]]
        return {"study_id": study_id, "title": st["title"], "code": st["code"], **result}

    @router.delete("/rating/studies/{study_id}")
    def delete_study(study_id: str, request: Request) -> dict:
        owner = str(current_user(request)["user_id"])
        with _db() as db:
            n = db.execute(text("DELETE FROM studio_rating_studies WHERE study_id = :s AND owner_user_id = :o"), {"s": study_id, "o": owner}).rowcount
            db.commit()
        if not n:
            raise HTTPException(404, "Không tìm thấy đợt chấm.")
        return {"deleted": study_id}

    # 29/11 (WEB-AUTH-15): đoán mã đợt chấm bị giới hạn theo tài khoản
    rating_join_failures = SlidingLimiter(20, 15 * 60, message="Nhập sai mã quá nhiều lần. Thử lại sau 15 phút.")

    @router.get("/rating/join/{code}")
    def join_study(code: str, request: Request) -> dict:
        user = current_user(request)
        rater = str(user["user_id"])
        rating_join_failures.check(rater)
        with _db() as db:
            try:
                st = _study(db, code=code)
            except HTTPException as exc:
                if exc.status_code == 404:
                    rating_join_failures.hit(rater)
                raise
            if st["owner_user_id"] == rater:
                raise HTTPException(403, "Người tạo đợt chấm không tự chấm để giữ tính mù. Hãy đăng nhập bằng tài khoản của người chấm.")
            mine = db.execute(text("SELECT item_id, scores, note FROM studio_ratings WHERE study_id = :s AND rater_user_id = :r"),
                              {"s": st["study_id"], "r": rater}).mappings().all()
        return {"title": st["title"], "code": st["code"], "items": blind_rating.rater_view(st["items"], rater, st["study_id"]),
                "mine": {m["item_id"]: {**m["scores"], "note": m["note"]} for m in mine}}

    @router.put("/rating/join/{code}/{item_id}")
    def save_score(code: str, item_id: str, body: ScoreBody, request: Request) -> dict:
        user = current_user(request)
        rater = str(user["user_id"])
        rating_join_failures.check(rater)
        with _db() as db:
            try:
                st = _study(db, code=code)
            except HTTPException as exc:
                if exc.status_code == 404:
                    rating_join_failures.hit(rater)
                raise
            if st["owner_user_id"] == rater:
                raise HTTPException(403, "Người tạo đợt chấm không tự chấm để giữ tính mù.")
            item = next((it for it in st["items"] if it["item_id"] == item_id), None)
            if not item:
                raise HTTPException(404, "Không tìm thấy mục chấm.")
            try:
                scores = blind_rating.validate_score(body.model_dump(exclude={"note"}), len(item["key_points"]))
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            db.execute(text("INSERT INTO studio_ratings (study_id, rater_user_id, item_id, scores, note) VALUES (:s, :r, :i, CAST(:sc AS jsonb), :n) "
                            "ON CONFLICT (study_id, rater_user_id, item_id) DO UPDATE SET scores = EXCLUDED.scores, note = EXCLUDED.note, updated_at = now()"),
                       {"s": st["study_id"], "r": rater, "i": item_id, "sc": json.dumps(scores), "n": body.note.strip()})
            db.commit()
        return {"item_id": item_id, "saved": True}

    # ---------------- Phản hồi, nhật ký hoạt động, tổng quan
    @router.post("/feedback")
    def save_feedback(body: FeedbackBody, request: Request) -> dict:
        user = current_user(request)
        owner = str(user["user_id"])
        if not owner_pipeline(user).run_store.get(body.run_id):
            raise HTTPException(404, "Không tìm thấy lượt chạy.")
        with _db() as db:
            if body.rating == 0:
                db.execute(text("DELETE FROM studio_feedback WHERE owner_user_id = :o AND run_id = :r"), {"o": owner, "r": body.run_id})
            else:
                db.execute(text("INSERT INTO studio_feedback (owner_user_id, run_id, rating, note) VALUES (:o, :r, :g, :n) "
                                "ON CONFLICT (owner_user_id, run_id) DO UPDATE SET rating = EXCLUDED.rating, note = EXCLUDED.note, created_at = now()"),
                           {"o": owner, "r": body.run_id, "g": body.rating, "n": body.note.strip()})
            db.commit()
        return {"run_id": body.run_id, "rating": body.rating}

    @router.get("/feedback")
    def list_feedback(request: Request) -> dict:
        owner = str(current_user(request)["user_id"])
        with _db() as db:
            rows = db.execute(text("SELECT run_id, rating, note FROM studio_feedback WHERE owner_user_id = :o ORDER BY created_at DESC LIMIT 1000"),
                              {"o": owner}).mappings().all()
        return {r["run_id"]: {"rating": r["rating"], "note": r["note"]} for r in rows}

    @router.get("/activity/page")
    def activity_page(request: Request, page: int = 1, size: int = 20, q: str = "") -> dict:
        """Nhật ký hoạt động theo trang (mới nhất trước); q lọc theo thao tác hoặc đối tượng."""
        owner = str(current_user(request)["user_id"])
        size = max(5, min(size, 100))
        page = max(1, page)
        where = "owner_user_id = :o" + (" AND (action ILIKE :q OR target ILIKE :q)" if q.strip() else "")
        args = {"o": owner, "q": f"%{q.strip()}%", "l": size, "off": (page - 1) * size}
        with _db() as db:
            total = int(db.execute(text(f"SELECT COUNT(*) FROM studio_activity WHERE {where}"), args).scalar() or 0)
            rows = db.execute(text(f"SELECT action, target, status, created_at FROM studio_activity WHERE {where} "
                                   "ORDER BY created_at DESC, activity_id DESC LIMIT :l OFFSET :off"), args).mappings().all()
        return {"rows": [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows],
                "total": total, "page": page, "size": size, "pages": max(1, -(-total // size))}

    @router.get("/activity")
    def list_activity(request: Request, limit: int = 100) -> list[dict]:
        owner = str(current_user(request)["user_id"])
        with _db() as db:
            rows = db.execute(text("SELECT action, target, status, created_at FROM studio_activity WHERE owner_user_id = :o "
                                   "ORDER BY created_at DESC, activity_id DESC LIMIT :l"), {"o": owner, "l": max(1, min(limit, 5000))}).mappings().all()
        return [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows]

    @router.get("/overview")
    def overview(request: Request) -> dict:
        """Số liệu sử dụng thật của tài khoản: tài liệu, lượt hỏi ở ô chat (không tính lượt thực nghiệm), token, phản hồi, báo cáo."""
        user = current_user(request)
        owner = str(user["user_id"])
        pipeline = owner_pipeline(user)
        sources = pipeline.source_store.list_sources()
        store = pipeline.run_store
        # kho PostgreSQL có truy vấn gọn (không tải cột JSON lớn, gom trích dẫn trong một truy vấn); kho tệp dùng cách cũ
        runs = store.list_light(limit=500, product_only=True) if hasattr(store, "list_light") else store.list(limit=500)
        names = {s["source_id"]: s["source_name"] for s in sources}
        cited: Counter = Counter()
        # shortcut: đọc toàn bộ đoạn của tài khoản để tách từ ghép; kho rất lớn thì cần lưu sẵn từ vựng
        topics = reading.question_topics(runs, reading.bigram_vocabulary(c.text for c in pipeline.source_store.chunks(None)))
        window = runs[:OVERVIEW_CITE_WINDOW]  # 120 lượt gần nhất; cần cột citations riêng nếu muốn đếm toàn bộ
        if hasattr(store, "recent_citations"):
            citations = store.recent_citations(len(window), product_only=True)
        else:
            citations = [cid for r in window for res in (store.get(r["run_id"]) or {}).get("task_results") or [] for cid in res.get("citations") or []]
        for cid in citations:
            cited[str(cid).rsplit("_c", 1)[0]] += 1
        measured = [r.get("metrics") or {} for r in runs if r.get("metrics")]
        tokens = [int(m.get("input_tokens") or 0) + int(m.get("output_tokens") or 0) for m in measured if m.get("input_tokens") is not None]
        latency = [int(m["latency_ms"]) for m in measured if m.get("latency_ms")]
        with _db() as db:
            fb = {int(k): int(v) for k, v in db.execute(text("SELECT rating, COUNT(*) FROM studio_feedback WHERE owner_user_id = :o GROUP BY rating"), {"o": owner}).all()}
            reports = {k: int(v) for k, v in db.execute(text("SELECT kind, COUNT(*) FROM studio_reports WHERE owner_user_id = :o AND space_id IS NULL GROUP BY kind"), {"o": owner}).all()}
        return {
            "sources": len(sources), "chunks": sum(int(s.get("chunk_count") or 0) for s in sources), "runs": len(runs),
            "runs_by_condition": dict(Counter(r.get("condition") or "?" for r in runs)),
            "runs_by_status": dict(Counter(r.get("status") or "?" for r in runs)),
            "tokens_total": sum(tokens) if tokens else None, "tokens_avg": round(sum(tokens) / len(tokens)) if tokens else None,
            "latency_avg_ms": round(sum(latency) / len(latency)) if latency else None,
            "feedback": {"up": fb.get(1, 0), "down": fb.get(-1, 0)}, "reports": reports,
            "top_documents": [{"source_id": sid, "source_name": names[sid], "citations": n} for sid, n in cited.most_common(8) if sid in names][:5],
            "cite_window": len(window),
            "unused_documents": [{"source_id": s["source_id"], "source_name": s["source_name"]} for s in sources if s["source_id"] not in cited] if window else [],
            **topics,
            **reading.usage_patterns(runs),
        }

    # ---------------- Báo cáo đã lưu
    def _report_sources(payload: str) -> str:
        return json.dumps(sorted(set(re.findall(r"src_[0-9a-f]{16}", payload))))

    # Bài đang soạn của tổ chức chỉ hiện trong đúng tổ chức đó. Kết quả cá nhân của chính mình thì đang ở đâu cũng xem được, như trước.
    _SCOPE = "owner_user_id = :o AND space_id IS NOT DISTINCT FROM CAST(:sp AS TEXT)"
    _MINE = "owner_user_id = :o AND (space_id IS NULL OR space_id = CAST(:sp AS TEXT))"

    def _scope(user: dict) -> dict[str, Any]:
        return {"o": str(user["user_id"]), "sp": user.get("space_id")}

    def _org_visible(user: dict) -> set[str] | None:
        """None = cá nhân, không cần lọc. Trong tổ chức: bài chỉ mở được khi còn quyền với MỌI tài liệu nguồn."""
        return {str(s["source_id"]) for s in owner_pipeline(user).source_store.list_sources()} if user.get("space_id") else None

    @router.get("/reports")
    def list_reports(request: Request, kind: str | None = None, q: str | None = Query(default=None, max_length=200),
                     offset: int = Query(default=0, ge=0)) -> list[dict]:
        """Ghim trước, mới trước; mỗi lần 100. q: tìm trong tiêu đề VÀ nội dung (không phân biệt hoa thường)."""
        user = current_user(request)
        if kind != "composer":
            user = {**user, "space_id": None}
        like = "%" + re.sub(r"([\\%_])", r"\\\1", q.strip()) + "%" if q and q.strip() else None
        with _db() as db:
            rows = db.execute(text(
                "SELECT report_id, workspace_id, kind, title, pinned, payload->>'tool' AS tool, payload->>'template_id' AS template_id, source_ids, created_at, updated_at FROM studio_reports "
                f"WHERE {_SCOPE} AND (CAST(:k AS TEXT) IS NULL OR kind = :k) "
                "AND (CAST(:q AS TEXT) IS NULL OR title ILIKE :q OR payload::text ILIKE :q) "
                "ORDER BY pinned DESC, updated_at DESC, report_id LIMIT 100 OFFSET :f"),
                {**_scope(user), "k": kind, "q": like, "f": offset}).mappings().all()
        visible = _org_visible(user) if rows else None
        out = []
        for r in rows:
            row = {**dict(r), "created_at": r["created_at"].isoformat(), "updated_at": r["updated_at"].isoformat()}
            ids = row.pop("source_ids", None) or []
            if visible is not None and not access.can_view_all(ids, visible):
                if like:  # đang tìm theo nội dung: có mặt trong kết quả đã là lộ
                    continue
                row.update(title="(Đã ẩn do thay đổi quyền truy cập)", locked=True)
            out.append({**row, "source_count": len(ids)})
        return out

    @router.get("/reports-stale")
    def stale_reports(request: Request) -> dict:
        """Kết quả có nguồn đã bị xóa hoặc đã có bản thay thế. Chỉ xét ở không gian cá nhân (nơi kết quả được lưu)."""
        user = current_user(request)
        if user.get("space_id"):
            return {}
        with _db() as db:
            rows = db.execute(text("SELECT report_id, source_ids FROM studio_reports WHERE owner_user_id = :o AND space_id IS NULL AND source_ids <> '[]'::jsonb"),
                              {"o": str(user["user_id"])}).all()
        if not rows:
            return {}
        store = owner_pipeline(user).source_store
        names = {x["source_id"]: x["source_name"] for x in store.list_sources()}
        by: dict[str, list[str]] = {}
        for c in store.chunks(None):
            by.setdefault(c.source_id, []).append(c.text)
        validity = domain_tools.document_validity([(sid, names.get(sid, sid), "\n\n".join(t)) for sid, t in by.items()])["documents"]
        newer = {o["source_id"]: n["source_id"] for o in validity for n in validity if o is not n and o.get("number") and o["number"] in n["replaces"]}
        out = {}
        for report_id, ids in rows:
            # kết quả đã dùng cả bản thay thế (so sánh hai bản, rà hiệu lực cả kho) thì không phải kết quả cũ
            missing, replaced = [x for x in ids if x not in names], [names[x] for x in ids if x in newer and newer[x] not in ids]
            if missing or replaced:
                out[report_id] = {"missing": len(missing), "replaced": replaced}
        return out

    @router.patch("/reports/{report_id}/meta")
    def report_meta(report_id: str, body: ReportMeta, request: Request) -> dict:
        """Đổi tên, ghim; không đụng nội dung nên không đổi ngày cập nhật."""
        user = current_user(request)
        with _db() as db:
            n = db.execute(text(f"UPDATE studio_reports SET title = COALESCE(:t, title), pinned = COALESCE(:p, pinned) WHERE report_id = :r AND {_MINE}"),
                           {"t": body.title.strip() if body.title else None, "p": body.pinned, "r": report_id, **_scope(user)}).rowcount
            db.commit()
        if not n:
            raise HTTPException(404, "Không tìm thấy báo cáo.")
        return {"report_id": report_id}

    @router.post("/reports")
    def save_report(body: ReportBody, request: Request) -> dict:
        user = current_user(request)
        if user.get("space_id") and body.kind != "composer":  # 15/12: bài đang soạn được lưu TRONG không gian đó; loại khác vẫn chỉ lưu ở cá nhân
            raise HTTPException(400, "Kết quả trong không gian tổ chức không được lưu vào Kết quả đã lưu (để không giữ nội dung tổ chức sau khi rời đi). "
                                     "Chuyển sang không gian cá nhân để lưu, hoặc xuất Word/PDF.")
        owner = str(user["user_id"])
        payload = json.dumps(body.payload, ensure_ascii=False)
        if len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise HTTPException(413, "Báo cáo quá lớn để lưu.")
        report_id = "rpt_" + secrets.token_hex(8)
        request.state.audit_target = body.title.strip()
        with _db() as db:
            if body.workspace_id and db.execute(text("SELECT 1 FROM studio_workspaces WHERE workspace_id = :w AND owner_user_id = :o"),
                                                {"w": body.workspace_id, "o": owner}).scalar() is None:
                raise HTTPException(404, "Không tìm thấy không gian làm việc.")
            db.execute(text("INSERT INTO studio_reports (report_id, owner_user_id, space_id, workspace_id, kind, title, payload, source_ids) "
                            "VALUES (:r, :o, :sp, :w, :k, :t, CAST(:p AS JSONB), CAST(:s AS JSONB))"),
                       {"r": report_id, **_scope(user), "w": body.workspace_id, "k": body.kind, "t": body.title.strip(), "p": payload, "s": _report_sources(payload)})
            db.commit()
        return {"report_id": report_id}

    @router.get("/reports/{report_id}")
    def get_report(report_id: str, request: Request) -> dict:
        user = current_user(request)
        with _db() as db:
            row = db.execute(text("SELECT report_id, workspace_id, space_id, kind, title, payload, source_ids, created_at FROM studio_reports "
                                  f"WHERE report_id = :r AND {_MINE}"), {"r": report_id, **_scope(user)}).mappings().first()
        if row is None:
            raise HTTPException(404, "Không tìm thấy báo cáo.")
        out = {**dict(row), "created_at": row["created_at"].isoformat()}
        ids, visible = out.pop("source_ids", None) or [], _org_visible(user) if out.get("space_id") else None
        if visible is not None and not access.can_view_all(ids, visible):
            raise HTTPException(403, "Bài này dùng tài liệu bạn không còn quyền xem nên đã bị ẩn.")
        return out

    @router.patch("/reports/{report_id}")
    def update_report(report_id: str, body: ReportUpdate, request: Request) -> dict:
        user = current_user(request)
        payload = json.dumps(body.payload, ensure_ascii=False)
        if len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise HTTPException(413, "Báo cáo quá lớn để lưu.")
        with _db() as db:
            updated = db.execute(text("UPDATE studio_reports SET payload = CAST(:p AS JSONB), source_ids = CAST(:s AS JSONB), title = COALESCE(:t, title), updated_at = now() "
                                      f"WHERE report_id = :r AND {_SCOPE}"),
                                 {"p": payload, "s": _report_sources(payload), "t": body.title.strip() if body.title else None, "r": report_id, **_scope(user)}).rowcount
            db.commit()
        if not updated:
            raise HTTPException(404, "Không tìm thấy báo cáo.")
        return {"report_id": report_id}

    @router.delete("/reports/{report_id}")
    def delete_report(report_id: str, request: Request) -> dict:
        user = current_user(request)
        with _db() as db:
            deleted = db.execute(text(f"DELETE FROM studio_reports WHERE report_id = :r AND {_MINE}"),
                                 {"r": report_id, **_scope(user)}).rowcount
            db.commit()
        if not deleted:
            raise HTTPException(404, "Không tìm thấy báo cáo.")
        return {"deleted": report_id}

    return router
