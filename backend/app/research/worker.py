from __future__ import annotations
import logging
import os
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
    matching_table_rows,
    missing_years,
    table_row_hint,
    premise_hint,
    extra_hints,
    row_compare_hint,
    school_year_hint,
    case_value_hint,
    comparison_hint,
    condition_conflicts,
    drop_foreign_conclusions,
    drop_invented_discounts,
    run_safe_calc_script,
)
from app.research.vanilla import REPLY_LANGUAGE_HINT

_PAL_TRIGGER_RE = re.compile(
    r"\b(?:tính|quy đổi|định lượng|khẩu phần|kiểm toán|typo|chứng minh|truy vết|mô phỏng|"
    r"availability|downtime|utilization|mtbf|mttr|deadline|round-robin|"
    r"ngân sách|chiết khấu|roas|biên lợi nhuận|dự phóng|chi phí|tổng tiền|lợi nhuận|đơn giá|công tác phí|đêm|ngày phép|"
    r"lương|thuế|bảo hiểm|khấu hao|hòa vốn|lãi suất|trả góp|emi|định mức|hao hụt|thu nhập|thực lĩnh|"
    r"làm thêm|phụ cấp|phạt|tạm ứng|hoàn trả|bổ sung|vat|tncn|bhxh|bhyt|bhtn|lũy tiến|kép|"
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


_CALC_ASK = re.compile(r"\b(?:tính|bao nhiêu|tổng cộng|tổng số tiền|chênh lệch|phần trăm|tỷ lệ|quy đổi|calculate|compute|how much|how many)\b", re.I)


def _needs_pal_verification(task_goal: str, user_request: str | None) -> bool:
    from app.research.vanilla import _CASE_FACT, _DERIVED_ASK, _DIFF_ASK, _DOC_REF
    txt = f"{task_goal}\n{user_request or ''}"
    # 09/12 (X05): số hiệu văn bản/năm/số vùng không phải dữ kiện tính; bảng tra 3 Nghị định bị PAL đọc nhầm số
    nums = re.findall(r"\d+(?:[.,]\d+)?", _DOC_REF.sub(" ", txt))
    topical = (len(nums) >= 2 or bool(_CASE_FACT.search(txt))) and bool(_PAL_TRIGGER_RE.search(txt))
    # 11/12 (đối chứng): từ khóa chủ đề như "bảo hiểm", "xử phạt", "tổng hợp" làm Agent kiểm tính toán chạy cả khi câu hỏi
    # không yêu cầu tính gì; bật PRODUCT_PAL_STRICT=on thì chỉ chạy khi người hỏi thật sự yêu cầu một phép tính
    if topical and os.getenv("PRODUCT_PAL_STRICT", "off").strip().lower() in {"1", "on", "true", "yes"}:
        topical = bool(_CALC_ASK.search(user_request or task_goal))
    return topical or bool(_DIFF_ASK.search(txt)) or bool(_DERIVED_ASK.search(txt))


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


def _pal_code(text: str) -> str:
    """Ghép "inputs" + "results" thành mã; vẫn nhận khuôn cũ {"code": "..."}."""
    obj = _extract_json(text)
    rows = [str(x) for x in (obj.get("inputs") or []) + (obj.get("results") or []) if isinstance(x, str)]
    return ("\n".join(rows) if rows else str(obj.get("code") or "")).strip()


def _pal_computes(text: str) -> bool:
    """Có ít nhất một dòng kết quả dùng biến khác (không phải chỉ chép số dữ kiện)."""
    obj = _extract_json(text)
    rows = [str(x) for x in (obj.get("results") or [])] or str(obj.get("code") or "").splitlines()
    return any("=" in r and re.search(r"[A-Za-z_]", r.split("=", 1)[1]) for r in rows)


def _pal_unused_inputs(code: str, request: str) -> list[str]:
    """Biến gán đúng một số có trong câu hỏi nhưng không dòng nào dùng tới.
    09/12: câu "lương giờ 40.000, 3 giờ ban đêm" ra night_hours = 3 rồi min_night_pay = hourly_wage * 0.3 (thiếu × 3 giờ)."""
    def val(tok: str) -> float:
        tok = tok.replace(".", "") if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", tok) else tok.replace(".", "").replace(",", ".")
        return float(tok)
    asked = {val(t) for t in re.findall(r"\d+(?:[.,]\d+)*", request or "")}
    rows = [r.split("=", 1) for r in code.splitlines() if "=" in r and "==" not in r]
    out = []
    for i, (name, rhs) in enumerate(rows):
        name, rhs = name.strip(), rhs.strip()
        if not (re.fullmatch(r"[A-Za-z_]\w*", name) and re.fullmatch(r"\d+(?:\.\d+)?", rhs)):
            continue
        v = float(rhs)
        if v not in asked or (v.is_integer() and 1900 <= v <= 2100):  # bỏ năm/số hiệu văn bản
            continue
        if not any(re.search(rf"\b{re.escape(name)}\b", r2) for j, (_, r2) in enumerate(rows) if j != i):
            out.append(name)
    return out


def _fix_avg_division(code: str, request: str) -> str:
    """"Tiền lương bình quân 6 tháng là 10.000.000" đã là mức một tháng; mã chia biến lương cho 6 thì bỏ phép chia.
    09/12 (X14): qwen3:4b viết monthly_avg = avg_salary_6_months / 6 dù đã dặn ở lời nhắc (5/5 lần với 2 đoạn bằng chứng)."""
    pat = r"bình quân(?:\s+(?:của|trong))?\s+0?(\d+)\s+tháng|average[^.\n]{0,30}?\b(\d+)\s+months"
    for n in {a or b for a, b in re.findall(pat, request or "", re.I)}:
        code = re.sub(rf"\b((?=\w*(?:avg|average|mean|salary|wage|luong))[A-Za-z_]\w*)\s*/\s*0?{n}(?![\d.])", r"\1", code, flags=re.I)
    return code


async def _run_pal_verification(provider, task_goal: str, user_request: str | None, evidence_text: str, metrics: RunMetrics,
                                 upstream: list[TaskResult] | None = None) -> tuple[str, set[str]]:
    """Chạy 1 bước Program-Aided (PAL) an toàn trên sandbox AST cho các bài toán đa bước / kiểm toán / mô phỏng."""
    # 12/12: danh sách mua nhiều dòng + bảng giá: mã tự ghép và cộng; mô hình 4B hay chia đơn giá cho quy cách hoặc tự đặt giá
    from app.core.answer_checks import order_total_block
    block, known = order_total_block(user_request or task_goal, evidence_text)
    if block:
        return block, known
    structured = getattr(provider, "generate_structured", None)
    if not callable(structured) or not getattr(provider, "supports_per_call_output_tokens", False):
        return "", set()
    # 09/12: khuôn {"code": "..."} làm qwen3:4b trả nguyên dấu "..." hoặc chỉ gán dữ kiện rồi dừng (câu S3 không có kết quả nào).
    # Tách "inputs" / "results" (bắt buộc ít nhất một dòng kết quả) kèm ví dụ: thử 6/6 lần ra đúng số.
    arr = {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 16}
    schema = {
        "type": "object",
        "properties": {"inputs": arr, "results": arr},
        "required": ["inputs", "results"],
        "additionalProperties": False,
    }
    sys_p = (
        "PAL_MATH_VERIFIER. Write short, pure Python assignments that compute every number the request asks for, "
        "using facts and numbers from [USER_REQUEST], [UPSTREAM], and [EVIDENCE]. One statement per array item "
        "(a for/if block may span lines inside one item). First the input numbers, THEN one line per asked result computed from them. "
        'Example for "3 items at 250.000 each with 10% discount, total?": '
        '{"inputs": ["price = 250000", "qty = 3", "discount = 0.10"], "results": ["subtotal = price * qty", "total = subtotal * (1 - discount)"]}; '
        'for "salary 10.400.000/month, 25 days, 8 h/day, 5 overtime hours on a weekday": '
        '{"inputs": ["salary = 10400000", "days = 25", "hours = 8", "ot_hours = 5"], "results": ["hourly = salary / days / hours", "ot_pay = hourly * ot_hours * 1.5"]}. '
        "Never stop after the inputs: results MUST compute the asked values. "
        "Allowed ONLY: variable assignments, arithmetic (+ - * / // ** %), comparisons, lists/dicts, for/if, abs/round/min/max/sum/pow/sqrt. "
        "NO imports, NO def, NO print, NO comments, NO strings. "
        "CRITICAL RULES: (1) Overtime pay = (monthly salary / work days / hours per day) x overtime hours x rate (1.5 weekday, 2.0 weekly rest day, 3.0 holiday); "
        "(2) Progressive tax MUST compute bracket-by-bracket; (3) Declining-balance depreciation MUST check straight-line switchover (rem_val / rem_years) each year; "
        "(4) Include ALL line items when summing totals; "
        "(5) Use ONLY rates whose condition the request states (no night/holiday/hazard surcharge unless the request says so); "
        "(6) Compute ONLY the values the request asks for; no extra scenarios. "
        "(7) A rate 'per unit' ('mỗi năm làm việc được trợ cấp một nửa tháng tiền lương', 'X per hour') MULTIPLIES by the number of units: "
        "result = number_of_units * rate * base (e.g. years * 0.5 * salary); never divide the base by the number of units. "
        "(8) 'tiền lương bình quân (của) N tháng' / 'average salary of the last N months' is ALREADY a per-month amount: never divide it by N. "
        "(9) a rule 'counted time = total time MINUS time already covered by X (trừ đi thời gian đã tham gia X)': someone who did NOT join X has NOTHING subtracted (full time counts); it never removes the entitlement."
    )
    up_txt = ""
    if upstream:
        up_parts = [f"{r.task_id}: {r.answer[:500]}" for r in upstream if r.status != "NO_EVIDENCE" and r.answer]
        if up_parts:
            up_txt = "\n[UPSTREAM]\n" + "\n".join(up_parts) + "\n[/UPSTREAM]"
    usr_p = (
        f"[USER_REQUEST]{(user_request or task_goal)[:1800]}[/USER_REQUEST]\n"
        + (f"[TASK]{task_goal}[/TASK]" if task_goal.strip() != (user_request or task_goal).strip() else "") + f"{up_txt}\n"
        f"[EVIDENCE]{evidence_text[:6000]}[/EVIDENCE]"
    )
    try:
        import inspect
        inner = getattr(provider, "_inner", provider)
        sig = inspect.signature(getattr(inner, "generate_structured", structured))
        kw = {"repeat_penalty": 1.15} if "repeat_penalty" in sig.parameters else {}
        res = await structured(system=sys_p, user=usr_p, response_schema=schema, max_output_tokens=420, **kw)
        metrics.add_usage(res.usage)
        code = _pal_code(res.text)
        if code and not _pal_computes(res.text):  # chỉ gán dữ kiện, chưa tính gì: yêu cầu lại một lần
            again = await structured(system=sys_p, user=f"{usr_p}\n[PREVIOUS_INPUTS]\n{code}\n[/PREVIOUS_INPUTS]\n"
                                     "These are only inputs. Now return inputs AND results that compute every asked value from them.",
                                     response_schema=schema, max_output_tokens=420, **kw)
            metrics.add_usage(again.usage)
            if _pal_computes(again.text):
                code = _pal_code(again.text)
        if not code:
            return "", set()
        unused = _pal_unused_inputs(code, user_request or task_goal)
        if unused:
            # không kèm mã cũ: kèm vào thì qwen3:4b chép lại y nguyên
            given = "; ".join(r.strip() for r in code.splitlines() if r.split("=", 1)[0].strip() in unused)
            redo = await structured(system=sys_p, user=f"{usr_p}\nIMPORTANT: the request gives {given}. "
                                    "This quantity MUST appear in the formula of the final result (e.g. amount per hour x number of hours).",
                                    response_schema=schema, max_output_tokens=420, **kw)
            metrics.add_usage(redo.usage)
            code_r = _pal_code(redo.text)
            if code_r and _pal_computes(redo.text) and len(_pal_unused_inputs(code_r, user_request or task_goal)) < len(unused):
                code = code_r
        code = _fix_avg_division(code, user_request or task_goal)
        env, errs = run_safe_calc_script(code)
        if errs:  # 09/12: mã hay lỗi tên biến ("Unknown variable: ot_hours") nên mất kết quả cuối; cho sửa một lần
            fix = await structured(system=sys_p, user=f"{usr_p}\n[PREVIOUS_CODE]\n{code}\n[/PREVIOUS_CODE]\nError: {errs[0]}. Return the corrected inputs and results.",
                                   response_schema=schema, max_output_tokens=420, **kw)
            metrics.add_usage(fix.usage)
            code2 = _pal_code(fix.text)
            env2, errs2 = run_safe_calc_script(code2) if code2 else ({}, ["empty"])
            if env2 and not errs2:
                env, errs = env2, errs2
        if not env:
            return "", set()
        lines: list[str] = []
        known: set[str] = set()
        # công thức đi kèm kết quả: chỉ có con số thì mô hình 4B vẫn tự nhẩm lại (09/12: 30% × 40.000 = 12.000, quên × 3 giờ)
        formula = {a.strip(): b.strip() for a, b in (r.split("=", 1) for r in code.splitlines() if "=" in r and "==" not in r)
                   if re.search(r"[A-Za-z_]", b)}
        for k, v in list(env.items())[:18]:
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                lines.append(f"- {k} = {formula[k] + ' = ' if k in formula else ''}{fmt(float(v))} (raw: {round(float(v), 6)})")
                known.add(fmt(float(v)).replace(".", "").replace(",", "."))
                known.add(str(round(float(v), 6)))
                known.add(str(round(float(v), 4)))
                known.add(str(round(float(v), 2)))
            elif isinstance(v, (list, tuple, str)) and len(str(v)) <= 80:
                lines.append(f"- {k} = {v}")
        if not lines:
            return "", set()
        unsourced, origin = pal_input_sources(code, f"{user_request or ''}\n{task_goal}\n{up_txt}", evidence_text)
        lines += [f"  (nguồn của {k}: «{ln}»)" for k, ln in origin.items()]
        if unsourced:
            # 10/12: đầu vào không có trong tài liệu/câu hỏi (mô hình tự điền) thì không được gắn nhãn "đã xác thực"
            block = ("\n\n[KẾT QUẢ TÍNH BẰNG MÁY — CHƯA XÁC THỰC: các số đầu vào " + ", ".join(unsourced)
                     + " KHÔNG có trong tài liệu hay câu hỏi. Chỉ dùng kết quả nếu tìm thấy đúng số đó trong EVIDENCE; nếu không, nói rõ tài liệu thiếu dữ kiện]:\n"
                     + "\n".join(lines))
            return block, set()
        block = (
            "\n\n[KẾT QUẢ TÍNH TOÁN & MÔ PHỎNG ĐÃ XÁC THỰC BẰNG MÁY TÍNH — DÙNG ĐÚNG CÁC SỐ NÀY, KHÔNG TỰ NHẨM LẠI]:\n"
            + "\n".join(lines)
            + "\n(Trình bày từng kết quả trung gian chính (đơn giá, từng khoản) rồi mới đến tổng; trả lời đủ MỌI ý câu hỏi nêu. Kết quả máy là đáp số của ý tương ứng: nêu số đó, không kết luận ngược lại kiểu \"không được\".)"
        )
        if errs:
            block += f"\n(Lưu ý chạy script: {errs[0]})"
        return block, known
    except Exception:
        logging.getLogger(__name__).warning("PAL verification failed", exc_info=True)
        return "", set()

_NUM_TOKEN = re.compile(r"\d[\d.,]*")
_PLAIN_CONST = {0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0, 24.0, 30.0, 52.0, 60.0, 100.0, 365.0, 1000.0}


def _num_values(text: str) -> set[float]:
    """Mọi cách đọc số trong văn bản (kiểu Việt 1.234,5 và kiểu Anh 1,234.5)."""
    out: set[float] = set()
    for tok in _NUM_TOKEN.findall(text or ""):
        tok = tok.rstrip(".,")
        for cand in (tok.replace(".", "").replace(",", "."), tok.replace(",", "")):
            try:
                out.add(round(float(cand), 6))
            except ValueError:
                pass
    return out


def pal_input_sources(code: str, request_text: str, evidence_text: str) -> tuple[list[str], dict[str, str]]:
    """Đầu vào số của PAL (gán hằng) không có trong câu hỏi/tài liệu, kể cả khi quy đổi %, nghìn, triệu, tỷ;
    kèm dòng tài liệu chứa từng đầu vào lớn để mô hình thấy số lấy từ chỉ tiêu nào (giá vốn ≠ doanh thu)."""
    req_vals, ev_vals = _num_values(request_text), _num_values(evidence_text)
    known = req_vals | ev_vals
    unsourced: list[str] = []
    origin: dict[str, str] = {}
    for row in (code or "").splitlines():
        m = re.fullmatch(r"\s*([A-Za-z_]\w*)\s*=\s*(-?[\d_]+(?:\.\d+)?)\s*", row)
        if not m:
            continue
        name, v = m.group(1), abs(float(m.group(2).replace("_", "")))
        if v in _PLAIN_CONST or any(round(v * f, 6) in known for f in (1, 100, 1e-3, 1e-6, 1e-9, 1e3, 1e6, 1e9)):
            if v >= 1000 and v not in req_vals:
                line = next((ln.strip() for ln in (evidence_text or "").splitlines()
                             if any(abs(x - v) < 1e-6 or abs(x * 1e6 - v) < 1e-3 or abs(x * 1e9 - v) < 1e-3 for x in _num_values(ln))), "")
                if line:
                    origin[name] = line[:160]
            continue
        unsourced.append(f"{name} = {m.group(2)}")
    return unsourced, origin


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


_REQ_ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|\(\d{1,2}\)|[-*•])\s+(.+)$")


