import json
import subprocess
from types import SimpleNamespace
import pytest
from app.ingestion import ocr_bounded


def test_timeout_is_explicit_and_releases_capacity(monkeypatch):
    def timeout(*a, **kw): raise subprocess.TimeoutExpired('ocr', 240)
    monkeypatch.setattr(ocr_bounded.subprocess, 'run', timeout)
    for _ in range(3):
        with pytest.raises(RuntimeError, match='OCR_TIMEOUT'):
            ocr_bounded.recognize_image(b'png')


def test_worker_does_not_receive_app_secrets(monkeypatch):
    monkeypatch.setenv('OCR_TEST_SECRET', 'must-not-reach-worker')
    def run(*args, **kwargs):
        assert 'OCR_TEST_SECRET' not in kwargs['env']
        return SimpleNamespace(returncode=0, stdout=json.dumps({'result': {'text': 'A', 'engine': 'tesseract'}}).encode())
    monkeypatch.setattr(ocr_bounded.subprocess, 'run', run)
    assert ocr_bounded.recognize_image(b'png').text == 'A'
