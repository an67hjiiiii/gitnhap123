"""Kiểm thử đơn vị cho gói nâng cấp trí tuệ đa lĩnh vực V14:
- Chống rò JSON thô khi cắt ở trường reasoning & chuyển JSON mảng/đối tượng thành Markdown sạch.
- Chống lặp số nhẩm sai sau [[= ... ]] (apply_calc_with_values).
- Miễn trừ timestamp video/giờ và thang điểm rubric trong unsupported_numbers.
- Nhận diện doc_bound cho sách nấu ăn, công thức, CV, JD, runbook, log.
- Bảo toàn bao phủ đa tài liệu (_ensure_source_coverage cho 1 JD + 4 CV) & bất biến nghiên cứu hybrid=product_mode.
- Synthesizer không trả JSON rỗng {"answer": ""} và không cắt cụt bảng Markdown tại | ---.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.core.answer_checks import (
    _GENERIC_ACRONYMS,
    apply_calc_with_values,
    is_creative_or_advisory_task,
    unsupported_numbers,
)
from app.core.structured_output import parse_answer_json
from app.core.types import RunMetrics, SourceChunk, TaskResult, Usage
from app.research.knowledge_source import doc_bound
from app.research.pipeline import _ensure_source_coverage
from app.research.product_intents import is_simple_project_question
from app.research.synthesizer import synthesize
from app.research.worker import _format_json_answer_to_markdown


def test_parse_answer_json_handles_truncated_reasoning_without_raw_json_leak():
    truncated = '{\n  "reasoning": "Bước 1: Tôi đang suy luận rất dài về câu hỏi này nhưng bị cắt trước khi tới answer'
    parsed = parse_answer_json(truncated)
    assert parsed["answer"] == ""
    assert "model output truncated in reasoning" in parsed["missing_information"]


def test_format_json_answer_to_markdown_converts_raw_worker_json():
    raw_arr = '[{"phần": "Phần 1", "trọng số": "15%"}, {"phần": "Phần 2", "trọng số": "20%"}]'
    md = _format_json_answer_to_markdown(raw_arr)
    assert "**phần**: Phần 1" in md
    assert "**trọng số**: 20%" in md
    assert not md.lstrip().startswith("[")


def test_apply_calc_strips_trailing_hallucinated_equation_and_exempts_timestamps():
    raw = "Đơn giá: [[= 2490000 * (1 - 18%) ]] VNĐ = 2.037.600 VNĐ/chiếc; tổng 60 chiếc: [[= 2490000 * (1 - 18%) * 60 ]] = 122,256,000 VNĐ."
    fixed, vals = apply_calc_with_values(raw)
    assert "**2.041.800**" in fixed
    assert "**122.508.000**" in fixed
    assert "2.037.600" not in fixed
    assert "122,256,000" not in fixed
    assert "2041800" in vals

    script_ans = "Mốc 0:00–0:35 cảnh quay văn phòng; mở cửa 07:00; đánh giá 8.5/10 và 4/5."
    bad = unsupported_numbers(script_ans, "Pin 14 ngày, giá 2.490.000 VNĐ.")
    assert "35" not in bad and "8.5" not in bad


def test_doc_bound_creative_task_and_generic_acronyms():
    assert doc_bound("Theo sách nấu ăn đã gửi, công thức món Bò Wellington gồm gì?") is True
    assert doc_bound("Dựa vào CV và JD đã tải lên, chọn ứng viên phù hợp nhất") is True
    assert doc_bound("Đọc log sự cố và runbook vận hành") is True
    assert is_creative_or_advisory_task("Xây dựng kịch bản TikTok 60 giây dựa trên brief") is True
    assert is_creative_or_advisory_task("Lập thực đơn 2 ngày an toàn cho bệnh nhân") is True
    assert {"CTA", "CV", "JD", "SEV", "AMOLED"}.issubset(_GENERIC_ACRONYMS)
    assert is_simple_project_question("Xây dựng kịch bản video TikTok 60 giây giới thiệu sản phẩm", ["marketing"]) is False


def test_ensure_source_coverage_includes_all_five_hr_docs():
    jd = SourceChunk("s0_c0", "s0", "jd_senior_backend.md", "Senior Backend JD Python PostgreSQL", 0)
    cv1 = SourceChunk("s1_c0", "s1", "cv_nguyen_minh_an.md", "Nguyen Minh An 5 nam Python", 0)
    cv2 = SourceChunk("s2_c0", "s2", "cv_tran_thu_ha.md", "Tran Thu Ha 6 nam K8s", 0)
    cv3 = SourceChunk("s3_c0", "s3", "cv_le_quoc_bao.md", "Le Quoc Bao 1 nam PHP", 0)
    cv4 = SourceChunk("s4_c0", "s4", "cv_pham_gia_huy.md", "Pham Gia Huy TOEIC 520", 0)
    all_c = [jd, cv1, cv2, cv3, cv4]
    trace: dict = {}
    out = _ensure_source_coverage(
        "Đối chiếu toàn bộ 4 CV ứng viên với JD Senior Backend",
        [jd, cv1, cv2],
        all_c,
        top_k=4,
        trace=trace,
    )
    out_sids = {c.source_id for c in out}
    assert out_sids == {"s0", "s1", "s2", "s3", "s4"}
    assert set(trace.get("source_coverage_pinned") or ()) == {"s3_c0", "s4_c0"}


def test_synthesizer_recovers_from_empty_json_or_table_cutoff():
    class _FakeProv:
        supports_per_call_output_tokens = True
        effective_num_ctx = 8192

        def __init__(self, seq):
            self.seq = list(seq)
            self.idx = 0

        async def generate_structured(self, **kwargs):
            txt = self.seq[min(self.idx, len(self.seq) - 1)]
            self.idx += 1
            return SimpleNamespace(text=txt, usage=Usage(10, 10))

    r1 = TaskResult("T1", "hr", "COMPLETE", "Ứng viên An đạt 5 năm Python [s1_c0].", ["s1_c0"], ["s1_c0"], [])
    r2 = TaskResult("T2", "hr", "COMPLETE", "Ứng viên Bảo bị loại vì 1 năm PHP [s3_c0].", ["s3_c0"], ["s3_c0"], [])

    # Trường hợp 1: lượt 1 trả {"answer": ""}, lượt 2 trả đầy đủ
    p1 = _FakeProv(['{\n  "answer": ""\n}', '{"answer": "### Kết quả\\nAn phù hợp, Bảo bị loại [s1_c0] [s3_c0]."}'])
    ans1 = asyncio.run(synthesize(p1, "So sánh CV", [r1, r2], RunMetrics(), reply_language="vi", max_output_tokens=1600))
    assert '"answer": ""' not in ans1
    assert "An phù hợp" in ans1

    # Trường hợp 2: cả 2 lượt đều cắt ở `| ---` -> fallback dựng sạch từ valid_results
    p2 = _FakeProv(['{"answer": "| Kênh | ROAS |\\n| ---"}', '{"answer": "| Kênh | ROAS |\\n|---|---"}'])
    ans2 = asyncio.run(synthesize(p2, "Lập bảng", [r1, r2], RunMetrics(), reply_language="vi", max_output_tokens=1600))
    assert not ans2.rstrip().endswith("| ---")
    assert "Ứng viên An" in ans2 and "Ứng viên Bảo" in ans2


def test_clean_and_strip_degeneration_preserve_markdown_tables():
    from app.core.answer_checks import clean, detect_degeneration

    table_md = (
        "### Bảng so sánh 4 ứng viên\n\n"
        "| Tiêu chí | Nguyễn Minh An | Trần Thu Hà | Lê Quốc Bảo | Phạm Gia Huy |\n"
        "|------------------|----------------|-------------|-------------|--------------|\n"
        "| Kinh nghiệm | 5 năm | 6 năm | 1 năm 2 tháng | 4.5 năm |\n"
        "| Lương | 45 triệu | 62 triệu (vượt trần) | 22 triệu | 40 triệu |\n"
    )
    assert detect_degeneration(table_md) is False
    cleaned = clean(table_md)
    assert "| 5 năm | 6 năm |" in cleaned
    assert "| 45 triệu | 62 triệu" in cleaned

    real_loop = "Kết quả: " + ("lặp lại " * 7)
    assert detect_degeneration(real_loop) is True


def test_pipeline_hybrid_research_invariant_preserved():
    src = Path(r"d:\CAP1-tich-hop\backend\app\research\pipeline.py").read_text(encoding="utf-8")
    assert src.count("hybrid=product_mode") == 4
    assert "hybrid=True" not in src
