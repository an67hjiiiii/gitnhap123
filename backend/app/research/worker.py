from __future__ import annotations
import re
from app.core.citations import resolve_citations, validate_citations
from app.core.structured_output import is_placeholder_answer, parse_answer_json
from app.core.types import Task, TaskResult, SourceChunk, RunMetrics
from app.research.registry import profile
from app.core.answer_checks import (
    IMG_MARK,
    apply_calc_with_values,
    check_equation_consistency,
    clean,
    detect_degeneration,
    detect_unanchored_entities,
    fmt,
    is_creative_or_advisory_task,
    is_task_topic_unanchored,
    run_safe_calc_script,
)
from app.research.vanilla import REPLY_LANGUAGE_HINT

_PAL_TRIGGER_RE = re.compile(
    r"\b(?:tính|quy đổi|định lượng|khẩu phần|kiểm toán|typo|chứng minh|truy vết|mô phỏng|"
    r"availability|downtime|utilization|mtbf|mttr|deadline|round-robin|"
    r"ngân sách|chiết khấu|roas|biên lợi nhuận|dự phóng|chi phí|tổng tiền|lợi nhuận|đơn giá|công tác phí|đêm|ngày phép|"
    r"countv\d*|điểm|tổng|phần trăm|calculate|compute|trace|simulate|audit|verify)\b",
    re.I,
)


def _format_json_answer_to_markdown(ans: str) -> str:
    """Chuyển cấu trúc JSON/mảng thô vô tình nằm trong trường `answer` thành Markdown dễ đọc cho người dùng."""
    s = (ans or "").strip()
    if not (s.startswith("{") or s.startswith("[")):
        return ans
    import json
    try:
        data = json.loads(s)
    except Exception:
        return ans

    def _render(obj, indent: int = 0) -> list[str]:
        pad = "  " * indent
        lines: list[str] = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, (dict, list)):
                    lines.append(f"{pad}- **{k}**:")
                    lines.extend(_render(v, indent + 1))
                else:
                    lines.append(f"{pad}- **{k}**: {v}")
        elif isinstance(obj, list):
            for idx, item in enumerate(obj, 1):
                if isinstance(item, dict):
                    first = True
                    for k, v in item.items():
                        prefix = f"{pad}{idx}. " if first else f"{pad}   - "
                        first = False
                        if isinstance(v, (dict, list)):
                            lines.append(f"{prefix}**{k}**:")
                            lines.extend(_render(v, indent + 2))
                        else:
                            lines.append(f"{prefix}**{k}**: {v}")
                elif isinstance(item, list):
                    lines.extend(_render(item, indent))
                else:
                    lines.append(f"{pad}- {item}")
        return lines

    rendered = _render(data)
    return "\n".join(rendered) if rendered else ans


def _needs_pal_verification(task_goal: str, user_request: str | None) -> bool:
    txt = f"{task_goal}\n{user_request or ''}"
    nums = re.findall(r"\d+(?:[.,]\d+)?", txt)
    return len(nums) >= 2 and bool(_PAL_TRIGGER_RE.search(txt))


def _extra_ollama_kwargs(provider, *, include_reasoning: bool = False, repeat_penalty: float | None = None) -> dict:
    import inspect
    inner = getattr(provider, "_inner", provider)
    fn = getattr(inner, "generate_grounded", None)
    if not callable(fn):
        return {}
    try:
        sig = inspect.signature(fn)
    except Exception:
        return {}
    out: dict = {}
    if include_reasoning and "include_reasoning" in sig.parameters:
        out["include_reasoning"] = True
    if repeat_penalty is not None and "repeat_penalty" in sig.parameters:
        out["repeat_penalty"] = repeat_penalty
    return out


