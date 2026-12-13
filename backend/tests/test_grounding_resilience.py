"""Kiểm API Kiểm chứng bằng dữ liệu cô lập, không DB hoặc Ollama thật."""
import asyncio
import json
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import analysis
from app.core.types import SourceChunk


class Provider:
    def __init__(self, *, slow=False, broken=False, match=True):
        self.calls = 0
        self.slow, self.broken, self.match = slow, broken, match
        self.cancelled = False

    async def generate_structured(self, **kwargs):
        self.calls += 1
        if self.broken:
            raise RuntimeError('fixture provider unavailable')
        if self.slow:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        return SimpleNamespace(text=json.dumps({'items':[{'sentence':1,'passages':[1] if self.match else []}]}))


def client(answer, source, provider):
    chunk = SourceChunk('src_aaaaaaaa_c0001', 'src_aaaaaaaa', 'fixture.md', source, 0)
    run = {'answer':answer, 'events':[{'stage':'vanilla_retrieval','selected':[chunk.chunk_id]}]}
    pipe = SimpleNamespace(run_store=SimpleNamespace(get=lambda rid:run if rid=='fixture' else None),
                           source_store=SimpleNamespace(chunk=lambda _:asdict(chunk)))
    app = FastAPI()
    app.include_router(analysis.build_router(current_user=lambda _: {'user_id':'fixture'},
        owner_pipeline=lambda _:pipe, session_factory=lambda:None, provider_factory=lambda:provider))
    return TestClient(app)


def check(api):
    reply = api.post('/api/studio/grounding', json={'run_id':'fixture'})
    assert reply.status_code == 200
    return reply.json()


@pytest.mark.parametrize('expected,actual', [('3','9'), ('0','1'), ('8','6')])
def test_wrong_single_digit_is_never_promoted_even_if_model_agrees(expected, actual):
    template = 'Hồ sơ cần được xử lý trong {} ngày làm việc kể từ ngày tiếp nhận.'
    result = check(client(template.format(actual), template.format(expected), Provider()))
    assert result['counts']['supported'] == 0
    assert actual in result['sentences'][0]['missing_numbers']


def test_matching_number_stays_supported_without_model():
    text = 'Hồ sơ cần được xử lý trong 3 ngày làm việc kể từ ngày tiếp nhận.'
    p = Provider()
    result = check(client(text, text, p))
    assert result['counts']['supported'] == 1
    assert p.calls == 0
    assert result['model_status'] == 'not_needed'


def test_model_timeout_returns_lexical_result_and_cancels_call(monkeypatch):
    monkeypatch.setattr(analysis, 'GROUNDING_MODEL_TIMEOUT_SECONDS', 0.02)
    p = Provider(slow=True)
    result = check(client('Khách hàng được phép đổi trả khi phát hiện hàng hư hỏng.',
                          'Damaged products may be returned by the customer.', p))
    assert result['model_status'] == 'timeout'
    assert result['counts']['supported'] == 0
    assert p.calls == 1 and p.cancelled


def test_model_error_returns_lexical_result():
    result = check(client('Khách hàng được phép đổi trả khi phát hiện hàng hư hỏng.',
                          'Damaged products may be returned by the customer.', Provider(broken=True)))
    assert result['model_status'] == 'unavailable'
    assert result['counts']['supported'] == 0


def test_unmatched_sentences_do_not_trigger_single_sentence_retries():
    p = Provider(match=False)
    result = check(client('Khách hàng được phép đổi trả khi phát hiện hàng hư hỏng.',
                          'Damaged products may be returned by the customer.', p))
    assert p.calls == 1
    assert result['model_status'] == 'completed'


def test_cross_language_match_reports_model_method():
    result = check(client('Khách hàng được phép đổi trả khi phát hiện hàng hư hỏng.',
                          'Damaged products may be returned by the customer.', Provider()))
    assert result['counts']['supported'] == 1
    assert result['sentences'][0]['by'] == 'model'
    assert result['model_status'] == 'completed'


def test_lexical_match_is_not_reported_as_model():
    source = 'Quy trình xử lý hồ sơ cần kiểm tra và phê duyệt đầy đủ thông tin khách hàng.'
    answer = 'Cần kiểm tra đầy đủ thông tin khách hàng và phê duyệt hồ sơ theo quy trình xử lý.'
    p = Provider()
    result = check(client(answer, source, p))
    assert result['counts']['supported'] == 1
    assert p.calls == 0
    assert result['sentences'][0]['by'] == 'lexical'
    assert result['model_status'] == 'not_needed'


def test_missing_run_remains_404():
    api = client('fixture', 'fixture', Provider())
    assert api.post('/api/studio/grounding', json={'run_id':'missing'}).status_code == 404


def test_calculation_fallback_cannot_hide_wrong_single_digit():
    p = Provider(match=False)
    result = check(client('Công thức tính thưởng là 100 × 9 đồng mỗi ngày.',
                          'Công thức tính thưởng là 100 × 3 đồng mỗi ngày.', p))
    assert result['counts']['supported'] == 0
    assert '9' in result['sentences'][0]['missing_numbers']
