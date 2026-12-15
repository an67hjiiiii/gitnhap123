"""Kiểm thử API Trang `Soạn thảo AI` đa tài liệu vận hành bởi đội 11 Agent thật."""

from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.composer import build_router
from app.core.types import SourceChunk


class _ComposerFakeProvider:
    """Giả lập mô hình cục bộ trả JSON có cấu trúc cho dàn ý, biên soạn mục và viết lại mục."""

    def __init__(self, *, inject_bad_cite: bool = False, inject_bad_num: bool = False) -> None:
        self.inject_bad_cite = inject_bad_cite
        self.inject_bad_num = inject_bad_num

    async def generate_structured(self, *, system: str, user: str, response_schema: dict, max_output_tokens: int = 800):
        props = response_schema.get("properties") or {}
        if "sections" in props:
            payload = {
                "title": "Báo cáo tổng hợp chính sách nhân sự & ngân sách 2026",
                "sections": [
                    {"title": "Tình hình doanh thu và ngân sách", "guidance": "Tổng hợp doanh thu và lợi nhuận quý 4."},
                    {"title": "Chính sách nhân sự và nghỉ phép", "guidance": "Tổng hợp phụ cấp ăn trưa và ngày nghỉ phép năm."},
                ],
            }
        else:
            cites = ["src_hr_c0001", "src_fin_c0001"]
            if self.inject_bad_cite:
                cites.append("src_fake_c9999")
            content = "Theo tài liệu nguồn, phụ cấp ăn trưa là 1.500.000 VNĐ/tháng, nghỉ phép năm 12 ngày; doanh thu đạt 18.000 triệu VNĐ."
            if self.inject_bad_num:
                content += " Ngoài ra ngân sách thưởng dự kiến 999.999 triệu VNĐ."
            if "Chuyển đổi toàn bộ nội dung của mục này thành bảng Markdown" in system:
                content = "| Hạng mục | Giá trị |\n| --- | --- |\n| Phụ cấp ăn trưa | 1.500.000 VNĐ |\n| Phép năm | 12 ngày |"
            payload = {
                "content": content,
                "citations": cites,
                "missing_info": [],
            }
        return SimpleNamespace(
            text=json.dumps(payload, ensure_ascii=False),
            usage=SimpleNamespace(total_tokens=180),
        )


class _DummyPipeline:
    def __init__(self, chunks: list[SourceChunk]) -> None:
        self._chunks = chunks
        self.candidate_index = None
        self.source_store = SimpleNamespace(
            list_sources=lambda: [
                {"source_id": sid, "source_name": next(c.source_name for c in chunks if c.source_id == sid)}
                for sid in dict.fromkeys(c.source_id for c in chunks)
            ],
            chunks=lambda source_ids=None: [
                c for c in self._chunks if source_ids is None or c.source_id in source_ids
            ],
        )

    def _retrieve_candidates(self, query, chunks, top_k=6, min_score=0.0, source_ids=None, **kwargs):
        filtered = [c for c in chunks if source_ids is None or c.source_id in source_ids]
        return filtered[:top_k]


def _make_client(*, inject_bad_cite: bool = False, inject_bad_num: bool = False) -> TestClient:
    app = FastAPI()
    chunks = [
        SourceChunk(
            chunk_id="src_hr_c0001",
            source_id="src_hr",
            source_name="Quy_Che_Nhan_Su_2026.docx",
            index=0,
            text="Điều 5: Phụ cấp ăn trưa là 1.500.000 VNĐ/tháng và nhân viên chính thức được nghỉ phép năm 12 ngày.",
        ),
        SourceChunk(
            chunk_id="src_fin_c0001",
            source_id="src_fin",
            source_name="Bao_Cao_Tai_Chinh_Q4.xlsx",
            index=0,
            text="Doanh thu thuần quý 4 đạt 18.000 triệu VNĐ, lợi nhuận trước thuế đạt 6.000 triệu VNĐ.",
        ),
    ]
    router = build_router(
        current_user=lambda request: {"user_id": "usr_test", "role": "USER"},
        owner_pipeline=lambda user: _DummyPipeline(chunks),
        session_factory=lambda: None,
        provider_factory=lambda: _ComposerFakeProvider(
            inject_bad_cite=inject_bad_cite,
            inject_bad_num=inject_bad_num,
        ),
    )
    app.include_router(router)
    return TestClient(app)


