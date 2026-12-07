from __future__ import annotations
import re
from app.core.answer_checks import IMG_MARK, apply_calc, clean, finish, numbers
from app.core.structured_output import parse_answer_json
from app.core.types import TaskResult, RunMetrics
from app.research.progress import answer_streamer

_EN_META_LEAK = re.compile(
    r"^\s*(?:the user asked|based on the task results|the task results show|the response should be in vietnamese|"
    r"here is the synthesized|in summary,\s+the user)",
    re.I,
)
_TABLE_CUTOFF_RE = re.compile(r"\|\s*:?-{2,}:?(?:\s*\|\s*:?-{2,}:?)*\s*\|?\s*-*\s*$")

SYNTH_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}

SYNTH_LANGUAGE_HINT = {
    "vi": "NGÔN NGỮ: Viết toàn bộ câu trả lời bằng tiếng Việt, kể cả khi kết quả tác tử là tiếng Anh.",
    "en": "LANGUAGE: Write the ENTIRE final answer strictly in natural English (do NOT reply in Vietnamese even if task results are in Vietnamese).",
    "fr": "LANGUE : Rédigez TOUTE la réponse finale strictement en français naturel (ne répondez pas en vietnamien même si les résultats des tâches sont en vietnamien).",
    "ja": "言語：タスク結果がベトナム語であっても、最終回答の全文を必ず自然な日本語で書いてください。",
    "ko": "언어: 작업 결과가 베트남어이더라도 최종 답변 전체를 반드시 자연스러운 한국어로 작성하세요.",
    "zh": "语言：即使任务结果是越南语，也请务必完全使用自然中文撰写最终回答。",
}


