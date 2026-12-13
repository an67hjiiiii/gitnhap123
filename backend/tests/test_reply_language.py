import asyncio
from types import SimpleNamespace

from app.core.types import RunMetrics, SourceChunk
from app.research.vanilla import answer_vanilla


class CapturingProvider:
    def __init__(self):
        self.user = ""

    async def generate(self, system, user):
        self.user = user
        return SimpleNamespace(text='{"status":"COMPLETE","answer":"ok","citations":["c1"],"missing_information":[]}', usage=None)


def _run(reply_language, product=False):
    provider = CapturingProvider()
    chunk = SourceChunk(chunk_id="c1", source_id="s1", source_name="doc.md", text="Idempotency keys are kept for 24 hours.", index=0)
    metrics = RunMetrics()
    metrics.add_usage = lambda usage: None
    asyncio.run(answer_vanilla(provider, "Khóa giữ bao lâu?", [chunk], metrics, reply_language=reply_language, product=product))
    return provider.user


def test_product_chat_asks_for_structured_markdown_but_research_keeps_150_words():
    product, research = _run("vi", product=True), _run("vi")
    assert "bảng Markdown" in product and "150 từ" not in product
    assert "150 từ" in research and "bảng Markdown" not in research


def test_product_mode_adds_vietnamese_hint_at_end():
    assert _run("vi").rstrip().endswith("chunk ID.")
    assert "tiếng Việt" in _run("vi")


def test_research_condition_prompt_unchanged_without_language():
    user = _run(None)
    assert "NGÔN NGỮ" not in user and "LANGUAGE:" not in user


def _worker_and_synth(reply_language):
    from app.core.types import Task
    from app.research.synthesizer import synthesize
    from app.research.worker import execute_task
    provider = CapturingProvider()
    chunk = SourceChunk(chunk_id="c1", source_id="s1", source_name="doc.md", text="Idempotency keys are kept for 24 hours.", index=0)
    metrics = RunMetrics()
    metrics.add_usage = lambda usage: None
    result = asyncio.run(execute_task(provider, Task(task_id="T1", goal="How long are keys kept?"), [chunk], metrics, reply_language=reply_language))
    worker_user = provider.user
    asyncio.run(synthesize(provider, "Khóa giữ bao lâu?", [result], metrics, reply_language=reply_language))
    return worker_user, provider.user


def test_studio_analysis_asks_worker_and_synthesizer_for_vietnamese():
    worker_user, synth_user = _worker_and_synth("vi")
    assert "tiếng Việt" in worker_user and "tiếng Việt" in synth_user


def test_research_worker_and_synthesizer_prompts_unchanged_without_language():
    worker_user, synth_user = _worker_and_synth(None)
    for user in (worker_user, synth_user):
        assert "NGÔN NGỮ" not in user and "LANGUAGE:" not in user


class EnglishThenVietnamese:
    """Lần đầu trả lời tiếng Anh, lần viết lại trả lời tiếng Việt (demo O03, 12/12)."""
    def __init__(self):
        self.calls = 0

    async def generate_grounded(self, *, system, user, evidence_ids, **_):
        self.calls += 1
        ans = ("The maximum discount allowed is 8% as requested by the customer, according to the evidence."
               if self.calls == 1 else "Tài liệu bạn được xem không nêu trần chiết khấu; cần gửi Trưởng phòng duyệt.")
        return SimpleNamespace(text='{"status":"PARTIAL","answer":"%s","citations":["c1"],"missing_information":[]}' % ans, usage=None)


def test_product_answer_in_english_is_rewritten_in_vietnamese_once():
    provider = EnglishThenVietnamese()
    chunk = SourceChunk(chunk_id="c1", source_id="s1", source_name="qt.docx", text="Nhân viên ghi lý do và gửi Trưởng phòng.", index=0)
    metrics = RunMetrics()
    metrics.add_usage = lambda usage: None
    res = asyncio.run(answer_vanilla(provider, "Khách xin giảm 8%, em có được đồng ý không?", [chunk], metrics, reply_language="vi", product=True))
    assert provider.calls == 2 and res.answer.startswith("Tài liệu bạn được xem")


class DerivedPercentThenRefusal:
    """Lần đầu tự lập phép tính ra 75% cho câu tra trần chiết khấu, lần sửa nói tài liệu không nêu (demo A6, 12/12)."""
    def __init__(self):
        self.calls = 0

    async def generate_grounded(self, *, system, user, evidence_ids, **_):
        self.calls += 1
        ans = ("Chiết khấu tối đa là **75%**. Công thức: (1 - 5.000.000 / 20.000.000) × 100 = 75%."
               if self.calls == 1 else "Tài liệu đã dùng không nêu mức chiết khấu tối đa; đề nghị ưu đãi gửi Trưởng phòng.")
        return SimpleNamespace(text='{"status":"PARTIAL","answer":"%s","citations":["c1"],"missing_information":[]}' % ans, usage=None)


def test_lookup_percentage_derived_by_arithmetic_is_not_accepted():
    from app.core.answer_checks import derived_percents
    src = "Miễn phí giao khi tiền hàng từ 5.000.000 đồng và không quá 20 km."
    assert derived_percents("Tối đa 75%: (1 - 5.000.000 / 20.000.000) × 100 = 75%.", src + " 20 triệu") == ["75"]
    assert derived_percents("Phụ cấp 25% theo quy định.", "Phụ cấp bằng 25% mức lương.") == []
    provider = DerivedPercentThenRefusal()
    chunk = SourceChunk(chunk_id="c1", source_id="s1", source_name="gn.docx", text=src + " Đề nghị ưu đãi gửi Trưởng phòng.", index=0)
    metrics = RunMetrics()
    metrics.add_usage = lambda usage: None
    res = asyncio.run(answer_vanilla(provider, "Chiết khấu tối đa với đơn từ 5 đến 20 triệu là bao nhiêu phần trăm?", [chunk], metrics,
                                     reply_language="vi", product=True))
    assert provider.calls == 2 and "75" not in res.answer


def test_numeric_range_in_lookup_question_is_not_calc_data():
    from app.research.vanilla import is_calc_question
    assert not is_calc_question("Chiết khấu tối đa công ty cho phép với đơn từ 5 đến 20 triệu là bao nhiêu phần trăm?")
    assert is_calc_question("Đơn 5.220.000 đồng giảm 7% thì giảm bao nhiêu tiền?")