def own_request(user_request: str, goal: str, other_goals) -> str:
    """Bỏ khỏi yêu cầu những dòng đánh số đã giao cho việc khác.
    13/12 (demo C4): thấy cả ba dòng, việc tính tiền tự kết luận "không được miễn phí giao hàng" khi không có tài liệu giao nhận,
    dù đã dặn chỉ làm phần mình."""
    words = lambda t: set(re.findall(r"\w+", t.casefold()))
    mine, others = words(goal), [words(g) for g in other_goals or ()]
    share = lambda w, g: len(w & g) / len(w)
    keep = []
    for line in user_request.splitlines():
        m = _REQ_ITEM.match(line)
        w = words(m.group(1)) if m else set()
        if len(w) >= 4 and any(share(w, g) >= 0.8 and share(w, g) > share(w, mine) for g in others):
            continue
        keep.append(line)
    return "\n".join(keep)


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
    "Chép nguyên văn con số, mốc năm, tỷ lệ, tên Điều/Mục, tên người/tài liệu từ EVIDENCE (chỉ viết 'Điều N' nếu EVIDENCE ghi 'Điều N'; số Điều lấy đúng phần 'thuộc Điều N' ở đầu đoạn). "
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
    "CHUẨN TÍNH TOÁN NGHIỆP VỤ: Khi tính lương làm thêm giờ (OT), BẮT BUỘC chia lương cơ bản cho số ngày công chuẩn và số giờ chuẩn để ra đơn giá 1 giờ trước khi nhân hệ số OT (không nhân thẳng hệ số OT với lương tháng); "
    "với thuế TNCN lũy tiến từng phần phải tính riêng từng bậc theo ngưỡng; với khấu hao giảm dần phải đối chiếu hệ số điều chỉnh đúng theo số năm sử dụng và kiểm tra điều kiện chuyển sang đường thẳng ở từng năm; "
    "TUYỆT ĐỐI KHÔNG viết suy nghĩ nháp bằng tiếng Anh (như 'Wait...', 'Let me recalculate...') vào câu trả lời. "
    "Đặt status=\"COMPLETE\" và missing_information=[] khi đủ căn cứ cho riêng [TASK]. "
    "CHỐNG ĐÁNH TRÁO & ẢO GIÁC: Không lấy mục A thay cho mục B vắng mặt; chỉ trả status=\"NO_EVIDENCE\", citations=[] khi đối tượng/món/quy định được hỏi thực sự vắng mặt trong EVIDENCE. "
    "Nếu có \"" + IMG_MARK + "\", đối chiếu từng dữ kiện ảnh với ngưỡng trong EVIDENCE rồi kết luận."
)