def test_composer_templates_returns_six_standard_plus_custom() -> None:
    client = _make_client()
    res = client.get("/api/studio/composer/templates")
    assert res.status_code == 200
    data = res.json()
    ids = [t["id"] for t in data["templates"]]
    assert ids[:6] == ["briefing", "announcement", "comparison", "plan", "report", "compliance"] and ids[-1] == "custom" and len(ids) == 18
    assert all(t["group"] and t["layout"] in ("numbered", "letter", "petition") for t in data["templates"])
    assert len(data["tones"]) == 3
    specialist_ids = {a["agent_id"] for a in data["specialists"]}
    assert {"integrator", "analyst", "software", "business", "marketing", "hr", "finance", "education"} <= specialist_ids


def test_letter_frame_is_not_written_twice() -> None:
    from app.analysis.composer import strip_letter_frame
    body = "Em có 6 tháng bán văn phòng phẩm.\n\nEm gửi kèm hồ sơ."
    assert strip_letter_frame(f"Kính gửi Phòng Kinh doanh, công ty OQ Office,\n\n{body}\n\nTrân trọng,\nNguyễn Minh An") == body
    assert strip_letter_frame(body) == body
    assert strip_letter_frame("Kính gửi anh chị,") == "Kính gửi anh chị,"  # không để mục trống


def test_letter_keeps_one_pronoun() -> None:
    from app.analysis.composer import keep_em_pronoun
    assert keep_em_pronoun("Tôi đã bán hàng, giúp tôi hiểu khách.", "Giới thiệu em theo CV") == "Em đã bán hàng, giúp em hiểu khách."
    assert keep_em_pronoun("Tôi đã bán hàng.", "Xem lại báo cáo") == "Tôi đã bán hàng."


def test_letter_drops_sentence_already_written_in_previous_section() -> None:
    from app.analysis.composer import drop_repeated_sentences
    before = "Với kinh nghiệm làm cộng tác viên bán hàng tại cửa hàng văn phòng phẩm trong 6 tháng, em đã tư vấn khách và ghi đơn hàng."
    keep = "Em xin một buổi phỏng vấn để trao đổi thêm về công việc của phòng Kinh doanh."
    assert drop_repeated_sentences(f"{before} {keep}", before) == keep
    assert drop_repeated_sentences(keep, before) == keep


