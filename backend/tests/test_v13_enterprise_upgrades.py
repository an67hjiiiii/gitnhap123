"""Kiểm thử hồi quy cho gói nâng cấp kiến trúc V13: Slide-Boundary Chunking, Locator Pinning, Multi-Aspect Retrieval,
Decoding Guard, Reasoning-First Schema và Sandboxed PAL Verification/Simulation Engine."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from app.core.answer_checks import (
    check_equation_consistency,
    clean,
    detect_degeneration,
    run_safe_calc_script,
    strip_degeneration,
)
from app.core.types import RunMetrics, SourceChunk, Task, Usage
from app.providers.ollama import OllamaProvider
from app.research.pipeline import ResearchPipeline, _extract_quick_aspects, _task_subqueries
from app.retrieval.hybrid import continue_articles, extract_query_locators, fuse, headings, match_chunk_locators, tokens
from app.retrieval.text import make_chunks


def test_slide_boundary_chunking_keeps_slides_separate_and_tags_provenance():
    slide_doc = (
        "[Slide 1]\nIntroduction to Architecture\nCourse overview.\n\n"
        "[Slide 6]\n9s\n99.99% (4-nines) 52 minutes/year\n\n"
        "[Slide 36]\nCalculating System Availability\n1 - ((100%-99%) x (100%-99%)) = 99.99% (3.65 hours a year!!)"
    )
    chunks = make_chunks("Lecture 7 - Availability.pdf", slide_doc, max_chars=1200)
    assert len(chunks) == 3
    assert chunks[0].provenance["page_numbers"] == [1]
    assert chunks[1].provenance["page_numbers"] == [6]
    assert chunks[2].provenance["page_numbers"] == [36]
    assert "page:36" in chunks[2].provenance["locator_tags"]
    assert "Slide 36" in (chunks[2].provenance.get("section_heading") or "")


def test_extract_locators_and_pin_in_fuse_plus_multi_strong_bm25_fix():
    locs = extract_query_locators("Đối chiếu Slide 6 với Slides 35-36 và Điều 14")
    assert ("page", "6") in locs
    assert ("page", "35") in locs
    assert ("page", "36") in locs
    assert ("article", "14") in locs
    assert "page_6" in tokens("Kiểm tra Slide 6")
    assert "Slide 36" in headings("[Slide 36]\nCalculating System Availability\n...")

    s6 = SourceChunk("s7_c05", "s7", "L7.pdf", "[Slide 6]\n99.99% 52 minutes/year", 5, provenance={"page_numbers": [6], "locator_tags": ["page:6"]})
    s36 = SourceChunk("s7_c35", "s7", "L7.pdf", "[Slide 36]\n3.65 hours a year!!", 35, provenance={"page_numbers": [36], "locator_tags": ["page:36"]})
    noise = [SourceChunk(f"s7_n{i}", "s7", "L7.pdf", f"[Slide {10+i}]\nAvailability availability availability system system", 10 + i) for i in range(6)]
    out, trace = fuse("Đối chiếu Slide 6 và Slide 36", noise + [s6, s36], [c.chunk_id for c in noise], top_k=4)
    out_ids = {c.chunk_id for c in out}
    assert s6.chunk_id in out_ids and s36.chunk_id in out_ids
    assert set(trace["locator_pinned"]) >= {s6.chunk_id, s36.chunk_id}

    # Sửa bug STRONG_BM25: phải cứu được tối đa 2 chunk mạnh (top_k=4 -> top_k//2=2), không bị chunk sau ghi đè chunk trước
    k1 = SourceChunk("k1", "sk", "d.md", "tinh nhat quan eventual consistency unicorn_alpha", 0)
    k2 = SourceChunk("k2", "sk", "d.md", "tinh nhat quan eventual consistency unicorn_alpha", 1)
    n_vec = [SourceChunk(f"v{i}", "sv", "d.md", f"doan van ban chung chung {i}", i) for i in range(6)]
    out_b, _ = fuse("unicorn_alpha eventual consistency", n_vec + [k1, k2], [c.chunk_id for c in n_vec], top_k=4)
    assert {k1.chunk_id, k2.chunk_id} <= {c.chunk_id for c in out_b}


def test_same_page_continue_articles_and_multi_aspect_subqueries():
    p1 = SourceChunk("s1_c0", "s1", "L.pdf", "[Slide 30]\nPart 1 of slide 30", 0, provenance={"page_numbers": [30]})
    p2 = SourceChunk("s1_c1", "s1", "L.pdf", "[Slide 30]\nPart 2 of slide 30 with Schedulability Model details", 1, provenance={"page_numbers": [30]})
    cont = continue_articles([p1], [p1, p2])
    assert [c.chunk_id for c in cont] == ["s1_c0", "s1_c1"]

    t = Task(
        task_id="T1",
        goal="So sánh 3 loại hình công ty và TOGAF",
        evidence_needs=["Product-oriented companies", "Enterprise companies", "Service-based companies", "TOGAF vs Software Architecture"],
    )
    sqs = _task_subqueries(t, "So sánh 3 loại công ty")
    assert len(sqs) >= 4
    q_aspects = _extract_quick_aspects("Phân biệt 3 kiểu arrival pattern; nêu 4 đầu vào Queueing Model và Schedulability Model")
    assert len(q_aspects) >= 2


def test_degeneration_equation_check_and_sandboxed_pal_engine():
    bad_txt = "downtime = 24 * 365 * (1 / 720)*100*100*100*100*100*100*100"
    assert detect_degeneration(bad_txt) is True
    assert "*100*100" not in strip_degeneration(bad_txt)
    assert "*100*100" not in clean(bad_txt)

    eq_bad = check_equation_consistency("Thời gian hoàn thành = 40 + 10 + 4 = 80 ms và 20 + 20 = 40 ms.")
    assert len(eq_bad) == 1 and "80" in eq_bad[0]

    # Chạy thật bài toán Q1 Series-Parallel + Q6 Round-Robin mô phỏng trong sandbox AST
    q1_script = (
        "a_node1 = 990 / (990 + 10)\n"
        "a1 = 1 - (1 - a_node1)**2\n"
        "a2 = 1 - (1 - 0.99)**3\n"
        "a3 = 0.999 * 0.999\n"
        "a_sys = a1 * a2 * a3\n"
        "down_hrs = (1 - a_sys) * 365 * 24\n"
        "down_mins = down_hrs * 60\n"
        "down_260 = 0.0001 * 260 * 8 * 60\n"
    )
    env, errs = run_safe_calc_script(q1_script)
    assert errs == []
    assert abs(env["a_sys"] - 0.99790020) < 1e-6
    assert abs(env["down_hrs"] - 18.3942) < 1e-2
    assert abs(env["down_260"] - 12.48) < 1e-6

    q6_script = (
        "servers = [0, 0, 0]\n"
        "out = []\n"
        "for call_idx in range(4):\n"
        "    s = call_idx % 3\n"
        "    servers[s] = servers[s] + 1\n"
        "    out = out + [servers[s]]\n"
    )
    env6, errs6 = run_safe_calc_script(q6_script)
    assert errs6 == []
    assert env6["out"] == [1, 1, 1, 2]

    # Sandbox phải chặn tuyệt đối import, private attribute và lũy thừa khổng lồ
    for evil in ("import os", "x = ().__class__", "x = 2**999999"):
        _, bad_e = run_safe_calc_script(evil)
        assert bad_e


def test_ollama_provider_reasoning_first_and_repeat_penalty_optional():
    prov = OllamaProvider(model="qwen3:4b")
    captured = {}

    class _FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": '{"reasoning":"ok","status":"COMPLETE","answer":"ok","citations":["c1"],"missing_information":[]}'}, "prompt_eval_count": 10, "eval_count": 5}

    class _FakeClient:
        async def post(self, url, json=None):
            captured.append_payload = json
            return _FakeResp()

    async def run_check():
        payloads = []

        class _Client:
            is_closed = False

            async def post(self, url, json=None):
                payloads.append(json)
                return _FakeResp()

        import app.providers.ollama as om
        orig = om._async_client
        om._async_client = lambda t: _Client()
        try:
            await prov.generate_grounded(system="sys", user="u", evidence_ids=["c1"])
            await prov.generate_grounded(system="sys", user="u", evidence_ids=["c1"], repeat_penalty=1.15, include_reasoning=True)
        finally:
            om._async_client = orig
        return payloads

    p_old, p_new = asyncio.run(run_check())
    assert "repeat_penalty" not in p_old["options"]
    assert "reasoning" not in p_old["format"]["properties"]
    assert p_new["options"]["repeat_penalty"] == 1.15
    assert list(p_new["format"]["properties"].keys())[0] == "reasoning"