async def _run_pal_verification(provider, task_goal: str, user_request: str | None, evidence_text: str, metrics: RunMetrics) -> tuple[str, set[str]]:
    """Chạy 1 bước Program-Aided (PAL) an toàn trên sandbox AST cho các bài toán đa bước / kiểm toán / mô phỏng."""
    structured = getattr(provider, "generate_structured", None)
    if not callable(structured) or not getattr(provider, "supports_per_call_output_tokens", False):
        return "", set()
    schema = {
        "type": "object",
        "properties": {"code": {"type": "string"}},
        "required": ["code"],
        "additionalProperties": False,
    }
    sys_p = (
        "PAL_MATH_VERIFIER. Write short, pure Python math/simulation assignments using facts and numbers from [USER_REQUEST] and [EVIDENCE]. "
        "Allowed ONLY: variable assignments, arithmetic (+ - * / // ** %), lists/dicts, for/if, abs/round/min/max/sum/pow/sqrt. "
        "NO imports, NO functions def, NO print. If auditing claims/slides, compute the exact true values for comparison. "
        'Return JSON {"code": "<3-18 lines of Python>"}.'
    )
    usr_p = (
        f"[USER_REQUEST]{(user_request or task_goal)[:1500]}[/USER_REQUEST]\n"
        f"[TASK]{task_goal}[/TASK]\n"
        f"[EVIDENCE]{evidence_text[:3500]}[/EVIDENCE]"
    )
    try:
        import inspect
        inner = getattr(provider, "_inner", provider)
        sig = inspect.signature(getattr(inner, "generate_structured", structured))
        kw = {"repeat_penalty": 1.15} if "repeat_penalty" in sig.parameters else {}
        res = await structured(system=sys_p, user=usr_p, response_schema=schema, max_output_tokens=420, **kw)
        metrics.add_usage(res.usage)
        code = str(_extract_json(res.text).get("code") or "").strip()
        if not code:
            return "", set()
        env, errs = run_safe_calc_script(code)
        if not env:
            return "", set()
        lines: list[str] = []
        known: set[str] = set()
        for k, v in list(env.items())[:18]:
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                lines.append(f"- {k} = {fmt(float(v))} (raw: {round(float(v), 6)})")
                known.add(fmt(float(v)).replace(".", "").replace(",", "."))
                known.add(str(round(float(v), 6)))
                known.add(str(round(float(v), 4)))
                known.add(str(round(float(v), 2)))
            elif isinstance(v, (list, tuple, str)) and len(str(v)) <= 80:
                lines.append(f"- {k} = {v}")
        if not lines:
            return "", set()
        block = (
            "\n\n[KẾT QUẢ TÍNH TOÁN & MÔ PHỎNG ĐÃ XÁC THỰC BẰNG MÁY TÍNH — DÙNG ĐÚNG CÁC SỐ NÀY, KHÔNG TỰ NHẨM LẠI]:\n"
            + "\n".join(lines)
        )
        if errs:
            block += f"\n(Lưu ý chạy script: {errs[0]})"
        return block, known
    except Exception:
        return "", set()

_REFUSAL_PHRASES = (
    "không có thông tin",
    "không được cung cấp",
    "không được đề cập",
    "không đề cập",
    "không quy định",
    "không cung cấp",
    "không tìm thấy",
    "không có dịch vụ",
    "không nêu",
    "không áp dụng",
    "chưa có thông tin",
    "không có trong tài liệu",
    "không có trong hợp đồng",
    "không đủ căn cứ",
)


def _is_pure_refusal(answer: str) -> bool:
    """Trả True nếu mọi câu nội dung trong câu trả lời của worker đều chỉ là xác nhận tài liệu không có thông tin."""
    import re
    cleaned = re.sub(r"(?im)^\s*\*?\*?Nguồn\*?\*?\s*:.*$", "", answer or "").strip()
    cleaned = re.sub(r"\[src_[0-9a-f]+_c\d+\]", "", cleaned)
    cleaned = re.sub(r"[*_`]+", "", cleaned)
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if len(s.strip()) >= 8]
    if not sents:
        return False
    return all(any(p in s.casefold() for p in _REFUSAL_PHRASES) for s in sents)

