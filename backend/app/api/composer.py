"""API Router cho Trang `Soạn thảo AI` đa tài liệu vận hành bởi đội 11 Agent thật.

- GET  /api/studio/composer/templates       : Danh sách 6 mẫu văn bản + 3 giọng văn + danh sách chuyên gia 11 Agent.
- POST /api/studio/composer/outline         : Orchestrator gợi ý tiêu đề, dàn ý & phân công chuyên gia 11 Agent.
- POST /api/studio/composer/generate        : NDJSON stream soạn từng mục theo thời gian thực có trích dẫn & kiểm định bằng chứng.
- POST /api/studio/composer/rewrite-section : Chỉnh sửa / rút gọn / chi tiết hóa / chuyển dạng bảng cho riêng 1 mục.
"""

from __future__ import annotations

import json
import time
from typing import Annotated, Any, AsyncIterator, Callable, Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from app.analysis import composer as composer_core
from app.core.secret_audit import log_secret_access
from app.providers.factory import get_provider

TemplateId = Literal["briefing", "announcement", "comparison", "plan", "report", "compliance", "custom",
                     "official_letter", "decision", "minutes", "email", "application", "proposal", "progress", "guide", "faq", "lesson"]
LengthId = Literal["short", "standard", "long"]
Details = dict[Annotated[str, StringConstraints(max_length=32)], Annotated[str, StringConstraints(max_length=300)]]
ToneId = Literal["formal", "concise", "technical"]
RewriteMode = Literal["shorten", "expand", "table", "formal", "simple", "fix", "custom"]


class OutlineRequest(BaseModel):
    source_ids: list[str] = Field(min_length=1, max_length=40)
    template_id: TemplateId = "briefing"
    instruction: str = Field(default="", max_length=2000)
    length: LengthId = "standard"
    details: Details = Field(default_factory=dict, max_length=8)


class PickRequest(BaseModel):
    instruction: str = Field(default="", max_length=2000)
    template_id: TemplateId = "briefing"


class SectionSpec(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=200)
    guidance: str = Field(default="", max_length=800)
    agent_id: str | None = Field(default="auto", max_length=32)


class GenerateRequest(BaseModel):
    title: str = Field(default="", max_length=220)
    template_id: TemplateId = "briefing"
    tone: ToneId = "formal"
    instruction: str = Field(default="", max_length=2000)
    source_ids: list[str] = Field(min_length=1, max_length=40)
    sections: list[SectionSpec] = Field(default_factory=list, max_length=10)
    length: LengthId = "standard"
    details: Details = Field(default_factory=dict, max_length=8)


class RewriteSectionRequest(BaseModel):
    doc_title: str = Field(min_length=1, max_length=220)
    section_id: str = Field(min_length=1, max_length=40)
    section_title: str = Field(min_length=1, max_length=200)
    current_content: str = Field(min_length=1, max_length=20000)
    mode: RewriteMode = "custom"
    custom_instruction: str = Field(default="", max_length=1500)
    tone: ToneId = "formal"
    agent_id: str | None = Field(default="auto", max_length=32)
    source_ids: list[str] = Field(min_length=1, max_length=40)


class AddSectionRequest(BaseModel):
    doc_title: str = Field(min_length=1, max_length=220)
    template_id: TemplateId = "briefing"
    tone: ToneId = "formal"
    instruction: str = Field(default="", max_length=2000)
    section_title: str = Field(min_length=1, max_length=200)
    section_guidance: str = Field(default="", max_length=800)
    agent_id: str | None = Field(default="auto", max_length=32)
    source_ids: list[str] = Field(min_length=1, max_length=40)
    existing_titles: list[str] = Field(default_factory=list, max_length=15)
    section_id: str | None = Field(default=None, max_length=40)
    length: LengthId = "standard"
    details: Details = Field(default_factory=dict, max_length=8)


class CheckSectionRequest(BaseModel):
    section_title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    template_id: TemplateId = "briefing"
    source_ids: list[str] = Field(min_length=1, max_length=40)
    details: Details = Field(default_factory=dict, max_length=8)


class RewriteTextRequest(BaseModel):
    text: str = Field(min_length=2, max_length=3000)
    context: str = Field(default="", max_length=20000)
    mode: Literal["shorten", "expand", "formal", "simple", "custom"] = "simple"
    custom_instruction: str = Field(default="", max_length=500)
    source_ids: list[str] = Field(min_length=1, max_length=40)


