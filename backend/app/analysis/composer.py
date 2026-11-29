"""Lõi nghiệp vụ Trang `Soạn thảo AI` đa tài liệu vận hành bởi đội 11 Agent thật (OFFICE_PACK).

Quy trình 4 chặng khoa học bám sát đề tài C1SE.27:
1. Orchestrator (`suggest_outline`): đọc tên và tóm lược tài liệu nguồn đã chọn, lập dàn ý 3–6 mục
   và phân công đúng chuyên gia trong đội 11 Agent (`select_agents(..., pack="office")`).
2. RAG Specialist (`_retrieve_section_evidence`): truy xuất riêng theo từng mục (Hybrid BM25 + Vector)
   và phân bổ ngữ cảnh có kiểm soát ngân sách token, tránh nhồi trùng lặp.
3. Chuyên gia chuyên môn (`draft_section` / `rewrite_section`): biên soạn nội dung Markdown tiếng Việt
   theo giọng văn đã chọn, dùng structured JSON + `/no_think` để triệt tiêu chuỗi suy nghĩ rác.
4. Reviewer (hậu kiểm xác định tại máy): xác thực mã trích dẫn (`resolve_citations`), tính phép toán
   (`apply_calc`), phát hiện số liệu/Điều khoản chưa có nguyên văn trong nguồn (`unsupported_numbers`,
   `unsupported_articles`) và gắn nhãn độ tin cậy trung thực (`COMPLETE` / `PARTIAL` / `NO_EVIDENCE`).
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable

from app.analysis.traceability import evidence_for
from app.api.office import AGENT_PERSONAS
from app.core.answer_checks import (
    apply_calc,
    clean as clean_answer_text,
    sanitize_evidence_text,
    unsupported_articles,
    unsupported_identifiers,
    unsupported_numbers,
)
from app.core.citations import resolve_citations
from app.core.config import RuntimeConfig
from app.core.types import RunMetrics, SourceChunk
from app.research.agent_selection import select_agents
from app.research.reviewer import review_answer, reviewer_enabled, revision_note
from app.research.version_answer import answer as version_answer, is_version_compare_question, pick_pair
from app.research.registry import OFFICE_PACK

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_LEADING_NUM_RE = re.compile(
    r"^(?:(?:phần|mục|chương)\s+)?(?:\d+(?:\.\d+)*|[IVXLCDM]+)\s*[.):\-–]\s+",
    re.IGNORECASE,
)
_INLINE_CHUNK_GROUP_RE = re.compile(
    r"\s*[\[(]\s*(?:(?:nguồn|mã\s*đoạn|tham\s*chiếu|trích\s*dẫn)\s*:\s*)?(?:`?src_[A-Za-z0-9_-]{3,}(?:_c\d{1,6})?`?(?:\s*[,;/]\s*)?)+\s*[\])]",
    re.IGNORECASE,
)
_INLINE_CHUNK_TAG_RE = re.compile(r"\s*`?src_[A-Za-z0-9_-]{3,}(?:_c\d{1,6})?`?", re.IGNORECASE)


def _clean_section_title(raw: str) -> str:
    """Loại bỏ tiền tố đánh số lặp (VD: '1. ', 'I. ', 'Mục 2: ') và mã đoạn nếu có khỏi tiêu đề mục."""
    cleaned = _strip_inline_chunk_tags(raw or "")
    for _ in range(2):
        nxt = _LEADING_NUM_RE.sub("", cleaned).strip()
        if not nxt or nxt == cleaned:
            break
        cleaned = nxt
    return cleaned[:160]


def _strip_inline_chunk_tags(text: str) -> str:
    """Xóa sạch mọi biến thể mã đoạn nội bộ (src_..._c0001, danh sách trong ngoặc, backtick) khỏi văn bản hiển thị."""
    out = _INLINE_CHUNK_GROUP_RE.sub("", text or "")
    out = _INLINE_CHUNK_TAG_RE.sub("", out)
    out = re.sub(r"\(\s*(?:(?:nguồn|mã\s*đoạn|tham\s*chiếu)\s*:)?\s*[,;:/\s-]*\)", "", out, flags=re.IGNORECASE)
    out = re.sub(r"\[\s*[,;:/\s-]*\]", "", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    return out.strip()

COMPOSER_SPECIALISTS: tuple[str, ...] = (
    "integrator",
    "analyst",
    "software",
    "business",
    "marketing",
    "hr",
    "finance",
    "education",
)

COMPOSER_TONES: dict[str, dict[str, str]] = {
    "formal": {
        "id": "formal",
        "label": "Trang trọng",
        "description": "Văn phong hành chính, chuẩn mực, rõ căn cứ — phù hợp trình lãnh đạo, đối tác, hội đồng.",
        "instruction": "Viết bằng văn phong trang trọng, hành chính, khách quan, mạch lạc, rõ căn cứ.",
    },
    "concise": {
        "id": "concise",
        "label": "Súc tích",
        "description": "Gọn gàng, ưu tiên gạch đầu dòng và kết luận trước — phù hợp đọc nhanh, email, thông báo.",
        "instruction": "Viết cực kỳ súc tích, đi thẳng vào trọng tâm, ưu tiên gạch đầu dòng ngắn gọn và nổi bật số liệu chính.",
    },
    "technical": {
        "id": "technical",
        "label": "Chuyên sâu",
        "description": "Phân tích kỹ thuật/nghiệp vụ chi tiết, giữ đầy đủ điều khoản, thông số và bảng đối chiếu.",
        "instruction": "Viết chuyên sâu, phân tích đầy đủ cơ chế, điều khoản, thông số kỹ thuật/tài chính và đối chiếu cụ thể.",
    },
}

COMPOSER_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "briefing",
        "name": "Tổng hợp đa tài liệu",
        "short_desc": "Gộp thông tin từ nhiều tài liệu thành 1 bản tóm tắt đầy đủ có trích dẫn.",
        "docx_kind": "bao_cao",
        "default_title": "Bản tổng hợp nội dung đa tài liệu",
        "sections": [
            {"title": "Bối cảnh & phạm vi tài liệu", "guidance": "Tóm tắt mục tiêu, đối tượng áp dụng và danh sách các tài liệu nguồn chính."},
            {"title": "Các nội dung & quy định trọng tâm", "guidance": "Tổng hợp có hệ thống các điểm cốt lõi từ tất cả tài liệu đã chọn."},
            {"title": "Số liệu, hạn mức & mốc thời gian quan trọng", "guidance": "Liệt kê đầy đủ con số, tỷ lệ, thời hạn, mức phí/thưởng (lập bảng nếu phù hợp)."},
            {"title": "Điểm cần lưu ý & khuyến nghị", "guidance": "Nêu rõ các điều kiện ngoại lệ, rủi ro hoặc điểm cần kiểm tra thêm."},
        ],
    },
    {
        "id": "announcement",
        "name": "Thông báo / Email / Công văn",
        "short_desc": "Soạn văn bản truyền đạt chính sách, quy định hoặc hướng dẫn cho tập thể.",
        "docx_kind": "thong_bao",
        "default_title": "Thông báo triển khai nội dung theo tài liệu",
        "sections": [
            {"title": "Mục đích & đối tượng áp dụng", "guidance": "Nêu ngắn gọn lý do ban hành, căn cứ văn bản và nhóm đối tượng chịu tác động."},
            {"title": "Nội dung chính & quy định cần nắm", "guidance": "Trình bày rõ ràng các quy định, thay đổi hoặc yêu cầu cốt lõi dễ đọc."},
            {"title": "Thời hạn & hướng dẫn thực hiện", "guidance": "Nêu cụ thể các bước thực hiện, mốc thời gian, biểu mẫu hoặc đầu mối nộp hồ sơ."},
            {"title": "Liên hệ giải đáp & lưu ý", "guidance": "Ghi nhận đầu mối phụ trách, chế tài (nếu có) và các lưu ý quan trọng."},
        ],
    },
    {
        "id": "comparison",
        "name": "So sánh & Đánh giá phương án",
        "short_desc": "Đối chiếu nhiều phương án, báo giá hoặc phiên bản tài liệu bằng bảng rõ ràng.",
        "docx_kind": "bao_cao",
        "default_title": "Báo cáo so sánh & đánh giá phương án",
        "sections": [
            {"title": "Mục tiêu & tiêu chí so sánh", "guidance": "Xác định các phương án/tài liệu được đối chiếu và bộ tiêu chí đánh giá chính."},
            {"title": "Bảng đối chiếu tổng hợp", "guidance": "Lập bảng Markdown so sánh trực tiếp theo từng tiêu chí, giữ nguyên số liệu gốc."},
            {"title": "Phân tích ưu điểm & hạn chế từng phương án", "guidance": "Đánh giá công bằng điểm mạnh, điểm yếu và rủi ro của từng lựa chọn."},
            {"title": "Khuyến nghị lựa chọn", "guidance": "Đưa ra đề xuất phương án phù hợp nhất dựa trên dữ liệu đã phân tích."},
        ],
    },
    {
        "id": "plan",
        "name": "Kế hoạch triển khai / Đề cương",
        "short_desc": "Lập lộ trình thực hiện, phân công đầu việc, nguồn lực và kiểm soát rủi ro.",
        "docx_kind": "bao_cao",
        "default_title": "Kế hoạch triển khai thực hiện",
        "sections": [
            {"title": "Mục tiêu & kết quả đầu ra", "guidance": "Làm rõ mục tiêu cần đạt, chỉ tiêu đo lường và phạm vi công việc theo tài liệu."},
            {"title": "Các giai đoạn & hạng mục công việc", "guidance": "Chia rõ tiến độ theo từng giai đoạn, đầu việc cụ thể và mốc hoàn thành."},
            {"title": "Phân công trách nhiệm & nguồn lực", "guidance": "Nêu rõ vai trò, đơn vị/nhân sự phụ trách, ngân sách hoặc hạ tầng cần thiết."},
            {"title": "Rủi ro & biện pháp kiểm soát", "guidance": "Chỉ ra các trở ngại tiềm ẩn và phương án xử lý/phòng ngừa."},
        ],
    },
    {
        "id": "report",
        "name": "Báo cáo tổng hợp / Tờ trình",
        "short_desc": "Soạn báo cáo quản trị hoặc tờ trình đề xuất chuẩn mực để trình phê duyệt.",
        "docx_kind": "to_trinh",
        "default_title": "Báo cáo tổng hợp & Tờ trình đề xuất",
        "sections": [
            {"title": "Tóm tắt điều hành", "guidance": "Khái quát toàn bộ bức tranh, kết luận chính và nội dung xin phê duyệt trong 4–6 dòng."},
            {"title": "Hiện trạng & số liệu thực tế", "guidance": "Tổng hợp số liệu đo đạc, kết quả đạt được và diễn biến nổi bật từ các tài liệu nguồn."},
            {"title": "Vấn đề tồn đọng & nguyên nhân", "guidance": "Phân tích rõ các điểm nghẽn, chênh lệch hoặc hạn chế đang gặp phải."},
            {"title": "Đề xuất & kiến nghị phê duyệt", "guidance": "Trình bày cụ thể các kiến nghị, nguồn lực cần cấp và bước tiếp theo sau khi duyệt."},
        ],
    },
    {
        "id": "compliance",
        "name": "Biên bản rà soát tuân thủ",
        "short_desc": "Đối chiếu thực tế với quy chế, hợp đồng hoặc tiêu chuẩn để phát hiện thiếu sót.",
        "docx_kind": "bien_ban",
        "default_title": "Biên bản rà soát tuân thủ tài liệu",
        "sections": [
            {"title": "Phạm vi & căn cứ đối chiếu", "guidance": "Liệt kê các văn bản quy định/tiêu chuẩn làm chuẩn và đối tượng được rà soát."},
            {"title": "Các hạng mục đạt yêu cầu", "guidance": "Ghi nhận những nội dung đã tuân thủ đầy đủ kèm trích dẫn điều khoản."},
            {"title": "Điểm thiếu, sai lệch hoặc rủi ro tuân thủ", "guidance": "Chỉ rõ từng hạng mục chưa đáp ứng, mâu thuẫn hoặc thiếu chứng từ căn cứ."},
            {"title": "Hành động khắc phục & thời hạn đề xuất", "guidance": "Đề xuất biện pháp chỉnh sửa, đơn vị chịu trách nhiệm và mức ưu tiên."},
        ],
    },
    {
        "id": "custom",
        "name": "Dàn ý tự do",
        "short_desc": "Tự định nghĩa các mục theo nhu cầu riêng, hệ thống tự phân công 11 Agent viết.",
        "docx_kind": "bao_cao",
        "default_title": "Văn bản tổng hợp theo yêu cầu",
        "sections": [
            {"title": "Tổng quan vấn đề", "guidance": "Trình bày bối cảnh và các thông tin cốt lõi liên quan đến yêu cầu."},
            {"title": "Phân tích chi tiết", "guidance": "Phân tích sâu các nội dung chính dựa trên tài liệu nguồn."},
            {"title": "Kết luận & hành động tiếp theo", "guidance": "Tóm tắt các điểm chốt và đề xuất bước triển khai tiếp theo."},
        ],
    },
]

_TEMPLATES_BY_ID: dict[str, dict[str, Any]] = {t["id"]: t for t in COMPOSER_TEMPLATES}

_OUTLINE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "guidance": {"type": "string"},
                },
                "required": ["title", "guidance"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "sections"],
    "additionalProperties": False,
}

_SECTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "content": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
        "missing_info": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["content", "citations", "missing_info"],
    "additionalProperties": False,
}


def get_template(template_id: str) -> dict[str, Any]:
    return _TEMPLATES_BY_ID.get(template_id, _TEMPLATES_BY_ID["briefing"])


def get_tone(tone_id: str) -> dict[str, str]:
    return COMPOSER_TONES.get(tone_id, COMPOSER_TONES["formal"])


def agent_metadata(agent_id: str) -> dict[str, str]:
    key = agent_id if agent_id in AGENT_PERSONAS else "integrator"
    if key == "general":
        key = "integrator"
    persona = AGENT_PERSONAS.get(key, AGENT_PERSONAS["integrator"])
    return {
        "agent_id": key,
        "agent_name": persona["name"],
        "agent_title_vi": persona["title_vi"],
        "agent_focus": persona["focus"],
    }


def assign_composer_agent(
    section_title: str,
    guidance: str,
    *,
    requested_agent: str | None = None,
    embed: Callable[[str], tuple[float, ...]] | None = None,
) -> dict[str, str]:
    """Gán đúng chuyên gia trong đội 11 Agent (`OFFICE_PACK`) cho từng mục văn bản."""
    req = (requested_agent or "").strip().lower()
    if req and req != "auto" and req in COMPOSER_SPECIALISTS:
        return agent_metadata(req)

    query = f"{section_title}. {guidance}".strip()
    if not query:
        return agent_metadata("integrator")
    try:
        selection = select_agents(query, embed=embed, pack=OFFICE_PACK)
        primary = str(selection.get("primary") or "general")
    except Exception:
        primary = "general"
    mapped = "integrator" if primary == "general" else primary
    return agent_metadata(mapped)


def _strip_think(raw: str) -> str:
    text = _THINK_RE.sub("", raw or "").strip()
    return _CODE_FENCE_RE.sub("", text).strip()


def _parse_json_object(raw: str) -> dict[str, Any] | None:
    cleaned = _strip_think(raw)
    if not cleaned:
        return None
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(cleaned[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


def _tokens_of(res: Any) -> int:
    usage = getattr(res, "usage", None)
    return int(getattr(usage, "total_tokens", 0) or 0)


async def _generate_json(
    provider: Any,
    *,
    system: str,
    user: str,
    schema: dict[str, Any],
    max_tokens: int,
) -> tuple[dict[str, Any] | None, str, int, int]:
    started = time.perf_counter()
    sys_prompt = f"{system.strip()}\nChỉ trả về duy nhất một đối tượng JSON hợp lệ bằng tiếng Việt, không kèm giải thích ngoài JSON.\n/no_think"
    if hasattr(provider, "generate_structured"):
        res = await provider.generate_structured(
            system=sys_prompt,
            user=user,
            response_schema=schema,
            max_output_tokens=max_tokens,
        )
    else:
        res = await provider.generate(system=sys_prompt, user=user)
    latency_ms = round((time.perf_counter() - started) * 1000)
    raw_text = str(getattr(res, "text", "") or "")
    return _parse_json_object(raw_text), _strip_think(raw_text), latency_ms, _tokens_of(res)


def _build_corpus_preview(chunks: list[SourceChunk], max_chars: int = 3600) -> str:
    by_source: dict[str, list[SourceChunk]] = {}
    for ch in chunks:
        by_source.setdefault(ch.source_id, []).append(ch)
    parts: list[str] = []
    used = 0
    for sid, items in by_source.items():
        items.sort(key=lambda c: c.index)
        first = items[0]
        excerpt = sanitize_evidence_text(" ".join(c.text for c in items[:2]))[:650].strip()
        block = f"- Tài liệu: {first.source_name} ({len(items)} đoạn)\n  Trích đoạn mở đầu: {excerpt}"
        if used + len(block) > max_chars and parts:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


async def suggest_outline(
    provider: Any,
    *,
    template_id: str,
    instruction: str,
    chunks: list[SourceChunk],
    embed: Callable[[str], tuple[float, ...]] | None = None,
) -> dict[str, Any]:
    """Orchestrator gợi ý tiêu đề + dàn ý 3–6 mục bám đúng tài liệu nguồn và phân công chuyên gia 11 Agent."""
    template = get_template(template_id)
    preview = _build_corpus_preview(chunks)
    default_sections_text = "\n".join(
        f"  {i + 1}. {s['title']} — {s['guidance']}" for i, s in enumerate(template["sections"])
    )

    system = (
        "Bạn là Orchestrator (Điều phối trưởng) của hệ thống OrchestrIQ Studio. "
        "Nhiệm vụ: lập tiêu đề văn bản và dàn ý gồm 3 đến 5 mục cụ thể bằng tiếng Việt chuẩn mực "
        "để biên soạn văn bản dựa đúng trên các tài liệu nguồn người dùng đã chọn. "
        "Không bịa tên tài liệu hoặc chủ đề hoàn toàn không có trong danh sách tài liệu."
    )
    user = (
        f"Loại văn bản mẫu: {template['name']} ({template['short_desc']})\n"
        f"Khung gợi ý của mẫu:\n{default_sections_text}\n\n"
        f"Yêu cầu trọng tâm của người dùng: {instruction.strip() or '(Không có yêu cầu thêm — bám sát khung mẫu và nội dung các tài liệu nguồn)'}\n\n"
        f"Tóm lược các tài liệu nguồn đã chọn:\n{preview}\n\n"
        "Hãy trả về JSON gồm `title` (tiêu đề văn bản cụ thể, tiếng Việt) và `sections` "
        "(mảng 3–5 phần tử, mỗi phần tử có `title` ngắn gọn và `guidance` mô tả nội dung cần viết trong 1–2 câu)."
    )

    parsed, _raw, latency_ms, tokens = await _generate_json(
        provider,
        system=system,
        user=user,
        schema=_OUTLINE_SCHEMA,
        max_tokens=700,
    )

    title = ""
    raw_sections: list[dict[str, str]] = []
    if isinstance(parsed, dict):
        if isinstance(parsed.get("title"), str) and parsed["title"].strip():
            title = parsed["title"].strip()[:200]
        if isinstance(parsed.get("sections"), list):
            for item in parsed["sections"][:8]:
                if isinstance(item, dict):
                    st = _clean_section_title(str(item.get("title") or ""))
                    sg = str(item.get("guidance") or "").strip()
                    if st:
                        raw_sections.append({"title": st, "guidance": sg[:500]})

    if not raw_sections:
        raw_sections = [{"title": s["title"], "guidance": s["guidance"]} for s in template["sections"]]
    if not title:
        title = (instruction.strip()[:120] if instruction.strip() else template["default_title"])

    sections_out: list[dict[str, Any]] = []
    for idx, sec in enumerate(raw_sections, start=1):
        meta = assign_composer_agent(sec["title"], sec["guidance"], embed=embed)
        sections_out.append({
            "id": f"sec_{idx}",
            "title": sec["title"],
            "guidance": sec["guidance"],
            "agent_id": meta["agent_id"],
            "agent_name": meta["agent_name"],
            "agent_title_vi": meta["agent_title_vi"],
        })

    return {
        "title": title,
        "template_id": template["id"],
        "docx_kind": template["docx_kind"],
        "sections": sections_out,
        "latency_ms": latency_ms,
        "total_tokens": tokens,
    }


def _retrieve_section_evidence(
    pipeline: Any,
    *,
    query: str,
    all_chunks: list[SourceChunk],
    source_ids: list[str],
    top_k: int = 6,
) -> list[SourceChunk]:
    """RAG Specialist: truy xuất Hybrid (BM25 + Vector) riêng cho từng mục và bảo đảm bao phủ đủ tài liệu nguồn đã chọn."""
    min_score = RuntimeConfig.from_env().retrieval_min_score
    effective_k = max(top_k, min(12, len(source_ids) * 2)) if len(source_ids) >= 2 else top_k
    selected = evidence_for(
        pipeline,
        query,
        all_chunks,
        top_k=effective_k,
        min_score=min_score,
        source_ids=source_ids,
    )

    by_id: dict[str, SourceChunk] = {}
    ordered: list[SourceChunk] = []
    for ch in selected:
        if ch.chunk_id not in by_id:
            by_id[ch.chunk_id] = ch
            ordered.append(ch)

    # Bảo đảm phân bổ ngữ cảnh đa tài liệu (Overlap-Aware Context Allocation):
    # Khi người dùng chủ động chọn 2..8 tài liệu (VD: 3 báo giá NCC, 4 file báo cáo học kỳ),
    # không để tài liệu nào bị lọt khỏi ngữ cảnh truy xuất.
    covered_sources = {c.source_id for c in ordered}
    missing_sources = [sid for sid in source_ids[:8] if sid not in covered_sources]
    if missing_sources:
        chunks_by_src: dict[str, list[SourceChunk]] = {}
        for ch in all_chunks:
            chunks_by_src.setdefault(ch.source_id, []).append(ch)
        for sid in missing_sources:
            src_chunks = sorted(chunks_by_src.get(sid) or [], key=lambda c: c.index)
            if not src_chunks:
                continue
            per_src = evidence_for(
                pipeline,
                query,
                src_chunks,
                top_k=1,
                min_score=0.0,
                source_ids=[sid],
            )
            chosen = per_src[0] if per_src else src_chunks[0]
            if chosen.chunk_id not in by_id:
                by_id[chosen.chunk_id] = chosen
                ordered.append(chosen)

    if ordered:
        return ordered[: max(effective_k, min(12, len(source_ids) + 4))]

    fallback: list[SourceChunk] = []
    seen_sources: set[str] = set()
    for ch in sorted(all_chunks, key=lambda c: (c.source_id, c.index)):
        if ch.source_id not in seen_sources:
            seen_sources.add(ch.source_id)
            fallback.append(ch)
            if len(fallback) >= min(6, max(top_k, len(source_ids))):
                break
    return fallback


def verified_changes_block(all_chunks: list[SourceChunk], text: str) -> str:
    """Yêu cầu nói về điểm mới/thay đổi giữa hai bản (cặp bản cũ/bản mới trong nguồn đã chọn): danh sách thay đổi do mã tính,
    đưa cho mọi mục làm căn cứ chung để các mục không viết sai hoặc nói ngược nhau (28/11)."""
    if not is_version_compare_question(text, strict=False):
        return ""
    by_src: dict[str, list[SourceChunk]] = {}
    for c in all_chunks:
        by_src.setdefault(c.source_id, []).append(c)
    for chs in by_src.values():
        chs.sort(key=lambda c: c.index)
    docs = [(sid, chs[0].source_name, "\n\n".join(c.text for c in chs)) for sid, chs in by_src.items()]
    pair = pick_pair(docs, text)
    done = version_answer(pair[0], pair[1], by_src) if pair else None
    if done is None:
        return ""
    body = re.sub(r"\s*\[src_[0-9a-f]+_c\d+\]", "", done[0])
    return ("DANH SÁCH THAY ĐỔI ĐÃ KIỂM CHỨNG BẰNG MÃ (căn cứ chính khi nói về khác biệt giữa hai bản; "
            "điều không có trong danh sách là giữ nguyên, không được viết ngược lại):\n" + body)


def _format_evidence_block(chunks: list[SourceChunk], max_chars: int = 9600) -> str:
    blocks: list[str] = []
    used = 0
    for ch in chunks:
        safe_text = sanitize_evidence_text(ch.text)
        block = f"[{ch.chunk_id}] (Tài liệu: {ch.source_name}, đoạn #{ch.index + 1})\n{safe_text}"
        if used + len(block) > max_chars and blocks:
            break
        blocks.append(block)
        used += len(block)
    return "\n\n---\n\n".join(blocks)


def _format_source_refs(citation_ids: list[str], evidence: list[SourceChunk]) -> list[dict[str, Any]]:
    by_id = {c.chunk_id: c for c in evidence}
    refs: list[dict[str, Any]] = []
    for cid in citation_ids:
        ch = by_id.get(cid)
        if ch is None:
            continue
        refs.append({
            "chunk_id": ch.chunk_id,
            "source_id": ch.source_id,
            "source_name": ch.source_name,
            "index": ch.index,
            "excerpt": ch.text[:260].strip(),
        })
    return refs


def _extract_section_payload(parsed: dict[str, Any] | None, fallback_raw: str) -> tuple[str, list[str], list[str]]:
    if isinstance(parsed, dict):
        content = ""
        for key in ("content", "answer", "text", "summary", "body", "reply"):
            val = parsed.get(key)
            if isinstance(val, str) and val.strip():
                content = val.strip()
                break
        raw_cites = parsed.get("citations")
        cites = [str(x).strip() for x in raw_cites] if isinstance(raw_cites, list) else []
        raw_missing = parsed.get("missing_info")
        missing = [str(x).strip() for x in raw_missing if str(x).strip()] if isinstance(raw_missing, list) else []
        if content:
            return content, cites, missing
    return fallback_raw.strip(), [], []


def _strip_duplicate_heading(content: str, section_title: str) -> str:
    """Loại bỏ dòng đầu nếu mô hình lặp lại nguyên tiêu đề mục (VD: '### Tóm tắt điều hành')."""
    lines = (content or "").splitlines()
    if not lines:
        return content
    first = re.sub(r"^[#*\s\d.)–—-]+|[*:\s]+$", "", lines[0]).strip().casefold()
    target = re.sub(r"^[#*\s\d.)–—-]+|[*:\s]+$", "", section_title or "").strip().casefold()
    if first and target and first == target:
        return "\n".join(lines[1:]).lstrip()
    return content


def _review_section(
    *,
    section_title: str = "",
    content: str,
    raw_citations: list[str],
    missing_info: list[str],
    evidence: list[SourceChunk],
    extra_text: str = "",
) -> dict[str, Any]:
    """Lớp Reviewer tại máy (xác định): kiểm chứng mã trích dẫn, số liệu, số Điều và phân loại trạng thái trung thực."""
    cleaned = _strip_duplicate_heading(clean_answer_text(apply_calc(content)), section_title)
    evidence_text = "\n\n".join([*(c.text for c in evidence), extra_text])

    valid_cites, invalid_cites = resolve_citations(
        raw_citations,
        evidence,
        cleaned,
        allow_grounded_fallback=True,
    )
    cleaned = _strip_inline_chunk_tags(cleaned)
    bad_nums = unsupported_numbers(cleaned, evidence_text)
    bad_ids = unsupported_identifiers(cleaned, evidence_text)
    bad_arts = unsupported_articles(cleaned, evidence_text)

    warnings: list[str] = []
    if bad_nums:
        warnings.append(
            f"Con số cần đối chiếu lại với bản gốc: {', '.join(bad_nums[:6])}."
        )
    if bad_arts:
        warnings.append(
            f"Số Điều cần đối chiếu lại với bản gốc: {', '.join(f'Điều {a}' for a in bad_arts[:5])}."
        )
    if bad_ids:
        warnings.append(f"Không có trong tài liệu (có thể do mô hình tự đặt): {', '.join(bad_ids[:5])}.")
    if invalid_cites:
        warnings.append(f"Đã tự động loại bỏ {len(invalid_cites)} mã trích dẫn không hợp lệ.")

    if not evidence or not valid_cites:
        status = "NO_EVIDENCE"
    elif missing_info or bad_nums or bad_arts or bad_ids:
        status = "PARTIAL"
    else:
        status = "COMPLETE"

    cleaned_missing = [m for m in (_strip_inline_chunk_tags(x) for x in missing_info) if m]

    return {
        "content": cleaned,
        "status": status,
        "citations": valid_cites,
        "sources": _format_source_refs(valid_cites, evidence),
        "missing_info": cleaned_missing[:6],
        "warnings": warnings,
        "unsupported_numbers": bad_nums[:8],
        "unsupported_articles": bad_arts[:6],
        "evidence_chunks": len(evidence),
    }


async def _llm_review(provider: Any, system: str, user: str, reviewed: dict[str, Any], raw_cites: list[str],
                      section_title: str, evidence: list[SourceChunk], verified: str) -> tuple[dict[str, Any], int]:
    """28/11: "Đủ căn cứ" chỉ khi Reviewer (mô hình) đối chiếu từng ý với tài liệu. Ý không thấy → viết lại một lần;
    còn sót thì ghi rõ và hạ xuống "Một phần"."""
    if reviewed["status"] == "NO_EVIDENCE" or not reviewer_enabled(complex_request=True):
        return reviewed, 0
    evidence_text = "\n\n".join([*([verified] if verified else []), *(c.text for c in evidence)])
    metrics = RunMetrics()
    tokens = 0
    review = await review_answer(provider, reviewed["content"], evidence_text, metrics)
    if review["status"] == "ok" and review["unsupported"]:
        fix_parsed, fix_raw, _ms, fix_tokens = await _generate_json(
            provider, system=system,
            user=f"{user}\n\nBẢN NHÁP TRƯỚC:\n{reviewed['content']}\n\n{revision_note(review['unsupported'])}",
            schema=_SECTION_SCHEMA, max_tokens=1100)
        tokens += fix_tokens
        content, cites, missing = _extract_section_payload(fix_parsed, fix_raw)
        if content.strip():
            reviewed = _review_section(section_title=section_title, content=content, raw_citations=cites or raw_cites,
                                       missing_info=missing, evidence=evidence, extra_text=verified)
            review = await review_answer(provider, reviewed["content"], evidence_text, metrics)
    tokens += int(metrics.input_tokens + metrics.output_tokens)
    if review["status"] == "skipped":
        return reviewed, tokens
    if review["status"] != "ok":
        reviewed["warnings"].append("Reviewer chưa đối chiếu được mục này; hãy tự kiểm tra với nguồn.")
    elif review["unsupported"]:
        reviewed["warnings"].append("Reviewer chưa thấy trong tài liệu: " + "; ".join(f"“{c}”" for c in review["unsupported"][:5]))
    else:
        return reviewed, tokens
    if reviewed["status"] == "COMPLETE":
        reviewed["status"] = "PARTIAL"
    return reviewed, tokens


async def draft_section(
    provider: Any,
    pipeline: Any,
    *,
    doc_title: str,
    template_id: str,
    tone_id: str,
    instruction: str,
    section_id: str,
    section_title: str,
    section_guidance: str,
    requested_agent: str | None,
    all_chunks: list[SourceChunk],
    source_ids: list[str],
    previous_summaries: list[str] | None = None,
    embed: Callable[[str], tuple[float, ...]] | None = None,
) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Biên soạn hoàn chỉnh 1 mục bởi đúng chuyên gia trong đội 11 Agent + Reviewer kiểm chứng bằng chứng."""
    started = time.perf_counter()
    template = get_template(template_id)
    tone = get_tone(tone_id)
    agent = assign_composer_agent(section_title, section_guidance, requested_agent=requested_agent, embed=embed)

    query = f"{section_title}. {section_guidance}. {instruction}".strip()
    evidence = _retrieve_section_evidence(
        pipeline,
        query=query,
        all_chunks=all_chunks,
        source_ids=source_ids,
        top_k=6,
    )

    if not evidence:
        return (
            {
                "section_id": section_id,
                "title": section_title,
                "guidance": section_guidance,
                **agent,
                "content": "Chưa tìm thấy đoạn căn cứ phù hợp trong các tài liệu đã chọn cho mục này. Bạn có thể bổ sung thêm tài liệu nguồn hoặc tự nhập nội dung trực tiếp.",
                "status": "NO_EVIDENCE",
                "citations": [],
                "sources": [],
                "missing_info": ["Không có đoạn tài liệu phù hợp trong phạm vi nguồn đã chọn."],
                "warnings": [],
                "unsupported_numbers": [],
                "unsupported_articles": [],
                "evidence_chunks": 0,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "total_tokens": 0,
            },
            [],
        )

    evidence_block = _format_evidence_block(evidence)
    verified = verified_changes_block(all_chunks, f"{instruction} {section_title} {section_guidance}")
    if verified:
        evidence_block = f"{verified}\n\n{evidence_block}"
    prev_ctx = ""
    if previous_summaries:
        prev_ctx = "\nCác mục đã viết trước đó (tránh lặp lại y nguyên):\n" + "\n".join(
            f"- {s}" for s in previous_summaries[-4:]
        )

    system = (
        f"Bạn là {agent['agent_name']} ({agent['agent_title_vi']}) thuộc đội 11 Agent của OrchestrIQ Studio.\n"
        f"Chuyên môn cốt lõi: {agent['agent_focus']}.\n"
        f"Phong cách biên soạn: {tone['instruction']}\n"
        "QUY TẮC TRUNG THỰC KHOA HỌC BẮT BUỘC:\n"
        "1. Chỉ viết dựa trên các đoạn tài liệu gốc được cung cấp dưới đây. TUYỆT ĐỐI KHÔNG tự bịa số liệu, ngày tháng, tên điều khoản hay tên người.\n"
        "2. Nếu yêu cầu của mục có phần tài liệu không đề cập, hãy ghi rõ phần thiếu đó vào mảng `missing_info`, KHÔNG bịa để lấp chỗ trống.\n"
        "3. Mọi đoạn tài liệu bạn sử dụng phải được liệt kê đúng mã đoạn (ví dụ `src_..._c0001`) trong mảng `citations`.\n"
        "4. Trường `content` viết bằng Markdown tiếng Việt sạch, tự nhiên (không lặp lại tiêu đề mục bằng `#`, không chèn mã `src_..._c0001` thô vào giữa câu, có thể dùng gạch đầu dòng hoặc bảng Markdown khi so sánh/liệt kê số liệu)."
    )
    user = (
        f"Văn bản đang soạn: {doc_title} (Mẫu: {template['name']})\n"
        f"Yêu cầu chung: {instruction.strip() or 'Tổng hợp đầy đủ, chính xác và có căn cứ.'}\n"
        f"Mục cần viết: {section_title}\n"
        f"Hướng dẫn chi tiết cho mục này: {section_guidance or 'Trình bày rõ ràng theo đúng nội dung tài liệu nguồn.'}"
        f"{prev_ctx}\n\n"
        f"CÁC ĐOẠN TÀI LIỆU NGUỒN ĐÃ TRUY XUẤT:\n{evidence_block}\n\n"
        "Trả về JSON với các trường: `content` (Markdown tiếng Việt), `citations` (danh sách mã đoạn đã dùng), "
        "`missing_info` (danh sách thông tin còn thiếu trong tài liệu, để mảng rỗng [] nếu đã đủ)."
    )

    parsed, fallback_raw, _llm_ms, tokens = await _generate_json(
        provider,
        system=system,
        user=user,
        schema=_SECTION_SCHEMA,
        max_tokens=1100,
    )
    raw_content, raw_cites, missing_info = _extract_section_payload(parsed, fallback_raw)
    reviewed = _review_section(
        section_title=section_title,
        content=raw_content,
        raw_citations=raw_cites,
        missing_info=missing_info,
        evidence=evidence,
        extra_text=verified,
    )
    reviewed, extra_tokens = await _llm_review(provider, system, user, reviewed, raw_cites, section_title, evidence, verified)
    tokens += extra_tokens

    return (
        {
            "section_id": section_id,
            "title": section_title,
            "guidance": section_guidance,
            **agent,
            **reviewed,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "total_tokens": tokens,
        },
        evidence,
    )