async def synthesize(provider, query: str, results: list[TaskResult], metrics: RunMetrics, reply_language: str | None = None, max_output_tokens: int | None = None,
                     evidence_text: str | None = None, revision_note: str | None = None, conversation_snippet: str | None = None) -> str:
    compact = []
    all_citations: list[str] = []
    for r in results:
        all_citations.extend(r.citations)
        # nguồn tri thức chỉ ghi khi khác tài liệu (chỉ ô chat sản phẩm tạo ra), prompt thực nghiệm giữ nguyên
        source = f" source={r.source}" if r.source != "documents" else ""
        compact.append(
            f"TASK {r.task_id} [{r.domain}] status={r.status}{source}\n"
            f"answer={r.answer}\n"
            f"citations={','.join(r.citations)}\n"
            f"missing={','.join(r.missing_information)}"
        )
    system = (
        "SYNTHESIZER. Combine structured task results. Do not invent evidence or new facts. "
        "Preserve exact citation IDs already validated by workers. If a task is PARTIAL/NO_EVIDENCE, say so clearly. "
        "Write the final answer for the user as plain prose (Markdown allowed). Do not return JSON."
    )
    tail_blocks: list[str] = []
    if conversation_snippet:
        tail_blocks.append(
            "RECENT CONVERSATION HISTORY (for follow-up continuity when the user refers to numbers/facts "
            "just discussed in prior turns; keep consistent with TASK RESULTS and never fabricate new numbers):\n"
            + conversation_snippet
        )
    if revision_note:  # Reviewer trả bài (chỉ ô chat sản phẩm)
        tail_blocks.append(revision_note)
    if any(r.source != "documents" for r in results):
        tail_blocks.append(
            "KNOWLEDGE SOURCES: tasks marked source=general (and the 'Kiến thức chung:' part of source=both) come from general knowledge, "
            "not from the user's documents. You MAY use that content (it is not invented by you), but keep it in a clearly labelled part "
            "(a '### Kiến thức chung' heading, or '### General knowledge' in English), never attach document citations to it, "
            "and keep document-based parts with their citations."
        )
    if reply_language in SYNTH_LANGUAGE_HINT:
        tail_blocks.append(SYNTH_LANGUAGE_HINT[reply_language])
    if max_output_tokens is not None and IMG_MARK in query:
        tail_blocks.append(
            "CASE FROM IMAGE: the text after \"" + IMG_MARK + "\" is the user's case data. Compare each fact with the thresholds "
            "and conditions in the task results, state each comparison explicitly (e.g. 0,72 < 1,0) and give a clear conclusion."
        )
    tail_suffix = ("\n\n" + "\n\n".join(tail_blocks)) if tail_blocks else ""
    user = f"USER REQUEST:\n{query}\n\nTASK RESULTS:\n" + "\n\n".join(compact) + tail_suffix
    # Chống tràn cửa sổ num_ctx cho Synthesizer khi câu hỏi Cấp 4-5 có nhiều tác tử dài
    if max_output_tokens is not None:
        from app.research.vanilla import _count_prompt_tokens
        num_ctx = int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096)
        prompt_cap = max(1400, num_ctx - int(max_output_tokens) - 256)
        if _count_prompt_tokens(system + "\n" + user) > prompt_cap:
            per_ans_cap = max(350, (prompt_cap * 2) // max(1, len(results)))
            compact_trimmed = [
                f"TASK {r.task_id} [{r.domain}] status={r.status}{f' source={r.source}' if r.source != 'documents' else ''}\n"
                f"answer={r.answer[:per_ans_cap]}\n"
                f"citations={','.join(r.citations)}\n"
                f"missing={','.join(r.missing_information)}"
                for r in results
            ]
            # DS-03: giữ nguyên revision_note, conversation_snippet, KNOWLEDGE SOURCES và ngôn ngữ khi cắt gọn task results
            user = f"USER REQUEST:\n{query}\n\nTASK RESULTS:\n" + "\n\n".join(compact_trimmed) + tail_suffix
    structured = getattr(provider, "generate_structured", None)
    if max_output_tokens is not None and callable(structured) and getattr(provider, "supports_per_call_output_tokens", False):
        # Ô chat sản phẩm: khuôn {"answer"} + giới hạn riêng.
        # V14: KHÔNG bật repeat_penalty=1.15 ở lượt đầu vì qwen3:4b + JSON schema hay trả {"answer":""} hoặc cắt cụt ngay ở bảng `| ---`.
        import inspect
        inner = getattr(provider, "_inner", provider)
        try:
            sig = inspect.signature(getattr(inner, "generate_structured", structured))
            supports_rp = "repeat_penalty" in sig.parameters
        except Exception:
            supports_rp = False
        sys_struct = (
            system.replace(" Do not return JSON.", "")
            + " FORMAT: open with 1-2 sentences answering directly; for multi-part content use short '### ' headings, bullets with **bold keywords**, "
            "numbered steps for procedures, and a COMPLETE Markdown table (header row, `|---|---|` separator, AND EVERY data row — NEVER stop after `| ---`) with citation IDs in a Nguồn/Source column when comparing items. "
            "If task results contain timelines (0:00-0:15), budget breakdowns, CV scores, contract edits, or step-by-step guides, preserve ALL details cleanly in Markdown (never emit raw JSON objects/arrays inside answer). "
            "Never mention internal task IDs (T1, T2) or '[TASK]' or the word 'task' to the user. "
            "CRITICAL COMPLETENESS: you MUST cover EVERY SINGLE part/pillar (e.g. (1), (2), (3), (4)) asked in USER REQUEST by integrating ALL task results — NEVER copy or summarize only one task while dropping the other tasks! "
            "Copy every number, year and rate verbatim from the task results. "
            "Do NOT invent sub-allocations or split numbers that are not in the task results. "
            "Never substitute one allowance/benefit/metric for a different one that was not in the documents (if an asked item is absent, state clearly it is not in the documents). "
            "When drafting proposed contract amendments, name them 'Điều khoản sửa đổi đề xuất 1/2' (do not invent 'Điều 1', 'Điều 2' absent from the source). "
            "Scaling recipes multiplies INGREDIENT quantities only, NEVER cooking time. "
            "Never do arithmetic yourself (especially totals, column sums, ROAS, net profit, and remaining budget): write EVERY calculation as [[= expression ]] keeping literal % signs (e.g. [[= 1100000 + 720000 + 400000 ]], [[= 6000000 - (1100000 + 720000 + 400000) ]], [[= 0.5% * 10 * 240000000 ]], [[= 2490000 * (1 - 18%) ]]); NEVER write '= result' after ]]; "
            "the system replaces it with the result. Write directly for the user, never narrate 'The user asked...' or 'The task results show...'."
            + ' Return JSON {"answer": "<the COMPLETE Markdown answer for the user — NEVER empty>"}.'
        )
        result = await structured(
            system=sys_struct,
            user=user,
            response_schema=SYNTH_SCHEMA,
            max_output_tokens=max_output_tokens,
            **answer_streamer(provider),
        )
        metrics.add_usage(result.usage)
        parsed_s = parse_answer_json(result.text)
        text = str(parsed_s.get("answer") or "").strip()
        from app.core.answer_checks import detect_degeneration
        valid_results = [r for r in results if str(r.answer or "").strip() and r.status != "NO_EVIDENCE"]
        # Chống 2 lỗi phổ biến của model nhỏ: trả {"answer": ""} HOẶC cắt cụt giữa bảng `| ---`
        if (not text or text.lstrip().startswith('{"answer"') or _TABLE_CUTOFF_RE.search(text)) and valid_results:
            retry_note = (
                "\n\n(BẮT BUỘC: Viết trọn vẹn câu trả lời Markdown tổng hợp toàn bộ TASK RESULTS. "
                "KHÔNG được để trống trường \"answer\", KHÔNG dừng ở dòng `| ---`, và trình bày đầy đủ mọi hàng bảng/bước/mốc thời gian.)"
            )
            repair_empty = await structured(
                system=sys_struct,
                user=user + retry_note,
                response_schema=SYNTH_SCHEMA,
                max_output_tokens=max_output_tokens,
            )
            metrics.add_usage(repair_empty.usage)
            cand_e = str(parse_answer_json(repair_empty.text).get("answer") or "").strip()
            if cand_e and not cand_e.lstrip().startswith('{"answer"') and not _TABLE_CUTOFF_RE.search(cand_e):
                text = cand_e
        if detect_degeneration(text):
            rp_retry = {"repeat_penalty": 1.08} if supports_rp else {}
            repair = await structured(
                system=sys_struct,
                user=user + "\n\n(Chú ý: tuyệt đối không lặp chuỗi số/toán tử vô nghĩa; giữ câu chữ súc tích, rõ ràng.)",
                response_schema=SYNTH_SCHEMA,
                max_output_tokens=max_output_tokens,
                **rp_retry,
            )
            metrics.add_usage(repair.usage)
            cand = str(parse_answer_json(repair.text).get("answer") or "").strip()
            if cand and not detect_degeneration(cand):
                text = cand
        if reply_language == "vi" and _EN_META_LEAK.search(text):
            # Hậu kiểm 25/11: qwen3:4b đôi khi xuất tường thuật nội bộ tiếng Anh ("The user asked...") ở bước tổng hợp → sinh lại trực tiếp bằng tiếng Việt
            repair = await structured(
                system=(
                    "Viết lại câu trả lời trực tiếp cho người dùng HOÀN TOÀN bằng tiếng Việt (Markdown). "
                    "Không tường thuật lại 'The user asked...' hay 'The task results show...'. Giữ đúng số liệu và trích dẫn hiện có. "
                    'Trả về JSON {"answer": "..."}.'
                ),
                user=f"YÊU CẦU NGƯỜI DÙNG:\n{query}\n\nBẢN NHÁP CẦN VIẾT LẠI BẰNG TIẾNG VIỆT:\n{text}",
                response_schema=SYNTH_SCHEMA,
                max_output_tokens=max_output_tokens,
            )
            metrics.add_usage(repair.usage)
            fixed = str(parse_answer_json(repair.text).get("answer") or "").strip()
            if fixed and not _EN_META_LEAK.search(fixed):
                text = fixed
        if text.rstrip().endswith(":"):
            # Chống câu trả lời cụt đuôi ngay sau dấu ':' (vd. "Dưới đây là chi tiết theo tài liệu đã xác minh:" mà quên viết nội dung)
            details = [
                f"- {r.answer.strip()}"
                for r in valid_results
            ]
            if details:
                text = text.rstrip() + "\n\n" + "\n".join(details)
        # Nếu sau retry vẫn rỗng, bị kẹt JSON thô hoặc cụt ở `| ---`, dựng sạch trực tiếp từ các worker hợp lệ
        if (
            not text.strip()
            or text.lstrip().startswith('{"answer"')
            or _TABLE_CUTOFF_RE.search(text)
            or re.search(r"^\s*Đối với\s+\[TASK\]", text, re.I)
        ) and valid_results:
            from app.research.worker import _format_json_answer_to_markdown
            sections = [f"### {i}. Kết quả phân tích phần {i}\n\n{_format_json_answer_to_markdown(clean(r.answer.strip()))}" for i, r in enumerate(valid_results, 1)]
            text = "\n\n".join(sections)
        # V13 Targeted Completeness Appendix: giữ nguyên bảng/cấu trúc của Synthesizer, chỉ nối thêm phần của task thực sự bị rơi
        elif len(valid_results) >= 3:
            text_nums = numbers(text)
            text_words = set(re.findall(r"[a-zà-ỹđ0-9]{3,}", text.casefold()))
            dropped_tasks: list[tuple[int, TaskResult]] = []
            for idx, r in enumerate(valid_results, 1):
                r_nums = {n for n in numbers(r.answer) if len(n.replace(".", "")) >= 2}
                r_words = set(re.findall(r"[a-zà-ỹđ0-9]{4,}", r.answer.casefold()))
                num_cov = (len(r_nums & text_nums) / len(r_nums)) if r_nums else 1.0
                word_cov = (len(r_words & text_words) / max(1, len(r_words))) if r_words else 1.0
                if (r_nums and num_cov < 0.25) or word_cov < 0.16:
                    dropped_tasks.append((idx, r))
            if dropped_tasks:
                from app.research.worker import _format_json_answer_to_markdown
                extra_sections = [
                    f"### Bổ sung chi tiết ({idx})\n\n{_format_json_answer_to_markdown(clean(r.answer.strip()))}"
                    for idx, r in dropped_tasks
                    if len(clean(r.answer.strip())) > 20
                ]
                if extra_sections:
                    text = text.rstrip() + "\n\n" + "\n\n".join(extra_sections)
    else:
        result = await provider.generate(system=system, user=user)
        metrics.add_usage(result.usage)
        text = result.text.strip()
    if max_output_tokens is not None:  # ô chat sản phẩm: dọn rác, cảnh báo số không có trong nguồn, máy tính thay phép tính
        worker_computed: set[str] = set()
        for r in results:
            worker_computed.update(getattr(r, "computed_numbers", None) or ())
        text = finish(text, evidence_text + "\n" + query, extra_known=worker_computed)[0] if evidence_text else apply_calc(clean(text))
    unique = list(dict.fromkeys(all_citations))
    # Bảo toàn đầy đủ các citation đã được worker xác thực (bổ sung phần còn thiếu nếu synthesizer làm rơi bớt)
    missing_cits = [cid for cid in unique if cid not in text]
    if missing_cits:
        text = text.rstrip() + "\n\nNguồn: " + ", ".join(f"[{cid}]" for cid in (unique if len(missing_cits) == len(unique) else missing_cits))
    return text
