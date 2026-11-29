"""Regression tests cho các lỗi phát hiện trong đợt kiểm thử toàn diện đa vai trò 2026-11-28."""
from __future__ import annotations

from types import SimpleNamespace

from app.analysis.insights import quality_report


def _chunk(text: str, source_name: str, index: int = 0):
    return SimpleNamespace(chunk_id=f"src_test_c{index:04d}", source_id="src_test", source_name=source_name, index=index, text=text)


def test_quality_report_does_not_flag_clean_excel_or_csv_as_low_text_scan():
    """Bảng tính tài chính .xlsx/.csv sạch chứa nhiều số và dấu | không được báo giả 'có thể là bản scan'."""
    excel_text = "\n".join([
        "## Sheet: KetQua_KinhDoanh_Q4",
        "Chi tieu | Thang 10 | Thang 11 | Thang 12 | Tong Q4",
        "Doanh thu thuan (trieu VND) | 5500 | 6000 | 6500 | 18000",
        "Chi phi Cloud GPU (trieu VND) | 450 | 500 | 550 | 1500",
        "Chi phi Marketing (trieu VND) | 750 | 800 | 850 | 2400",
        "Loi nhuan truoc thue (trieu VND) | 1800 | 2000 | 2200 | 6000",
        "Bien loi nhuan (%) | 32.7% | 33.3% | 33.8% | 33.3%",
        "Google Search Ads | 900 | 4320 | 4.80x | 400000 | 5.4%",
        "LinkedIn B2B Ads | 600 | 2460 | 4.10x | 750000 | 4.0%",
        "Facebook Meta Ads | 550 | 1210 | 2.20x | 620000 | 1.8%",
        "TikTok Short Video | 350 | 490 | 1.40x | 920000 | 1.0%",
    ] * 4)
    report = quality_report([_chunk(excel_text, "02_Bao_Cao_Tai_Chinh_Q4_2025.xlsx")], [])
    codes = [i["code"] for i in report["issues"]]
    assert "low_text" not in codes, f"Excel sạch không được báo low_text: {report['issues']}"


def test_quality_report_still_flags_garbled_non_tabular_scan():
    """Văn bản không phải bảng tính bị rác ký tự / bản scan hỏng vẫn phải bị cảnh báo low_text."""
    garbled = ("### %%% @@@ 12345 !!! --- === *** $$$ " * 25).strip()
    report = quality_report([_chunk(garbled, "scan_hong.pdf")], [])
    codes = [i["code"] for i in report["issues"]]
    assert "low_text" in codes, f"Bản scan rác phải bị cảnh báo low_text: {report['issues']}"


def test_reply_language_detection_multilingual_and_no_diacritics():
    """Nhận diện đúng tiếng Anh, Pháp, Nhật, Hàn, Trung và tiếng Việt không dấu, không nhầm dấu tiếng Pháp sang tiếng Việt."""
    from app.research.pipeline import reply_language_of

    assert reply_language_of("How many annual leave days do employees get? Reply concisely in English.") == "en"
    assert reply_language_of("Répondez en français : quel est le chiffre d'affaires net au T4 2025 ?") == "fr"
    assert reply_language_of("Quel est le bénéfice avant impôt au T4 2025 ?") == "fr"
    assert reply_language_of("VietCore AIの2026年のSLA稼働率を日本語で教えてください。") == "ja"
    assert reply_language_of("2026년 SLA 가동률은 얼마인가요?") == "ko"
    assert reply_language_of("nv chinh thuc lam du 8 nam dc bnhiu ngay phep nam v b?") == "vi"
    assert reply_language_of("Doanh thu thuần Quý IV/2025 là bao nhiêu?") == "vi"


def test_product_help_handles_natural_social_and_identity_without_rag():
    """Câu chào/cảm ơn tự nhiên và hỏi danh tính trả lời ngay, không ép chạy RAG hay lộ mã nội bộ."""
    from app.research.product_intents import product_help_response

    r_intro = product_help_response("Xin chào, bạn là ai và bạn có thể giúp tôi làm những việc gì?")
    assert r_intro is not None and r_intro[0] == "identity" and "OrchestrIQ Studio" in r_intro[1]
    assert "General_KNOWLEDGE_ANSWERER" not in r_intro[1]

    r_thanks = product_help_response("Chào bạn, cảm ơn bạn đã hỗ trợ hôm nay nhé!")
    assert r_thanks is not None and r_thanks[0] == "thanks"

    r_en = product_help_response("Hello, who are you and what can you do?")
    assert r_en is not None and r_en[0] == "identity" and "OrchestrIQ Studio" in r_en[1]

    # Câu hỏi nghiệp vụ thật tuyệt đối không bị bắt nhầm là xã giao
    assert product_help_response("Chào bạn, doanh thu thuần Quý IV/2025 là bao nhiêu?") is None