def test_composer_outline_assigns_office_pack_agents() -> None:
    client = _make_client()
    res = client.post(
        "/api/studio/composer/outline",
        json={
            "source_ids": ["src_hr", "src_fin"],
            "template_id": "report",
            "instruction": "Tổng hợp tình hình tài chính và phúc lợi nhân sự",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["title"]
    assert len(body["sections"]) == 2
    assert body["sections"][0]["agent_id"] == "finance"
    assert body["sections"][1]["agent_id"] == "hr"


def test_composer_generate_streams_sections_and_validates_citations_and_numbers() -> None:
    client = _make_client(inject_bad_cite=True, inject_bad_num=True)
    res = client.post(
        "/api/studio/composer/generate",
        json={
            "title": "Báo cáo tổng hợp 2026",
            "template_id": "report",
            "tone": "formal",
            "instruction": "Tổng hợp số liệu tài chính và nhân sự",
            "source_ids": ["src_hr", "src_fin"],
            "sections": [
                {"id": "sec_1", "title": "Tài chính quý 4", "guidance": "Nêu doanh thu và lợi nhuận", "agent_id": "finance"},
                {"id": "sec_2", "title": "Chính sách nhân sự", "guidance": "Nêu phụ cấp và phép năm", "agent_id": "hr"},
            ],
        },
    )
    assert res.status_code == 200
    events = [json.loads(line) for line in res.text.strip().splitlines() if line.strip()]
    types = [e["type"] for e in events]
    assert types[0] == "session_start"
    assert types[-1] == "session_done"
    done_sections = [e["section"] for e in events if e["type"] == "section_done"]
    assert len(done_sections) == 2

    sec1 = done_sections[0]
    assert sec1["agent_id"] == "finance"
    assert "src_fake_c9999" not in sec1["citations"]
    assert set(sec1["citations"]) <= {"src_hr_c0001", "src_fin_c0001"}
    assert "999999" in sec1["unsupported_numbers"]
    assert sec1["status"] == "PARTIAL"
    assert sec1["warnings"]


def test_composer_generate_rejects_unauthorized_source_id() -> None:
    client = _make_client()
    res = client.post(
        "/api/studio/composer/generate",
        json={
            "title": "Test",
            "template_id": "briefing",
            "tone": "concise",
            "source_ids": ["src_not_allowed"],
            "sections": [{"id": "sec_1", "title": "Mục 1", "guidance": ""}],
        },
    )
    assert res.status_code == 404


def test_composer_rewrite_section_table_mode() -> None:
    client = _make_client()
    res = client.post(
        "/api/studio/composer/rewrite-section",
        json={
            "doc_title": "Báo cáo 2026",
            "section_id": "sec_1",
            "section_title": "Phúc lợi nhân sự",
            "current_content": "Phụ cấp ăn trưa là 1.500.000 VNĐ/tháng và nghỉ phép 12 ngày.",
            "mode": "table",
            "tone": "concise",
            "agent_id": "hr",
            "source_ids": ["src_hr"],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "table"
    assert "| Hạng mục | Giá trị |" in body["content"]
    # mô hình giả không đóng vai Reviewer: chưa đối chiếu được thì không được ghi "Đủ căn cứ"
    assert body["status"] == "PARTIAL" and any("Reviewer" in w for w in body["warnings"])
    assert body["citations"] == ["src_hr_c0001"]


def test_composer_one_click_generate_auto_plans_outline_when_sections_empty() -> None:
    client = _make_client()
    res = client.post(
        "/api/studio/composer/generate",
        json={
            "title": "",
            "template_id": "report",
            "tone": "formal",
            "instruction": "Soạn báo cáo tổng hợp tài chính Q4 và phúc lợi nhân sự",
            "source_ids": ["src_hr", "src_fin"],
            "sections": [],
        },
    )
    assert res.status_code == 200
    events = [json.loads(line) for line in res.text.strip().splitlines() if line.strip()]
    types = [e["type"] for e in events]
    assert types[0] == "outline_thinking"
    assert "outline_ready" in types
    assert "session_start" in types
    assert types[-1] == "session_done"
    done_sections = [e["section"] for e in events if e["type"] == "section_done"]
    assert len(done_sections) == 2


def test_composer_strips_inline_chunk_tags_and_duplicate_numbers() -> None:
    from app.analysis.composer import _clean_section_title, _strip_inline_chunk_tags

    assert _clean_section_title("1. Tóm tắt điều hành") == "Tóm tắt điều hành"
    assert _clean_section_title("Mục 2: So sánh 3 NCC") == "So sánh 3 NCC"
    assert _clean_section_title("III. Kiến nghị") == "Kiến nghị"

    cleaned = _strip_inline_chunk_tags(
        "NCC A giá 1,48 tỷ (src_9f8a1234_c0001, src_7b6c5432_c0002) và bảo hành 24 tháng [`src_9f8a1234_c0003`]. Tham chiếu `src_9f8a1234`."
    )
    assert "src_" not in cleaned
    assert "()" not in cleaned and "[]" not in cleaned
    assert "1,48 tỷ" in cleaned and "24 tháng" in cleaned


def test_composer_add_section_endpoint() -> None:
    client = _make_client()
    res = client.post(
        "/api/studio/composer/add-section",
        json={
            "doc_title": "Báo cáo tổng hợp 2026",
            "template_id": "report",
            "tone": "formal",
            "instruction": "Bổ sung phân tích phúc lợi",
            "section_title": "3. Phân tích rủi ro ngân sách",
            "section_guidance": "Đối chiếu ngân sách đã duyệt",
            "agent_id": "finance",
            "source_ids": ["src_hr", "src_fin"],
            "existing_titles": ["Tóm tắt điều hành", "Phúc lợi nhân sự"],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["section_id"].startswith("sec_")
    assert body["title"] == "Phân tích rủi ro ngân sách"
    assert body["agent_id"] == "finance"
    assert body["content"]


def test_academic_docx_with_native_ooxml_chart_and_toc() -> None:
    import io
    import zipfile
    from xml.etree import ElementTree as ET
    from docx import Document
    from app.analysis.reading import markdown_to_docx

    md = """# Đánh giá lựa chọn nhà cung cấp máy chủ 2026

## 1. Bảng so sánh 3 nhà cung cấp

| Nhà cung cấp | Giá (tỷ VNĐ) | Giao hàng (ngày) | Bảo hành (tháng) |
|---|---:|---:|---:|
| Sao Việt (NCC A) | 1,48 | 25 | 24 |
| Hải Đăng (NCC B) | 1,29 | 55 | 12 |
| Minh Quang (NCC C) | 1,56 | 18 | 36 |
| Tổng cộng | 4,33 | 98 | 72 |

## 2. Kết luận đề xuất

Đề xuất chọn **Minh Quang (NCC C)** hoặc **Sao Việt (NCC A)** theo tiêu chí nội bộ.
"""
    raw = markdown_to_docx(
        md,
        {
            "mode": "academic",
            "org": "Trường Đại học Duy Tân",
            "unit": "Khoa Công nghệ Thông tin",
            "kind": "tieu_luan",
            "title": "Đánh giá lựa chọn nhà cung cấp máy chủ 2026",
            "advisor": "ThS. Lê Văn Tịnh",
            "signer": "Nhóm C1SE.27",
            "place": "Đà Nẵng",
            "include_charts": True,
        },
    )
    assert len(raw) > 2500

    with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
        names = set(zf.namelist())
        assert "word/document.xml" in names
        assert "word/footer1.xml" in names
        assert "word/settings.xml" in names
        assert "word/charts/chart1.xml" in names
        # Mọi file XML trong gói .docx đều hợp lệ chuẩn XML
        for xml_name in names:
            if xml_name.endswith(".xml") or xml_name.endswith(".rels"):
                ET.fromstring(zf.read(xml_name))
        chart_xml = zf.read("word/charts/chart1.xml").decode("utf-8")
        assert "Sao Việt (NCC A)" in chart_xml
        assert "1.48" in chart_xml
        assert "Tổng cộng" not in chart_xml  # Đã tự loại dòng tổng khỏi biểu đồ

        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "MỤC LỤC" in doc_xml
        assert "Bảng 1" in doc_xml
        assert "Biểu đồ 1" in doc_xml
        assert 'w:left="1701"' in doc_xml  # Lề trái 3.0cm chuẩn học thuật

    # Kiểm chứng python-docx mở được hoàn toàn bình thường
    parsed_doc = Document(io.BytesIO(raw))
    assert len(parsed_doc.tables) >= 2  # Khung bìa + Bảng 1





def test_composer_keeps_evidence_inside_model_window() -> None:
    from app.analysis.composer import _fit_evidence, evidence_budget_chars

    budget = evidence_budget_chars(SimpleNamespace(num_ctx=4096), 1100)
    assert budget < 5500
    chunks = [SourceChunk(chunk_id=f"src_a_c{i:04d}", source_id="src_a", source_name="a.md", index=i, text="x" * 1500) for i in range(8)]
    block, kept = _fit_evidence(chunks, budget)
    assert len(block) <= budget + 400 and 1 <= len(kept) < 8
    assert all(c.chunk_id in block for c in kept)


def test_composer_truncated_json_never_lands_on_paper() -> None:
    from app.analysis.composer import _extract_section_payload

    text, _cites, missing = _extract_section_payload(None, '{"content": "Nghỉ phép 12 ngày.\\nPhụ cấp 1.500.000 đồng')
    assert text == "Nghỉ phép 12 ngày.\nPhụ cấp 1.500.000 đồng" and missing
    assert _extract_section_payload(None, '{"citations": []')[0] == ""


def test_composer_pick_sources_by_request() -> None:
    client = _make_client()
    pick = lambda q: client.post("/api/studio/composer/pick-sources", json={"instruction": q}).json()["source_ids"]
    assert pick("phụ cấp ăn trưa và nghỉ phép năm của nhân viên")[0] == "src_hr"
    assert pick("doanh thu thuần và lợi nhuận trước thuế")[0] == "src_fin"
    assert pick("") == []


def test_composer_user_details_are_not_flagged_as_invented() -> None:
    client = _make_client(inject_bad_num=True)
    body = {"title": "t", "template_id": "proposal", "source_ids": ["src_hr", "src_fin"],
            "sections": [{"id": "s1", "title": "Chi phí", "guidance": ""}]}
    def status(extra):
        lines = client.post("/api/studio/composer/generate", json={**body, **extra}).text.strip().splitlines()
        return next(json.loads(x) for x in lines if '"section_done"' in x)["section"]["unsupported_numbers"]
    assert status({}) and not status({"details": {"budget": "999.999 triệu VNĐ"}})


def test_composer_check_section_never_changes_text_and_flags_numbers() -> None:
    client = _make_client()
    res = client.post("/api/studio/composer/check-section", json={
        "section_title": "Phụ cấp", "content": "Phụ cấp ăn trưa là 7.700.000 VNĐ/tháng.", "source_ids": ["src_hr"]})
    assert res.status_code == 200 and "content" not in res.json()
    assert res.json()["status"] != "COMPLETE" and res.json()["unsupported_numbers"]


def test_composer_rewrite_text_rejects_new_numbers() -> None:
    client = _make_client()  # mô hình giả luôn trả 1.500.000…
    body = {"text": "Phụ cấp ăn trưa theo quy chế.", "mode": "shorten", "source_ids": ["src_hr"]}
    assert client.post("/api/studio/composer/rewrite-text", json=body).status_code == 422
    ok = client.post("/api/studio/composer/rewrite-text", json={**body, "context": "1.500.000 12 18.000 4"})
    assert ok.status_code == 200 and "1.500.000" in ok.json()["text"]
    assert client.post("/api/studio/composer/rewrite-text", json={**body, "source_ids": ["src_khac"]}).status_code == 404


def test_composer_splits_inline_bullets() -> None:
    from app.analysis.composer import _split_inline_bullets

    assert _split_inline_bullets("Lưu ý: • Một • Hai") == "Lưu ý:\n\n- Một\n- Hai"
    assert _split_inline_bullets("Câu thường, không có gạch.") == "Câu thường, không có gạch."


def test_composer_auto_sources_skip_replaced_version() -> None:
    from app.analysis.composer import drop_replaced

    def ch(sid, text):
        return SourceChunk(chunk_id=f"{sid}_c0001", source_id=sid, source_name=f"{sid}.md", index=0, text=text)
    chunks = [ch("cu", "QUYẾT ĐỊNH\nSố: 05/2024/QĐ-MA\nĐiều 1. Nghỉ phép 12 ngày."),
              ch("moi", "QUYẾT ĐỊNH\nSố: 12/2026/QĐ-MA\nĐiều 1. Nghỉ phép 14 ngày.\nQuyết định này thay thế Quyết định số 05/2024/QĐ-MA.")]
    assert drop_replaced(["moi", "cu"], chunks, "viết thông báo nghỉ phép", "announcement") == ["moi"]
    assert drop_replaced(["moi", "cu"], chunks, "so sánh hai bản", "comparison") == ["moi", "cu"]


def test_invented_date_is_rewritten_once_and_only_cleaner_draft_kept(monkeypatch) -> None:
    calls: list[str] = []
    original = _ComposerFakeProvider.generate_structured

    async def with_date(self, *, system, user, response_schema, max_output_tokens=800):
        res = await original(self, system=system, user=user, response_schema=response_schema, max_output_tokens=max_output_tokens)
        if "content" in (response_schema.get("properties") or {}):
            calls.append(user)
            data = json.loads(res.text)
            data["content"] += " Xin được được trao đổi." if "BẢN NHÁP TRƯỚC" in user else " Áp dụng từ ngày 15/05/2024."
            res.text = json.dumps(data, ensure_ascii=False)
        return res

    monkeypatch.setattr(_ComposerFakeProvider, "generate_structured", with_date)
    res = _make_client().post("/api/studio/composer/generate", json={
        "title": "Thông báo", "template_id": "announcement", "instruction": "Thông báo phụ cấp", "source_ids": ["src_hr"],
        "sections": [{"id": "s1", "title": "Quyền lợi", "guidance": "Nêu phụ cấp"}]})
    done = next(e for e in map(json.loads, res.text.strip().splitlines()) if e["type"] == "section_done")["section"]
    assert "15/05/2024" not in done["content"] and done["unsupported_identifiers"] == []
    assert "Xin được trao đổi" in done["content"]
    assert len(calls) == 2 and "15/05/2024" in calls[1]