def _extract_json(text: str) -> dict:
    return parse_answer_json(text)

def _cmp_question(question: str, upstream) -> str:
    """Câu dùng cho bộ so sánh ngưỡng: tổng tiền việc trước đã tính (đứng đầu) + câu hỏi."""
    from app.core.answer_checks import upstream_totals
    return (upstream_totals([u.answer for u in upstream or [] if u.status != "NO_EVIDENCE"]) + " " + (question or "")).strip()


async def execute_task(provider, task: Task, evidence: list[SourceChunk], metrics: RunMetrics, reply_language: str | None = None,
                       upstream: list[TaskResult] | None = None, product: bool = False, user_request: str | None = None,
                       other_goals: list[str] | None = None,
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
            from app.core.answer_checks import evidence_header
            return f"{evidence_header(c, product)} {c.text}"

        ev_txt = "\n\n".join(_fmt_ev(c) for c in ev_list)
        usr = (
            f"[DOMAIN]{task.domain}[/DOMAIN]\n[TASK]{task.goal}[/TASK]\n{upstream_text}[EVIDENCE]{ev_txt}[/EVIDENCE]\n"
            'Schema: {"status":"COMPLETE|PARTIAL|NO_EVIDENCE","answer":"...",'
            '"citations":["chunk_id"],"missing_information":[]}'
        )
        if product and user_request:
            # 12/12 (demo A2): kế hoạch nhiều việc — việc tính tiền tự trả lời luôn phần giao hàng (thiếu tài liệu giao nhận nên bịa),
            # việc sau và bước tổng hợp chép theo. Mỗi việc chỉ trả lời phần của mình.
            request = own_req
            scope = ("[PHẠM VI]: USER_REQUEST chỉ là ngữ cảnh. CHỈ trả lời đúng [TASK]."
                     + ("" if request != user_request else " Các phần sau do việc khác trả lời, KHÔNG kết luận về chúng: "
                        + "; ".join(g[:160] for g in other_goals)) + "\n") if other_goals else ""
            usr = f"[USER_REQUEST]{request[:req_limit]}[/USER_REQUEST]\n" + scope + usr
        return usr, ev_txt

    own_req = own_request(user_request, task.goal, other_goals) if user_request else ""
    active_evidence = list(evidence)
    req_limit = 2500
    user, evidence_text = _build_worker_user(active_evidence, req_limit)
    num_ctx = int(getattr(provider, "effective_num_ctx", 0) or getattr(provider, "num_ctx", 0) or 4096)
    if product:
        from app.research.vanilla import _count_prompt_tokens
        prompt_cap = max(1400, num_ctx - 768)
        # chừa đúng độ dài hướng dẫn worker gắn sau (đo thật, không cố định 380: hint đã dài hơn và từng làm tràn num_ctx)
        tail = max(380, _count_prompt_tokens(PRODUCT_WORKER_HINT) + 160)
        if _count_prompt_tokens(system + "\n" + user) + tail > prompt_cap:
            # 09/12: giữ đoạn có dòng bảng khớp câu hỏi (bỏ đoạn bảng lương của NĐ 74 làm tác tử bịa số cả bảng)
            has_row = [bool(matching_table_rows(f"{task.goal} {user_request or ''}", c.text)) for c in active_evidence]
            while len(active_evidence) > 2 and _count_prompt_tokens(system + "\n" + user) + tail > prompt_cap:
                drop = next((i for i in range(len(active_evidence) - 1, 1, -1) if not has_row[i]), len(active_evidence) - 1)
                active_evidence.pop(drop)
                has_row.pop(drop)
                user, evidence_text = _build_worker_user(active_evidence, req_limit)
            if _count_prompt_tokens(system + "\n" + user) + tail > prompt_cap and user_request:
                req_limit = 1100
                user, evidence_text = _build_worker_user(active_evidence, req_limit)

    base_len = len(user)  # phần trước các khối gắn thêm (hướng dẫn, cảnh báo, gợi ý, PAL): dùng cho lần cắt cuối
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
        absent_years = missing_years(task.goal, evidence_text)
        if absent_years:  # 08/12: không gán số của năm khác cho năm được hỏi (như nhánh nhanh)
            user += (f"\n\nLƯU Ý NĂM: EVIDENCE không nhắc tới năm {', '.join(absent_years)}. Nói rõ tài liệu chưa có số liệu cho năm đó (status PARTIAL); "
                     "nếu nêu số của văn bản khác thì ghi rõ năm áp dụng của số đó.")
        user += table_row_hint(task.goal, evidence_text) + premise_hint(user_request or task.goal, evidence_text) + row_compare_hint(user_request or task.goal, evidence_text) + school_year_hint(user_request or task.goal, evidence_text) + extra_hints(user_request or task.goal, evidence_text)
        # 12/12 (demo A2): tổng tiền do việc trước tính đặt ĐẦU để không bị cắt bởi giới hạn số cặp so sánh
        user += comparison_hint(_cmp_question(own_req or task.goal, upstream), evidence_text) + case_value_hint(user_request or task.goal, evidence_text)
        if extra_hint:  # bước chọn nguồn tri thức: cho phép bổ sung kiến thức chung có nhãn
            user += "\n\n" + extra_hint
    elif reply_language in REPLY_LANGUAGE_HINT:
        user += "\n\n" + REPLY_LANGUAGE_HINT[reply_language]
    pal_known: set[str] = set()
    if product and _needs_pal_verification(task.goal, user_request):
        from app.core.answer_checks import pack_unit_hint  # 12/12: bước tính cũng phải biết đơn giá là giá một hộp/ram
        pal_ev = pack_unit_hint(user_request or task.goal, evidence_text) + "\n\n" + evidence_text
        pal_block, pal_known = await _run_pal_verification(provider, task.goal, user_request, pal_ev.strip(), metrics, upstream=upstream)
        if pal_block:
            user += pal_block

    grounded = getattr(provider, "generate_grounded", None)
    # V14: KHÔNG bật repeat_penalty ở lượt đầu vì qwen3:4b + JSON schema dễ bị trả {"answer": ""} hoặc cắt bảng `| ---`.
    extra_kw = _extra_ollama_kwargs(provider, include_reasoning=product)
    if product and extra_kw.get("include_reasoning"):
        user += '\n\n(Trường "reasoning": ghi TỐI ĐA 2-3 câu cực ngắn dưới 50 từ để kiểm tra phép tính và điều kiện, KHÔNG viết dài làm cắt mất "answer".)'
    worker_out_cap = 1400 if num_ctx >= 8192 else 1100
    if product:
        # 10/12: cắt lần cuối trên lời nhắc đầy đủ (gồm khối PAL, cảnh báo) và chừa chỗ cho câu trả lời: trước đây chỉ ước lượng
        # độ dài phần gắn sau nên lời nhắc + worker_out_cap token ra có thể vượt num_ctx (Ollama cắt âm thầm)
        from app.research.vanilla import _count_prompt_tokens
        final_cap = max(1400, num_ctx - worker_out_cap - 64)
        if _count_prompt_tokens(system + "\n" + user) > final_cap and len(active_evidence) > 2:
            tail_str = user[base_len:]
            base = user[:base_len]
            has_row = [bool(matching_table_rows(f"{task.goal} {user_request or ''}", c.text)) for c in active_evidence]
            while len(active_evidence) > 2 and _count_prompt_tokens(system + "\n" + base + tail_str) > final_cap:
                drop = next((i for i in range(len(active_evidence) - 1, 1, -1) if not has_row[i]), len(active_evidence) - 1)
                active_evidence.pop(drop)
                has_row.pop(drop)
                base, evidence_text = _build_worker_user(active_evidence, req_limit)
            user = base + tail_str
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
        cmp_q = _cmp_question(own_req or task.goal, upstream)  # chấm đúng phần việc của mình
        cond_issues = condition_conflicts(answer, cmp_q, evidence_text)
        if has_degen or eq_issues or cond_issues:
            fix_note = (
                "\n\n[SỬA LỖI TỰ ĐỘNG]: Câu trả lời trước bị lặp chuỗi ký tự vô nghĩa hoặc sai phép tính ("
                + "; ".join(eq_issues[:3])
                + "). Viết lại ngắn gọn, chính xác bằng Markdown, không lặp toán tử và dùng đúng kết quả máy tính đã cung cấp."
            ) if (has_degen or eq_issues) else ""
            if cond_issues:  # 09/12 (X07): nói thẳng hệ quả; ghi chú "sai phép tính" chung chung thì mô hình giữ kết luận cũ
                fix_note += (
                    "\n\n[BẢN NHÁP CẦN SỬA]:\n" + answer
                    + "\n\n[SỬA KẾT LUẬN]: Máy đã so sánh: " + "; ".join(cond_issues[:3])
                    + " trong EVIDENCE. Quy định chỉ áp dụng khi giá trị THỎA mọi điều kiện của dòng đó: THỎA thì kết luận CÓ, "
                    "KHÔNG THỎA thì kết luận KHÔNG và nói rõ điều kiện nào không đạt. Viết lại câu trả lời với kết luận này, giữ nguồn."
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
        still_cond = condition_conflicts(answer, cmp_q, evidence_text) if cond_issues else []
        answer = drop_foreign_conclusions(answer, user_request or "", f"{own_req} {task.goal}")
        answer = drop_invented_discounts(_format_json_answer_to_markdown(clean(answer)), f"{user_request or ''} {task.goal} {evidence_text} {upstream_text}")
        if still_cond:  # sửa một lần vẫn ngược kết quả so sánh của máy: báo thẳng cho người đọc, không để kết luận sai đứng một mình
            if status == "COMPLETE":
                status = "PARTIAL"  # 15/12 (QA-08): kết luận trái phép so của máy thì không gắn "Đủ bằng chứng"
            answer += ("\n\n> **Cần kiểm tra lại:** máy so sánh " + "; ".join(still_cond[:2])
                       + " trong tài liệu, trái với kết luận ở trên. Hãy đối chiếu đoạn nguồn.")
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


def pal_results(block: str, request: str = "") -> list[tuple[float, str, str]]:
    """Các kết quả máy TÍNH RA trong khối PAL: (giá trị, dòng công thức, tên biến). Bỏ số có sẵn trong câu hỏi và dòng gán hằng
    ("weekend_ot_rate = 2"): chỉ giữ dòng tên = biểu thức = giá trị."""
    asked: set[float] = set()
    for t in re.findall(r"\d+(?:[.,]\d+)*", request or ""):
        t = t.replace(".", "") if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t) else t.replace(".", "").replace(",", ".")
        try:
            asked.add(round(float(t), 2))
        except ValueError:
            pass
    out: list[tuple[float, str, str]] = []
    if "CHƯA XÁC THỰC" in (block or ""):  # 10/12: đầu vào không có nguồn: không ép câu trả lời chép kết quả này, bỏ phiếu ưu tiên lần có nguồn
        return out
    for ln in (block or "").splitlines():
        m = re.search(r"\(raw: (-?[\d.e+-]+)\)", ln)
        if not (ln.startswith("- ") and m):
            continue
        try:
            v = round(float(m.group(1)), 2)
        except ValueError:
            continue
        if v in asked or not re.search(r"=.*[A-Za-z_].*=", ln):
            continue
        out.append((v, re.sub(r"\s*\(raw: [^)]*\)", "", ln[2:]), ln[2:].split("=")[0].strip()))
    return out


def pal_main_line(block: str, request: str = "") -> tuple[float | None, str]:
    """Kết quả chính của khối PAL: giá trị tính ra lớn nhất, kèm dòng công thức (dòng cuối hay là dòng gán hệ số)."""
    res = pal_results(block, request)
    if not res:
        return None, ""
    v, line, _ = max(res, key=lambda r: abs(r[0]))
    return v, line


def pal_final_results(block: str, request: str = "") -> list[tuple[float, str]]:
    """Kết quả cuối của từng ý: dòng tính ra mà tên biến không được dùng lại ở dòng sau (không phải bước trung gian)."""
    res = pal_results(block, request)
    return [(v, line) for k, (v, line, name) in enumerate(res)
            if not any(re.search(rf"\b{re.escape(name)}\b", later.split("=", 1)[1]) for _, later, _ in res[k + 1:])]


def _pal_final(res: tuple[str, set[str]], request: str = "") -> float | None:
    return pal_main_line(res[0], request)[0]


async def run_pal_voted(provider, task_goal: str, user_request: str | None, evidence_text: str, metrics, upstream=None):
    """PAL bỏ phiếu: hai lần độc lập, lệch nhau thì chạy lần ba lấy đa số; ba kết quả khác nhau thì không dùng PAL.
    09/12 (X14): cùng câu hỏi, qwen3:4b lúc viết lương × năm / 2 = 30.000.000, lúc viết lương / (2 × năm) = 833.333."""
    left = lambda: int(getattr(provider, "max_calls", 99)) - int(getattr(provider, "calls", 0))
    a = await _run_pal_verification(provider, task_goal, user_request, evidence_text, metrics, upstream=upstream)
    if left() < 6:  # giữ đủ lượt gọi cho bước trả lời, sửa lỗi và ghi nguồn
        return a
    b = await _run_pal_verification(provider, task_goal, user_request, evidence_text, metrics, upstream=upstream)
    q = user_request or task_goal
    fa, fb = _pal_final(a, q), _pal_final(b, q)
    # 09/12 (X01): một lần chỉ tính ý "45 ngày", lần kia tính cả "3 tháng": lấy lần bao trọn lần kia
    va, vb = {r[0] for r in pal_results(a[0], q)}, {r[0] for r in pal_results(b[0], q)}
    if va < vb:
        a = b
    if va < vb or vb < va or fa == fb:
        # 09/12 (X01): câu hỏi hai ý "bao nhiêu" mà cả hai lần chỉ tính một ý: tính thêm một lần, lấy lần phủ nhiều ý hơn
        asks = len(re.findall(r"bao nhiêu|\bmấy\b|how (?:much|many)", q or "", re.I))
        if asks >= 2 and len(pal_final_results(a[0], q)) < asks and left() >= 5:
            c = await _run_pal_verification(provider, task_goal, user_request, evidence_text, metrics, upstream=upstream)
            if {r[0] for r in pal_results(a[0], q)} < {r[0] for r in pal_results(c[0], q)}:
                return c
        return a
    if left() < 5:
        return a
    c = await _run_pal_verification(provider, task_goal, user_request, evidence_text, metrics, upstream=upstream)
    fc = _pal_final(c, q)
    if fc is not None and fc == fa:
        return a
    if fc is not None and fc == fb:
        return b
    return a  # ba kết quả khác nhau: giữ lần đầu như trước khi có bỏ phiếu (bỏ hẳn PAL làm S3 kém đi)