def test_library_question_with_overview_and_real_previews():
    """Hỏi kho có những tệp nào và nội dung chính gì trả đúng danh sách đầy đủ + preview thật."""
    from app.research.product_intents import is_library_question, library_answer

    assert is_library_question("Trong kho tài liệu hiện tại của tôi đang có những tệp nào và mỗi tệp nói về nội dung chính gì?")
    assert not is_library_question("Tài liệu nào nói về nghỉ phép năm?")
    out = library_answer(
        [{"source_id": "s1", "source_name": "Bao_Cao.xlsx", "chunk_count": 3, "doc_type": "other"}],
        {"other": "Khác"},
        previews={"s1": "Doanh thu Q4/2025 đạt 18.000 triệu VNĐ"},
    )
    assert "1 tài liệu" in out and "Bao_Cao.xlsx" in out and "18.000 triệu" in out


def test_cjk_hybrid_folding_preserves_embedded_ascii_tokens():
    """Ký tự tiếng Nhật bao quanh từ khóa ASCII ('2026年のSLA（Uptime）') không được dính thành 1 chuỗi rác."""
    from app.retrieval.hybrid import fold, tokens

    folded = fold("VietCore AIの2026年のSLA稼働率（Uptime）")
    toks = tokens("VietCore AIの2026年のSLA稼働率（Uptime）")
    assert "2026" in folded and "sla" in toks and "uptime" in toks


def test_multi_turn_follow_up_detects_reference_email_request_over_110_chars():
    """Lượt 4 yêu cầu viết email dựa vào 'hai con số vừa rồi' (>110 ký tự) vẫn nối tiếp đúng chuỗi chủ đề lượt 1-2."""
    from app.research.conversation_context import build_conversation_context, resolve_follow_up

    ctx = build_conversation_context({
        "messages": [
            {"message_id": "m1", "role": "USER", "content": "Doanh thu thuần Quý IV/2025 của VietCore AI là bao nhiêu?"},
            {"message_id": "m2", "role": "ASSISTANT", "content": "Doanh thu thuần Q4/2025 là 18.000 triệu VNĐ."},
            {"message_id": "m3", "role": "USER", "content": "Còn lợi nhuận trước thuế quý đó thì sao?"},
            {"message_id": "m4", "role": "ASSISTANT", "content": "Lợi nhuận trước thuế Q4/2025 là 6.000 triệu VNĐ."},
            {"message_id": "m5", "role": "USER", "content": "Tính giúp tôi biên lợi nhuận trước thuế dựa trên hai con số vừa rồi."},
            {"message_id": "m6", "role": "ASSISTANT", "content": "Biên lợi nhuận trước thuế là 33,33%."},
        ]
    })
    q4 = "Dựa vào hai con số vừa rồi, hãy viết giúp tôi một đoạn email ngắn 4 dòng, trang trọng gửi Ban Giám đốc để báo cáo nhanh."
    fu = resolve_follow_up(q4, ctx)
    assert fu is not None
    assert "Doanh thu thuần" in fu and "lợi nhuận trước thuế" in fu
    assert "18.000" in ctx.recent_turns_snippet() and "6.000" in ctx.recent_turns_snippet()


def test_vanilla_non_vietnamese_prompt_does_not_force_vietnamese():
    """Khi reply_language='en' hoặc 'fr', system prompt không được ép trả lời tiếng Việt."""
    import asyncio
    from app.core.types import RunMetrics, SourceChunk
    from app.research.vanilla import answer_vanilla

    class Cap:
        def __init__(self):
            self.system = ""
            self.user = ""

        async def generate(self, system, user):
            self.system, self.user = system, user
            return SimpleNamespace(text='{"status":"COMPLETE","answer":"14 days","citations":["c1"],"missing_information":[]}', usage=None)

    cap = Cap()
    chunk = SourceChunk(chunk_id="c1", source_id="s1", source_name="doc.md", text="Nghỉ phép 12 ngày.", index=0)
    m = RunMetrics()
    m.add_usage = lambda u: None
    res = asyncio.run(answer_vanilla(cap, "How many leave days?", [chunk], m, reply_language="en", product=True))
    assert "strictly in English" in cap.system
    assert "in Vietnamese by default" not in cap.system
    assert "Sources: [c1]" in res.answer

