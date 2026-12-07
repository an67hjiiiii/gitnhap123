"""Kiểm thử hồi quy cho các nhóm lỗi DS-01..DS-06 (đợt sửa 07/12/2026)."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.types import ProviderResult, RunMetrics, SourceChunk, TaskResult, Usage
from app.research.attribution import MAX_SENTENCES, attach_sources
from app.research.input_normalizer import _try_deterministic_arithmetic
from app.research.pipeline import LLMBudgetExceededError, _BudgetedProvider
from app.research.synthesizer import synthesize


def test_ds01_arithmetic_rejects_mismatched_units():
    assert _try_deterministic_arithmetic("12 ngày + 2 giờ = ?") is None
    assert _try_deterministic_arithmetic("3 tháng - 5 ngày = ?") is None
    ok = _try_deterministic_arithmetic("12 ngày phép - 2 ngày đã dùng = ?")
    assert ok is not None and "10" in ok


def test_ds02_budgeted_provider_counts_structured_calls_and_records_ctx():
    class _Inner:
        num_ctx = 4096

        async def generate(self, **kw):
            return ProviderResult(text="ok", usage=Usage(1, 1), num_ctx=4096)

        async def generate_structured(self, **kw):
            return ProviderResult(text='{"answer":"ok"}', usage=Usage(1, 1), num_ctx=8192)

    prov = _BudgetedProvider(_Inner(), max_calls=2)
    asyncio.run(prov.generate())
    asyncio.run(prov.generate_structured())
    assert prov.calls == 2
    assert prov.effective_num_ctx == 8192
    with pytest.raises(LLMBudgetExceededError):
        asyncio.run(prov.generate_structured())


def test_ds03_synthesizer_preserves_required_blocks_when_trimming():
    seen_users: list[str] = []

    class _Spy:
        num_ctx = 2048
        supports_per_call_output_tokens = True

        async def generate_structured(self, *, system: str, user: str, **kw):
            seen_users.append(user)
            return ProviderResult(text='{"answer":"Kết quả tổng hợp."}', usage=Usage(10, 10))

    long_results = [
        TaskResult(
            task_id=f"T{i}",
            domain="hr",
            status="COMPLETE",
            answer="Nội dung chi tiết quy định lao động " * 180,
            citations=[f"src_a_c000{i}"],
            source="general" if i == 1 else "documents",
        )
        for i in range(1, 4)
    ]
    asyncio.run(
        synthesize(
            _Spy(),
            "Tổng hợp quy định",
            long_results,
            RunMetrics(),
            reply_language="vi",
            max_output_tokens=600,
            revision_note="REVISION_NOTE_MUST_STAY",
            conversation_snippet="CONV_SNIPPET_MUST_STAY",
        )
    )
    assert seen_users
    prompt = seen_users[0]
    assert "REVISION_NOTE_MUST_STAY" in prompt
    assert "CONV_SNIPPET_MUST_STAY" in prompt
    assert "KNOWLEDGE SOURCES" in prompt


def test_ds04_attribution_preserves_existing_citations_on_unchecked_tail_sentences():
    cap = MAX_SENTENCES * 2
    # Tạo cap + 2 câu; câu cuối cùng đã có sẵn [src_a_c0000]
    sents = [f"Câu kiểm chứng nêu quy định rõ ràng về lao động phần thứ {chr(65 + (i % 26))}." for i in range(cap)]
    sents.append("Câu vượt giới hạn hai mươi chín không bị kiểm [src_a_c0000].")
    sents.append("Câu vượt giới hạn ba mươi giữ nguyên nguồn sẵn có [src_a_c0000].")
    answer = "\n".join(sents)
    chunk = SourceChunk(chunk_id="src_a_c0000", source_id="src_a", source_name="doc.pdf", text="quy định rõ ràng về lao động", index=0)

    class _AttrProv:
        supports_per_call_output_tokens = True

        async def generate_structured(self, *, system: str, user: str, **kw):
            import re
            nums = [int(m) for m in re.findall(r"(?m)^(\d+)\.", user)]
            return ProviderResult(
                text=json.dumps({"items": [{"sentence": n, "passages": [1]} for n in nums]}),
                usage=Usage(5, 5),
            )

    res = asyncio.run(attach_sources(_AttrProv(), answer, [chunk], RunMetrics(), "vi"))
    assert res["status"] == "ok"
    assert res["checked"] == cap
    assert "Câu vượt giới hạn ba mươi giữ nguyên nguồn sẵn có [src_a_c0000]." in res["answer"]
    assert not any("ba mươi" in u for u in res["unsourced"])


def test_ds05_skill_card_escape_prevents_html_comment_early_close():
    import re
    card = {"title": "So sánh", "note": "A --> B"}
    payload = json.dumps(card, ensure_ascii=False, separators=(",", ":"))
    marked = payload.replace(">", r"\u003e")
    assert "-->" not in marked
    msg = "Tóm tắt\n\n<!--skill-card:" + marked + "-->"
    m = re.search(r"<!--skill-card:(.*?)-->", msg, re.S)
    assert m is not None
    parsed = json.loads(m.group(1))
    assert parsed["note"] == "A --> B"


def test_ds06_current_principal_reads_x_org_space_header(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_STORAGE_BACKEND", "file")
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path))
    import app.main as main_mod

    seen = {}
    monkeypatch.setattr(main_mod, "STORAGE_BACKEND", "postgres")
    monkeypatch.setattr(main_mod, "current_user", lambda req: {"user_id": "u_test", "role": "USER"})

    class _DummyCtx:
        def __enter__(self): return object()
        def __exit__(self, *a): return False

    monkeypatch.setattr(main_mod.app.state, "session_factory", lambda: _DummyCtx(), raising=False)

    def _fake_req_member(db, uid, sid):
        seen["uid"] = uid
        seen["sid"] = sid

    monkeypatch.setattr(main_mod, "require_active_member", _fake_req_member)
    req = SimpleNamespace(query_params={}, headers={"x-org-space": "sp_probe"})
    principal = main_mod.current_principal(req)
    assert principal["space_id"] == "sp_probe"
    assert seen == {"uid": "u_test", "sid": "sp_probe"}


def test_ds08_check_conditions_does_not_promote_fabricated_threshold():
    from app.analysis.casework import check_conditions

    ev = [SourceChunk(chunk_id="src_a_c0000", source_id="src_a", source_name="hb.pdf", text="Điều kiện nhận học bổng: GPA từ 3,5 trở lên.", index=0)]

    class _BadThreshProv:
        async def generate_structured(self, **kw):
            return ProviderResult(
                text=json.dumps({
                    "conditions": [{
                        "condition": "GPA từ 3,0 trở lên",
                        "citation": "src_a_c0000",
                        "case_fact": "GPA 3,4",
                        "verdict": "MET",
                        "reason": "3,4 >= 3,0",
                    }],
                    "note": "",
                }),
                usage=Usage(5, 5),
            )

    res = asyncio.run(check_conditions(_BadThreshProv(), "Có đủ điều kiện học bổng không?", "GPA 3,4", ev))
    assert res["conditions"][0]["verdict"] == "UNKNOWN"
    assert "numbers_not_in_source" in res["conditions"][0]["flags"]
    assert res["overall"] != "ELIGIBLE"


def test_ds09_rule_risks_respects_negation_on_ai_training_ban():
    from app.analysis.domain_tools import rule_risks

    c_ban = SourceChunk(chunk_id="src_h_c0000", source_id="src_h", source_name="hd.docx", text="Bên B không được dùng dữ liệu để huấn luyện mô hình AI.", index=0)
    c_allow = SourceChunk(chunk_id="src_h_c0001", source_id="src_h", source_name="hd.docx", text="Bên B được quyền sử dụng dữ liệu khách hàng để huấn luyện mô hình AI.", index=1)
    assert rule_risks([c_ban]) == []
    risks = rule_risks([c_allow])
    assert len(risks) == 1 and risks[0]["level"] == "HIGH"


def test_ds10_value_in_handles_zero():
    from app.analysis.domain_tools import _value_in

    assert _value_in(0, "Tỷ lệ phí giao dịch áp dụng là 0%.") is True
    assert _value_in(0.0, "Mức miễn thường 0 đồng.") is True


def test_ds11_and_ds12_composer_keeps_supplemented_sources_and_caps_first_chunk():
    from app.analysis.composer import _fit_evidence, _retrieve_section_evidence

    chunks_a = [SourceChunk(chunk_id=f"src_a_c000{i}", source_id="src_a", source_name="a.pdf", text=f"Nội dung A {i}", index=i) for i in range(6)]
    chunks_b = [SourceChunk(chunk_id="src_b_c0000", source_id="src_b", source_name="b.pdf", text="Nội dung B đặc biệt", index=0)]

    class _FakePipe:
        def _retrieve_candidates(self, q, chs, *, top_k, min_score, source_ids, **kw):
            if source_ids == ["src_b"]:
                return chunks_b
            return chunks_a[:top_k]

    got = _retrieve_section_evidence(_FakePipe(), query="tổng hợp", all_chunks=chunks_a + chunks_b, source_ids=["src_a", "src_b"], top_k=6)
    assert any(c.source_id == "src_b" for c in got)

    huge = SourceChunk(chunk_id="src_a_c0000", source_id="src_a", source_name="a.pdf", text="x" * 10000, index=0)
    block, kept = _fit_evidence([huge], max_chars=1800)
    assert len(block) <= 1850
    assert len(kept) == 1 and len(kept[0].text) < 1800