# Ô chat sản phẩm (21/11): tác tử con thấy câu hỏi gốc (dữ kiện của trường hợp, chữ trong ảnh) và chép số nguyên văn; thực nghiệm giữ prompt cũ.
PRODUCT_WORKER_HINT = (
    "QUY TẮC: Viết tiếng Việt bằng Markdown tự nhiên (tiêu đề, gạch đầu dòng, hoặc bảng Markdown hoàn chỉnh); "
    "TUYỆT ĐỐI KHÔNG viết mảng JSON `[...]` hay đối tượng JSON `{...}` bên trong trường answer (trừ khi đề yêu cầu trả JSON). "
    "CHỈ trả lời đúng phần việc trong [TASK], KHÔNG tràn sang phần khác ngoài [TASK]. "
    "Nếu [TASK] hỏi từ 2 chỉ số trở lên (vd. X và Y), nêu giá trị RIÊNG cho từng chỉ số (X = ..., Y = ...), không gộp chung hay bỏ sót. "
    "Chép nguyên văn con số, mốc năm, tỷ lệ, tên Điều/Mục, tên người/tài liệu từ EVIDENCE (chỉ viết 'Điều N' nếu EVIDENCE ghi 'Điều N'). "
    "SÁNG TẠO / TƯ VẤN / ĐỐI CHIẾU DỰA TRÊN TÀI LIỆU: Khi [USER_REQUEST] yêu cầu viết kịch bản, dàn ý tiểu luận, email, thực đơn, lịch trình, "
    "bảng chấm điểm/so sánh đa CV, câu hỏi phỏng vấn, checklist sự cố hay điều khoản sửa đổi dựa trên EVIDENCE, ĐÓ LÀ ĐỦ BẰNG CHỨNG (status=\"COMPLETE\"): "
    "bám chặt 100% thông số, giá, quy định, thành phần, điều cấm trong EVIDENCE (trích dẫn `[chunk_id]`), đồng thời sáng tạo bố cục, lời thoại, câu hỏi, đề xuất tư vấn sắc sảo và thực tế. "
    "BÀI TOÁN ÁP DỤNG CÔNG THỨC & QUY ĐỔI: Khi [USER_REQUEST] cho tình huống và thông số giả định (vd. MTBF/MTTR, số người, số đêm, số lượng đặt hàng) "
    "và EVIDENCE có công thức, trọng số hoặc bảng giá tương ứng, ĐÓ LÀ ĐỦ BẰNG CHỨNG (status=\"COMPLETE\"): áp dụng đúng công thức/tỷ lệ quy đổi trong EVIDENCE vào số liệu đề bài. "
    "Quy đổi khẩu phần món ăn cho N người chỉ nhân định lượng NGUYÊN LIỆU (`[[= dinh_luong * (N / goc) ]]`), KHÔNG nhân thời gian nấu. "
    "Khi soạn thảo điều khoản hợp đồng sửa đổi mới, đặt tên mục là `Điều khoản sửa đổi đề xuất 1` / `Mục đề xuất 2` (không tự đặt `Điều 1`, `Điều 2` gây nhầm với điều khoản hợp đồng gốc). "
    "TÍNH TOÁN BẮT BUỘC TRONG [[= ... ]]: Không tự nhẩm kết quả ở bất kỳ dòng nào (kể cả tổng chi phí bảng hay số tiền còn dư); đặt toàn bộ phép tính kèm đúng dấu ngoặc vào [[= ... ]] "
    "(vd. [[= 400 * (6 / 2) ]], [[= 2490000 * (1 - 18%) ]], [[= 4 * 85 + 3 * 220 ]], [[= 1 - (1 - 0.99)**2 ]]). "
    "Không đặt chữ/biến trong [[= ... ]] và TUYỆT ĐỐI KHÔNG ghi '= kết quả' sau ]]. "
    "Đặt status=\"COMPLETE\" và missing_information=[] khi đủ căn cứ cho riêng [TASK]. "
    "CHỐNG ĐÁNH TRÁO & ẢO GIÁC: Không lấy mục A thay cho mục B vắng mặt; chỉ trả status=\"NO_EVIDENCE\", citations=[] khi đối tượng/món/quy định được hỏi thực sự vắng mặt trong EVIDENCE. "
    "Nếu có \"" + IMG_MARK + "\", đối chiếu từng dữ kiện ảnh với ngưỡng trong EVIDENCE rồi kết luận."
)


def _extract_json(text: str) -> dict:
    return parse_answer_json(text)

