import pytest

from app.core.answer_checks import apply_calc, run_safe_calc_script, unsupported_numbers
from app.research.attribution import split_answer
from app.research.synthesizer import _EN_META_LEAK


def test_long_calc_expression_over_200_chars():
    expr = (
        "Tổng chi phí: [[= 35964000 + 13200000 + 29597400 + "
        "(4850000 * 16 * (1 - 0.05)) * (1 + 0.05) * (1 + 0.10) + "
        "65000 * 180 * (1 + 0.08) + 3200000 * (1 + 0.08) + "
        "220000 * 180 * (1 - 0.12) * (1 + 0.10) + 3450000 * 4 + "
        "280000 * 6 + 6500000 + 12000000 ]] VNĐ"
    )
    assert len(expr) >= 250
    out = apply_calc(expr)
    assert "[[=" not in out
    assert "252.312.800" in out


def test_emi_and_compound_interest_exponent_over_20():
    emi_expr = "EMI: [[= 600000000 * (0.096/12) * (1 + 0.096/12)**36 / ((1 + 0.096/12)**36 - 1) ]] VNĐ"
    out = apply_calc(emi_expr)
    assert "[[=" not in out
    assert "19.247.829,39" in out

    env, errs = run_safe_calc_script("i = 0.096 / 12\nemi = 600000000 * i * ((1 + i) ** 120) / (((1 + i) ** 120) - 1)")
    assert errs == []
    assert abs(float(env["emi"]) - 7796741.50) < 1.0


def test_complex_bare_equations_compound_and_emi():
    ans_compound = "Tổng số tiền nhận được (A) = 500.000.000 * (1 + 0,072 / 4) ^ (4 * 3)"
    out1 = apply_calc(ans_compound)
    assert "619.360.265,79" in out1

    ans_emi = "Số tiền phải trả cố định mỗi tháng (EMI): 600000000 * (0.096/12) * (1 + 0.096/12)^36 / ((1 + 0.096/12)^36 - 1)"
    out2 = apply_calc(ans_emi)
    assert "19.247.829,39" in out2


def test_intermediate_value_not_flagged_as_unsupported():
    src = "Vốn gốc 500.000.000 VNĐ, lãi suất 7,2%/năm, ghép lãi 4 kỳ/1 năm trong 3 năm."
    ans = "A = 500.000.000 * (1 + 0,072 / 4) ^ (4 * 3) = 500.000.000 * (1 + 0,018) ^ 12"
    bad = unsupported_numbers(ans, src)
    assert "0.018" not in bad


def test_attribution_skips_pure_calculation_lines():
    body = (
        "Thành tiền = 180 * 145.000 = 26.100.000 VNĐ.\n"
        "Phí dịch vụ = 26.100.000 * 5% = 1.305.000 VNĐ.\n"
        "Tiệc trà áp dụng cho 180 khách mời theo hợp đồng."
    )
    rows = split_answer(body)
    checked = [p.text for row in rows for p in row if p.check]
    assert len(checked) == 1
    assert "180 khách mời" in checked[0]


def test_synthesizer_detects_mid_answer_english_scratchpad_leak():
    leaked = "Tổng quỹ đã nhận = 140.000.000 VNĐ\nWait, this is a problem — let me recalculate based on the data provided"
    assert _EN_META_LEAK.search(leaked) is not None


def test_variable_substitution_and_junk_cleanup():
    from app.core.answer_checks import clean
    raw = "Tổng số tiền nhận được (A) = 500.000.000 * (1 + 0.072 / 4) ^ (4 * 3)\nTổng tiền lãi thu được = A - 500.000.000"
    out = apply_calc(raw)
    assert "619.360.265,79" in out
    assert "119.360.265,79" in out

    dirty = "Kết quả: 19.247.829,39 VNĐ (từ T1, T2, T3) (citations=đoạn 4)"
    cleaned = clean(dirty)
    assert "(từ T1" not in cleaned
    assert "citations=" not in cleaned


def test_amend_label_leak_removed_only_outside_drafting_requests():
    from app.research.synthesizer import _AMEND_LABEL_LEAK, _AMEND_REQUEST
    text = "Điều khoản sửa đổi đề xuất 1/2: Tiền lương làm thêm giờ được tính như sau:"
    assert _AMEND_LABEL_LEAK.sub(r"\1", text) == "Tiền lương làm thêm giờ được tính như sau:"
    assert _AMEND_LABEL_LEAK.sub(r"\1", "### **Mục đề xuất 2**: Nghỉ phép") == "### Nghỉ phép"
    assert not _AMEND_REQUEST.search("Tiền lương làm thêm giờ của giảng viên hợp đồng là bao nhiêu?")
    assert _AMEND_REQUEST.search("Soạn điều khoản sửa đổi hợp đồng lao động")


def _ot_result():
    from app.core.types import TaskResult
    return TaskResult(task_id="T1", domain="hr", status="COMPLETE", answer="10 giờ ngày thường: **865.384,62** [src_1_c0]",
                      citations=["src_1_c0"], evidence_ids=["src_1_c0"], computed_numbers=["208", "57692.31", "865384.62"])


def _synth_with(replies):
    import asyncio
    from app.core.types import RunMetrics, Usage
    from app.providers.base import ProviderResult
    from app.research import synthesizer

    class P:
        supports_per_call_output_tokens = True
        calls = 0

        async def generate_structured(self, *, system, user, **kw):
            P.calls += 1
            return ProviderResult(text='{"answer": "' + replies[min(P.calls, len(replies)) - 1] + '"}', usage=Usage(1, 1))
    out = asyncio.run(synthesizer.synthesize(P(), "Tiền làm thêm 10 giờ?", [_ot_result()], RunMetrics(), reply_language="vi", max_output_tokens=700))
    return out, P.calls


def test_synth_that_rewrites_verified_number_is_retried_with_the_number():
    out, calls = _synth_with(["Làm thêm 10 giờ: 6.923.070 đồng [src_1_c0].", "Làm thêm 10 giờ: 865.384,62 đồng [src_1_c0]."])
    assert calls == 2 and "865.384,62" in out and "6.923.070" not in out


def test_synth_that_keeps_dropping_verified_number_falls_back_to_task_answers():
    out, calls = _synth_with(["Làm thêm 10 giờ: 6.923.070 đồng [src_1_c0]."])
    assert calls == 2 and "865.384,62" in out and "6.923.070" not in out


def test_synth_keeping_verified_number_is_not_retried():
    out, calls = _synth_with(["Làm thêm 10 giờ: 865.384,62 đồng [src_1_c0]."])
    assert calls == 1