_REWRITE_PROMPTS: dict[str, str] = {
    "shorten": "Rút gọn nội dung xuống còn khoảng 50% độ dài, cực kỳ súc tích nhưng BẮT BUỘC giữ nguyên toàn bộ số liệu, mốc thời gian và điều khoản quan trọng có trong tài liệu gốc.",
    "expand": "Mở rộng và phân tích chi tiết hơn dựa trên các đoạn tài liệu gốc cung cấp, bổ sung đầy đủ chi tiết, điều kiện và số liệu có thật trong nguồn.",
    "table": "Chuyển đổi toàn bộ nội dung của mục này thành bảng Markdown rõ cột, rõ hàng, dễ đối chiếu (kèm 1–2 câu nhận xét ngắn bên dưới nếu cần), giữ nguyên 100% số liệu gốc.",
    "custom": "Chỉnh sửa nội dung mục theo đúng yêu cầu cụ thể của người dùng, vẫn giữ tuyệt đối trung thực theo tài liệu gốc.",
}


async def rewrite_section(
    provider: Any,
    pipeline: Any,
    *,
    doc_title: str,
    section_id: str,
    section_title: str,
    current_content: str,
    mode: str,
    custom_instruction: str,
    tone_id: str,
    requested_agent: str | None,
    all_chunks: list[SourceChunk],
    source_ids: list[str],
    embed: Callable[[str], tuple[float, ...]] | None = None,
) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Viết lại riêng 1 mục (shorten / expand / table / custom) không làm ảnh hưởng các mục khác."""
    started = time.perf_counter()
    tone = get_tone(tone_id)
    agent = assign_composer_agent(section_title, current_content[:240], requested_agent=requested_agent, embed=embed)
    top_k = 8 if mode == "expand" else 6
    query = f"{section_title}. {custom_instruction}. {current_content[:300]}".strip()
    evidence = _retrieve_section_evidence(
        pipeline,
        query=query,
        all_chunks=all_chunks,
        source_ids=source_ids,
        top_k=top_k,
    )

    mode_rule = _REWRITE_PROMPTS.get(mode, _REWRITE_PROMPTS["custom"])
    evidence_block = _format_evidence_block(evidence) if evidence else "(Không có đoạn nguồn bổ sung)"

    system = (
        f"Bạn là {agent['agent_name']} ({agent['agent_title_vi']}) thuộc đội 11 Agent của OrchestrIQ Studio.\n"
        f"Phong cách: {tone['instruction']}\n"
        f"Yêu cầu biên tập: {mode_rule}\n"
        "TUYỆT ĐỐI KHÔNG tự thêm số liệu hay điều khoản không có trong tài liệu gốc. "
        "Liệt kê đầy đủ mã đoạn đã dùng trong `citations` và các thông tin còn thiếu trong `missing_info`."
    )
    user = (
        f"Văn bản: {doc_title}\n"
        f"Mục cần chỉnh sửa: {section_title}\n"
        f"Chỉ dẫn bổ sung của người dùng: {custom_instruction.strip() or '(Theo chế độ biên tập đã chọn)'}\n\n"
        f"NỘI DUNG HIỆN TẠI CỦA MỤC:\n{current_content}\n\n"
        f"TÀI LIỆU NGUỒN ĐỐI CHIẾU:\n{evidence_block}\n\n"
        "Trả về JSON với các trường: `content`, `citations`, `missing_info`."
    )

    parsed, fallback_raw, _llm_ms, tokens = await _generate_json(
        provider,
        system=system,
        user=user,
        schema=_SECTION_SCHEMA,
        max_tokens=1100,
    )
    raw_content, raw_cites, missing_info = _extract_section_payload(parsed, fallback_raw)
    reviewed = _review_section(
        section_title=section_title,
        content=raw_content,
        raw_citations=raw_cites,
        missing_info=missing_info,
        evidence=evidence,
    )

    return (
        {
            "section_id": section_id,
            "title": section_title,
            **agent,
            **reviewed,
            "mode": mode,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "total_tokens": tokens,
        },
        evidence,
    )


__all__ = [
    "COMPOSER_SPECIALISTS",
    "COMPOSER_TEMPLATES",
    "COMPOSER_TONES",
    "agent_metadata",
    "assign_composer_agent",
    "draft_section",
    "get_template",
    "get_tone",
    "rewrite_section",
    "suggest_outline",
]