def _ndjson(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")


def _embed_fn_of(pipeline: Any) -> Callable[[str], tuple[float, ...]] | None:
    embedder = getattr(getattr(pipeline, "candidate_index", None), "embedder", None)
    if embedder is not None and hasattr(embedder, "embed"):
        return embedder.embed
    return None


def _validated_chunks(pipeline: Any, source_ids: list[str]) -> list[Any]:
    dedup_ids = list(dict.fromkeys(s.strip() for s in source_ids if s and s.strip()))
    if not dedup_ids:
        raise HTTPException(400, "Vui lòng chọn ít nhất 1 tài liệu nguồn.")
    visible_ids = {str(s["source_id"]) for s in pipeline.source_store.list_sources()}
    denied = [sid for sid in dedup_ids if sid not in visible_ids]
    if denied:
        raise HTTPException(404, "Một hoặc nhiều tài liệu nguồn không tồn tại hoặc nằm ngoài quyền truy cập của bạn.")
    chunks = pipeline.source_store.chunks(dedup_ids)
    if not chunks:
        raise HTTPException(404, "Các tài liệu đã chọn chưa có nội dung văn bản để biên soạn.")
    return chunks


def build_router(
    *,
    current_user: Callable[[Request], dict],
    owner_pipeline: Callable[..., Any],
    session_factory: Callable[[], Any],
    provider_factory: Callable[[], Any] = get_provider,
) -> APIRouter:
    router = APIRouter(prefix="/api/studio/composer", tags=["studio-composer"])

    def _audit_secret(user: dict, source_ids: set[str]) -> None:
        if source_ids:
            log_secret_access(session_factory(), str(user["user_id"]), source_ids, "ASK")

    @router.get("/templates")
    def list_templates(request: Request) -> dict[str, Any]:
        current_user(request)
        specialists = [composer_core.agent_metadata(aid) for aid in composer_core.COMPOSER_SPECIALISTS]
        return {
            "templates": composer_core.COMPOSER_TEMPLATES,
            "tones": list(composer_core.COMPOSER_TONES.values()),
            "specialists": specialists,
            "lengths": [{"id": v["id"], "label": v["label"]} for v in composer_core.COMPOSER_LENGTHS.values()],
        }

    @router.post("/pick-sources")
    def pick_sources_endpoint(body: PickRequest, request: Request) -> dict[str, Any]:
        """Tài liệu liên quan tới yêu cầu; yêu cầu trống thì không đoán."""
        pipeline = owner_pipeline(current_user(request))
        if len(body.instruction.strip()) < 6:
            return {"source_ids": []}
        chunks = list(pipeline.source_store.chunks(None))
        picked = composer_core.pick_sources(chunks, body.instruction)
        return {"source_ids": composer_core.drop_replaced(picked, chunks, body.instruction, body.template_id)}

    @router.post("/outline")
    async def suggest_outline_endpoint(body: OutlineRequest, request: Request) -> dict[str, Any]:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        chunks = _validated_chunks(pipeline, body.source_ids)
        _audit_secret(user, {c.source_id for c in chunks})
        try:
            return await composer_core.suggest_outline(
                provider_factory(),
                template_id=body.template_id,
                instruction=body.instruction,
                chunks=chunks,
                embed=_embed_fn_of(pipeline),
                length=body.length,
                details=body.details,
            )
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            raise HTTPException(
                503,
                "Không thể kết nối mô hình AI cục bộ (Ollama). Hãy kiểm tra Ollama đang chạy rồi thử lại.",
            ) from exc

    @router.post("/generate")
    async def generate_document_endpoint(body: GenerateRequest, request: Request) -> StreamingResponse:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        chunks = _validated_chunks(pipeline, body.source_ids)
        dedup_source_ids = list(dict.fromkeys(body.source_ids))
        embed_fn = _embed_fn_of(pipeline)
        provider = provider_factory()
        template = composer_core.get_template(body.template_id)

        async def stream() -> AsyncIterator[bytes]:
            started_all = time.perf_counter()
            total_tokens = 0
            completed = 0
            grounded_complete = 0
            previous_summaries: list[str] = []
            used_source_ids: set[str] = set()

            active_title = body.title.strip() or template["default_title"]
            active_sections: list[SectionSpec] = list(body.sections)

            # Chế độ 1 chạm: nếu người dùng bấm 'Soạn ngay' không nhập dàn ý trước,
            # Orchestrator tự đọc tài liệu nguồn lập tiêu đề + dàn ý + phân công 11 Agent rồi stream thẳng.
            if not active_sections:
                yield _ndjson({
                    "type": "outline_thinking",
                    "message": "Orchestrator đang đọc tài liệu nguồn để lập cấu trúc văn bản và phân công 11 Agent…",
                })
                try:
                    planned = await composer_core.suggest_outline(
                        provider,
                        template_id=body.template_id,
                        instruction=body.instruction,
                        chunks=chunks,
                        embed=embed_fn,
                        length=body.length,
                        details=body.details,
                    )
                    total_tokens += int(planned.get("total_tokens", 0) or 0)
                    if not body.title.strip() and planned.get("title"):
                        active_title = str(planned["title"]).strip()
                    active_sections = [
                        SectionSpec(
                            id=str(s.get("id") or f"sec_{i + 1}"),
                            title=str(s.get("title") or f"Mục {i + 1}"),
                            guidance=str(s.get("guidance") or ""),
                            agent_id=str(s.get("agent_id") or "auto"),
                        )
                        for i, s in enumerate(planned.get("sections") or [])
                    ]
                except Exception:
                    active_sections = [
                        SectionSpec(id=f"sec_{i + 1}", title=s["title"], guidance=s["guidance"], agent_id="auto")
                        for i, s in enumerate(template["sections"])
                    ]
                yield _ndjson({
                    "type": "outline_ready",
                    "title": active_title,
                    "sections": [
                        {
                            "id": s.id,
                            "title": s.title,
                            "guidance": s.guidance,
                            "agent_id": s.agent_id or "auto",
                        }
                        for s in active_sections
                    ],
                })

            elif not body.title.strip():
                active_title = await composer_core.suggest_title(provider, body.template_id, body.instruction, [s.title for s in active_sections])

            yield _ndjson({
                "type": "session_start",
                "title": active_title,
                "template_id": template["id"],
                "docx_kind": template["docx_kind"],
                "tone": body.tone,
                "total_sections": len(active_sections),
            })

            for idx, sec in enumerate(active_sections):
                if await request.is_disconnected():
                    break
                agent_meta = composer_core.assign_composer_agent(
                    sec.title,
                    sec.guidance,
                    requested_agent=sec.agent_id,
                    embed=embed_fn,
                )
                yield _ndjson({
                    "type": "section_thinking",
                    "index": idx,
                    "section_id": sec.id,
                    "title": sec.title,
                    **agent_meta,
                })
                try:
                    result, evidence = await composer_core.draft_section(
                        provider,
                        pipeline,
                        doc_title=active_title,
                        template_id=body.template_id,
                        tone_id=body.tone,
                        instruction=body.instruction,
                        section_id=sec.id,
                        section_title=sec.title,
                        section_guidance=sec.guidance,
                        requested_agent=sec.agent_id,
                        all_chunks=chunks,
                        source_ids=dedup_source_ids,
                        previous_summaries=previous_summaries,
                        embed=embed_fn,
                        length=body.length,
                        details=body.details,
                    )
                    used_source_ids.update(c.source_id for c in evidence)
                    total_tokens += int(result.get("total_tokens", 0) or 0)
                    completed += 1
                    if result.get("status") == "COMPLETE":
                        grounded_complete += 1
                    first_line = (result.get("content") or "").splitlines()[0][:180] if result.get("content") else ""
                    if first_line:
                        # thư ngắn, các mục nối liền nhau: đưa cả đoạn trước để mục sau không giới thiệu lại
                        previous_summaries.append(f"{sec.title}: {result['content'][:2500] if template['layout'] == 'letter' else first_line}")
                    yield _ndjson({
                        "type": "section_done",
                        "index": idx,
                        "section": result,
                    })
                except Exception as exc:
                    yield _ndjson({
                        "type": "section_error",
                        "index": idx,
                        "section_id": sec.id,
                        "title": sec.title,
                        "error": ("Mô hình AI chưa phản hồi." if isinstance(exc, (httpx.HTTPError, OSError))
                                  else "Mô hình không trả về nội dung cho mục này."),
                    })

            _audit_secret(user, used_source_ids)
            yield _ndjson({
                "type": "session_done",
                "completed_sections": completed,
                "total_sections": len(active_sections),
                "grounded_complete": grounded_complete,
                "total_tokens": total_tokens,
                "total_latency_ms": round((time.perf_counter() - started_all) * 1000),
            })

        return StreamingResponse(
            stream(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @router.post("/rewrite-section")
    async def rewrite_section_endpoint(body: RewriteSectionRequest, request: Request) -> dict[str, Any]:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        chunks = _validated_chunks(pipeline, body.source_ids)
        try:
            result, evidence = await composer_core.rewrite_section(
                provider_factory(),
                pipeline,
                doc_title=body.doc_title.strip(),
                section_id=body.section_id,
                section_title=body.section_title.strip(),
                current_content=body.current_content,
                mode=body.mode,
                custom_instruction=body.custom_instruction,
                tone_id=body.tone,
                requested_agent=body.agent_id,
                all_chunks=chunks,
                source_ids=list(dict.fromkeys(body.source_ids)),
                embed=_embed_fn_of(pipeline),
            )
            _audit_secret(user, {c.source_id for c in evidence})
            return result
        except ValueError as exc:
            raise HTTPException(502, "Mô hình không trả về nội dung. Bạn thử lại nhé.") from exc
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            raise HTTPException(
                503,
                "Không thể kết nối mô hình AI cục bộ (Ollama). Hãy kiểm tra Ollama đang chạy rồi thử lại.",
            ) from exc

    @router.post("/add-section")
    async def add_section_endpoint(body: AddSectionRequest, request: Request) -> dict[str, Any]:
        """Viết nối tiếp 1 mục mới vào cuối văn bản hiện tại mà không cần chạy lại toàn bộ bài."""
        user = current_user(request)
        pipeline = owner_pipeline(user)
        chunks = _validated_chunks(pipeline, body.source_ids)
        clean_title = composer_core._clean_section_title(body.section_title) or body.section_title.strip()
        try:
            result, evidence = await composer_core.draft_section(
                provider_factory(),
                pipeline,
                doc_title=body.doc_title.strip(),
                template_id=body.template_id,
                tone_id=body.tone,
                instruction=body.instruction,
                section_id=body.section_id or f"sec_{uuid4().hex[:8]}",
                section_title=clean_title,
                section_guidance=body.section_guidance.strip(),
                requested_agent=body.agent_id,
                all_chunks=chunks,
                source_ids=list(dict.fromkeys(body.source_ids)),
                previous_summaries=[t.strip()[:160] for t in body.existing_titles if t and t.strip()],
                embed=_embed_fn_of(pipeline),
                length=body.length,
                details=body.details,
            )
            _audit_secret(user, {c.source_id for c in evidence})
            return result
        except ValueError as exc:
            raise HTTPException(502, "Mô hình không trả về nội dung. Bạn thử lại nhé.") from exc
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            raise HTTPException(
                503,
                "Không thể kết nối mô hình AI cục bộ (Ollama). Hãy kiểm tra Ollama đang chạy rồi thử lại.",
            ) from exc

    @router.post("/check-section")
    async def check_section_endpoint(body: CheckSectionRequest, request: Request) -> dict[str, Any]:
        user = current_user(request)
        pipeline = owner_pipeline(user)
        chunks = _validated_chunks(pipeline, body.source_ids)
        try:
            result, evidence = await composer_core.check_section(
                provider_factory(), pipeline, section_title=body.section_title, content=body.content,
                template_id=body.template_id, details=body.details, all_chunks=chunks,
                source_ids=list(dict.fromkeys(body.source_ids)),
            )
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            raise HTTPException(503, "Không thể kết nối mô hình AI cục bộ (Ollama). Hãy kiểm tra Ollama đang chạy rồi thử lại.") from exc
        _audit_secret(user, {c.source_id for c in evidence})
        return result

    @router.post("/rewrite-text")
    async def rewrite_text_endpoint(body: RewriteTextRequest, request: Request) -> dict[str, Any]:
        """Viết lại đúng đoạn đang bôi đen trên giấy."""
        _validated_chunks(owner_pipeline(current_user(request)), body.source_ids)
        try:
            return await composer_core.rewrite_text(provider_factory(), text=body.text, mode=body.mode, context=body.context,
                                                    custom_instruction=body.custom_instruction)
        except ValueError as exc:
            if str(exc).startswith("NEW_NUMBERS"):
                raise HTTPException(422, "Bản viết lại có con số không có trong đoạn gốc nên đã bị bỏ. Đoạn của bạn giữ nguyên.") from exc
            raise HTTPException(502, "Mô hình không trả về nội dung. Bạn thử lại nhé.") from exc
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            raise HTTPException(503, "Không thể kết nối mô hình AI cục bộ (Ollama). Hãy kiểm tra Ollama đang chạy rồi thử lại.") from exc

    return router