async def execute_task(provider, task: Task, evidence: list[SourceChunk], metrics: RunMetrics, reply_language: str | None = None,
                       upstream: list[TaskResult] | None = None, product: bool = False, user_request: str | None = None,
                       extra_hint: str | None = None) -> TaskResult:
    if not evidence:
        return TaskResult(
            task_id=task.task_id,
            domain=task.domain,
            status="NO_EVIDENCE",
            answer="Chưa tìm thấy evidence phù hợp cho task này.",
            evidence_ids=[],
            citations=[],
            missing_information=["relevant evidence"],
        )
    p = profile(task.domain)
    if product:
        system = (
            f"WORKER. Role={p['name']}. Scope={p['scope']}. "
            "Focus on completing [TASK] accurately using [EVIDENCE], including any relevant numbers, comparisons, or creative synthesis requested. "
            "If evidence lacks core facts, return NO_EVIDENCE or PARTIAL. "
            "Return JSON only and cite only exact supplied chunk IDs (e.g. src_..._c0000)."
        )
    else:
        system = (
            f"WORKER. Role={p['name']}. Scope={p['scope']}. Exclusions={p['exclusions']}. "
            "Use only supplied evidence; if insufficient, return NO_EVIDENCE or PARTIAL. "
            "Return JSON only and cite only exact supplied chunk IDs."
        )
    # Kết quả nhiệm vụ tiền đề (chức năng phụ thuộc): để giữ nhất quán, không phải bằng chứng, không được trích dẫn.
    upstream_text = (
        "[UPSTREAM]Results of prerequisite tasks (keep consistent with them; they are not evidence, "
        "cite only EVIDENCE chunk IDs):\n"
        + "\n".join(f"- {u.task_id} ({u.domain}, {u.status}): {u.answer[:800]}" for u in upstream)
        + "[/UPSTREAM]\n"
    ) if upstream else ""

    def _build_worker_user(ev_list: list[SourceChunk], req_limit: int) -> tuple[str, str]:
        def _fmt_ev(c: SourceChunk) -> str:
            hdr = f"[{c.chunk_id} | Tài liệu: {c.source_name}]" if (product and c.source_name) else f"[{c.chunk_id}]"
            return f"{hdr} {c.text}"

        ev_txt = "\n\n".join(_fmt_ev(c) for c in ev_list)
        usr = (
            f"[DOMAIN]{task.domain}[/DOMAIN]\n[TASK]{task.goal}[/TASK]\n{upstream_text}[EVIDENCE]{ev_txt}[/EVIDENCE]\n"
            'Schema: {"status":"COMPLETE|PARTIAL|NO_EVIDENCE","answer":"...",'
            '"citations":["chunk_id"],"missing_information":[]}'
        )
        if product and user_request:
            usr = f"[USER_REQUEST]{user_request[:req_limit]}[/USER_REQUEST]\n" + usr
        return usr, ev_txt

    active_evidence = list(evidence)
    req_limit = 2500
    user, evidence_text = _build_worker_user(active_evidence, req_limit)
    num_ctx = int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096)
    if product:
        from app.research.vanilla import _count_prompt_tokens
        prompt_cap = max(1400, num_ctx - 768)
        if _count_prompt_tokens(system + "\n" + user) + 380 > prompt_cap:
            while len(active_evidence) > 2 and _count_prompt_tokens(system + "\n" + user) + 380 > prompt_cap:
                active_evidence.pop()
                user, evidence_text = _build_worker_user(active_evidence, req_limit)
            if _count_prompt_tokens(system + "\n" + user) + 380 > prompt_cap and user_request:
                req_limit = 1100
                user, evidence_text = _build_worker_user(active_evidence, req_limit)

    unanchored_entities: list[str] = []
    topic_unanchored = False
    if product:
        worker_hint = PRODUCT_WORKER_HINT
        if reply_language and reply_language != "vi" and reply_language in REPLY_LANGUAGE_HINT:
            worker_hint = worker_hint.replace("QUY TẮC: Viết tiếng Việt", "QUY TẮC:") + "\n\n" + REPLY_LANGUAGE_HINT[reply_language]
        user += "\n\n" + worker_hint
        unanchored_entities = detect_unanchored_entities(task.goal, evidence_text)
        creative_or_advisory = is_creative_or_advisory_task(f"{task.goal}\n{user_request or ''}")
        topic_unanchored = False if creative_or_advisory else is_task_topic_unanchored(task.goal, evidence_text)
        if unanchored_entities:
            user += (
                "\n\n[CẢNH BÁO ĐỐI CHIẾU TỪ KHÓA]: Các thực thể/văn bản sau có trong [TASK] nhưng XUẤT HIỆN 0 LẦN trong toàn bộ EVIDENCE: "
                + ", ".join(unanchored_entities)
                + ". TUYỆT ĐỐI KHÔNG gán giá dịch vụ/mức phạt của hạng mục khác thay cho các thực thể vắng mặt này; nếu [TASK] hỏi chính về chúng, PHẢI trả status=\"NO_EVIDENCE\" và citations=[]."
            )
        elif topic_unanchored:
            user += (
                "\n\n[CẢNH BÁO ĐỐI CHIẾU CHỦ ĐỀ]: Các từ khóa chủ đề chính trong [TASK] không xuất hiện trong bất kỳ đoạn EVIDENCE nào ở trên. "
                "Nếu các đoạn EVIDENCE được cung cấp thực sự không đề cập đến nội dung này, BẮT BUỘC đặt status=\"NO_EVIDENCE\", citations=[], "
                "và nói rõ trong các đoạn tài liệu được truy xuất hiện tại chưa tìm thấy thông tin về nội dung này (KHÔNG khẳng định chắc chắn toàn bộ văn bản không có nếu chưa kiểm tra hết toàn văn); "
                "TUYỆT ĐỐI không tự tính ra con số mới hay lấy ngày ban hành / mức phí khác gán thay thế!"
            )
        if extra_hint:  # bước chọn nguồn tri thức: cho phép bổ sung kiến thức chung có nhãn
            user += "\n\n" + extra_hint
    elif reply_language in REPLY_LANGUAGE_HINT:
        user += "\n\n" + REPLY_LANGUAGE_HINT[reply_language]
    pal_known: set[str] = set()
    if product and _needs_pal_verification(task.goal, user_request):
        pal_block, pal_known = await _run_pal_verification(provider, task.goal, user_request, evidence_text, metrics)
        if pal_block:
            user += pal_block

    grounded = getattr(provider, "generate_grounded", None)
    # V14: KHÔNG bật repeat_penalty ở lượt đầu vì qwen3:4b + JSON schema dễ bị trả {"answer": ""} hoặc cắt bảng `| ---`.
    extra_kw = _extra_ollama_kwargs(provider, include_reasoning=product)
    if product and extra_kw.get("include_reasoning"):
        user += '\n\n(Trường "reasoning": ghi TỐI ĐA 2-3 câu cực ngắn dưới 50 từ để kiểm tra phép tính và điều kiện, KHÔNG viết dài làm cắt mất "answer".)'
    worker_out_cap = 1400 if num_ctx >= 8192 else 1100
    limit = (
        {"max_output_tokens": worker_out_cap}
        if product and getattr(provider, "supports_per_call_output_tokens", False)
        else {}
    )
    result = (
        await grounded(system=system, user=user, evidence_ids=[c.chunk_id for c in active_evidence], **limit, **extra_kw)
        if callable(grounded)
        else await provider.generate(system=system, user=user)
    )
    metrics.add_usage(result.usage)
    obj = _extract_json(result.text)
    raw_citations = [str(x) for x in obj.get("citations") or []]
    status = str(obj.get("status") or "PARTIAL").upper()
    answer = str(obj.get("answer") or "")
    computed_numbers: list[str] = []
    if product:
        missing_raw = {str(x).casefold() for x in (obj.get("missing_information") or [])}
        if (is_placeholder_answer(answer) or "model output truncated in reasoning" in missing_raw) and callable(grounded):
            redo_plain_kw = _extra_ollama_kwargs(provider, include_reasoning=False)
            redo_empty = await grounded(system=system, user=user, evidence_ids=[c.chunk_id for c in active_evidence], **limit, **redo_plain_kw)
            metrics.add_usage(redo_empty.usage)
            redo_empty_obj = _extract_json(redo_empty.text)
            redo_empty_ans = str(redo_empty_obj.get("answer") or "").strip()
            if redo_empty_ans and not is_placeholder_answer(redo_empty_ans):
                obj = redo_empty_obj
                answer = redo_empty_ans
                raw_citations = [str(x) for x in redo_empty_obj.get("citations") or raw_citations]
                status = str(redo_empty_obj.get("status") or status).upper()
        has_degen = detect_degeneration(answer)
        eq_issues = check_equation_consistency(answer) if status != "NO_EVIDENCE" else []
        if has_degen or eq_issues:
            fix_note = (
                "\n\n[SỬA LỖI TỰ ĐỘNG]: Câu trả lời trước bị lặp chuỗi ký tự vô nghĩa hoặc sai phép tính ("
                + "; ".join(eq_issues[:3])
                + "). Viết lại ngắn gọn, chính xác bằng Markdown, không lặp toán tử và dùng đúng kết quả máy tính đã cung cấp."
            )
            retry_kw = _extra_ollama_kwargs(provider, include_reasoning=False, repeat_penalty=1.08 if has_degen else None)
            redo = (
                await grounded(system=system, user=user + fix_note, evidence_ids=[c.chunk_id for c in active_evidence], **limit, **retry_kw)
                if callable(grounded)
                else await provider.generate(system=system, user=user + fix_note)
            )
            metrics.add_usage(redo.usage)
            redo_obj = _extract_json(redo.text)
            redo_ans = str(redo_obj.get("answer") or "").strip()
            if redo_ans and not is_placeholder_answer(redo_ans) and not detect_degeneration(redo_ans):
                answer = redo_ans
                raw_citations = [str(x) for x in redo_obj.get("citations") or raw_citations]
                status = str(redo_obj.get("status") or status).upper()
                obj = redo_obj
        answer = _format_json_answer_to_markdown(clean(answer))
        answer, computed_set = apply_calc_with_values(answer)
        computed_numbers = sorted(computed_set | pal_known)
        # Anti-Hallucination Grounding Guard: nếu thực thể định danh mạnh HOẶC toàn bộ chủ đề cốt lõi của [TASK]
        # xuất hiện 0 lần trong EVIDENCE nhưng mô hình lại trả lời khẳng định (status=COMPLETE, không có từ phủ định)
        # → chặn triệt để ảo giác đánh tráo điều khoản/bịa số liệu!
        if (unanchored_entities or topic_unanchored) and status == "COMPLETE":
            import re as _re
            ans_low = _re.sub(r"[*_`]+", "", answer).casefold()
            has_refusal = any(p in ans_low for p in _REFUSAL_PHRASES)
            if not has_refusal:
                status = "NO_EVIDENCE"
                if unanchored_entities:
                    answer = (
                        "Tài liệu hiện có không chứa thông tin hay quy định về "
                        + ", ".join(unanchored_entities)
                        + "."
                    )
                else:
                    answer = "Tài liệu hiện có không chứa thông tin về nội dung được hỏi."
                raw_citations = []
                computed_numbers = []
        # Chuẩn hóa tác tử từ chối thuần túy: nếu toàn bộ câu trả lời chỉ xác nhận tài liệu không có thông tin
        # nhưng mô hình nhỏ ghi nhầm status=PARTIAL và vẫn gắn citation rác → chuẩn hóa về NO_EVIDENCE, citations=[].
        if status == "PARTIAL" and _is_pure_refusal(answer):
            status = "NO_EVIDENCE"
            raw_citations = []
    if status == "NO_EVIDENCE":
        # Tác tử xác nhận không tìm thấy bằng chứng trong tài liệu: không đẩy đoạn đã đọc nhầm lên Nguồn tham chiếu!
        valid, invalid = [], []
    elif product:
        valid, invalid = resolve_citations(raw_citations, active_evidence, answer, allow_grounded_fallback=True)
    else:
        valid, invalid = validate_citations(raw_citations, active_evidence)
    metrics.add_citations(valid, invalid)
    _EMPTY_MISSING = {"", "none", "null", "n/a", "không có", "không", "không thiếu", "no missing information", "không có thông tin thiếu"}
    missing = [str(x).strip() for x in obj.get("missing_information") or [] if str(x).strip().casefold() not in _EMPTY_MISSING]
    if invalid:
        status = "PARTIAL"
        missing.append("invalid citation locator(s) removed")
    if status == "COMPLETE" and not valid:
        status = "PARTIAL"
        missing.append("worker answer has no valid citation")
    if is_placeholder_answer(answer):
        answer = ""
        if status == "COMPLETE":
            status = "PARTIAL"
        missing.append("worker returned an empty answer")
    return TaskResult(
        task_id=task.task_id,
        domain=task.domain,
        status=status,
        answer=answer,
        evidence_ids=[c.chunk_id for c in active_evidence],
        citations=valid,
        invalid_citations=invalid,
        missing_information=missing,
        computed_numbers=computed_numbers,
    )
