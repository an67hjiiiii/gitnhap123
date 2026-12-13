"""API thật trong TestClient; kho file tạm, không mở PostgreSQL/Qdrant thật."""
import os
import tempfile
import io

_root = tempfile.mkdtemp(prefix='ocr-api-')
os.environ.update({'PYTHON_DOTENV_DISABLED': '1', 'APP_STORAGE_BACKEND': 'file',
                  'APP_DATA_DIR': _root, 'RUNS_DIR': _root + '/runs', 'SOURCE_FILES_DIR': _root + '/files',
                  'PROVIDER': 'fake', 'VECTOR_BACKEND': 'disabled', 'EMBEDDING_BACKEND': 'hash'})

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app import main
from app.ingestion.ocr import OcrResult


@pytest.fixture
def client():
    c = TestClient(main.app)
    c.post('/api/auth/register', json={'username': 'ocr_api', 'password': 'fixture-only-123'})
    assert c.post('/api/auth/login', json={'identifier': 'ocr_api', 'password': 'fixture-only-123'}).status_code == 200
    return c


def png():
    out = io.BytesIO()
    Image.new('RGB', (600, 200), 'white').save(out, 'PNG')
    return out.getvalue()


def test_ocr_requires_login():
    c = TestClient(main.app)
    assert c.post('/api/ocr-image', files={'file': ('a.png', png())}).status_code == 401


def test_selected_engine_and_provenance(client, monkeypatch):
    called = []
    monkeypatch.setattr(main, 'recognize_image', lambda *a, **kw: called.append(kw['engine']) or OcrResult('12 ngày', 'tesseract', ['opencv']))
    response = client.post('/api/ocr-image', files={'file': ('a.png', png())}, data={'ocr_engine': 'tesseract'})
    assert response.status_code == 200
    assert called == ['tesseract']
    assert response.json()['provenance']['ocr'] == 'tesseract'


def test_unknown_engine_is_422(client):
    assert client.post('/api/ocr-image', files={'file': ('a.png', png())}, data={'ocr_engine': 'garbage'}).status_code == 422


def test_empty_text_is_explicit_error(client, monkeypatch):
    monkeypatch.setattr(main, 'recognize_image', lambda *a, **kw: OcrResult('', 'tesseract'))
    response = client.post('/api/ocr-image', files={'file': ('a.png', png())})
    assert response.status_code == 422 and response.json()['detail'] == 'OCR_NO_TEXT'


def test_invalid_bytes_are_422(client):
    response = client.post('/api/ocr-image', files={'file': ('bad.png', b'broken')})
    assert response.status_code == 422 and response.json()['detail'] == 'OCR_INVALID_IMAGE'


def test_upload_stores_engine_provenance(client, monkeypatch):
    monkeypatch.setattr(main, 'recognize_image', lambda *a, **kw: OcrResult('Hồ sơ cần giải quyết trong 12 ngày làm việc.', 'tesseract', ['opencv']))
    response = client.post('/api/sources/file', files={'file': ('source.png', png())}, data={'ocr_engine': 'tesseract'})
    assert response.status_code == 200
    assert response.json()['provenance']['ocr'] == 'tesseract'
    assert response.json()['provenance']['ocr_preprocessing'] == ['opencv']


def test_unavailable_engine_does_not_switch(client, monkeypatch):
    def fail(*args, **kw):
        raise RuntimeError('OCR_UNAVAILABLE: thiếu mô hình')
    monkeypatch.setattr(main, 'recognize_image', fail)
    response = client.post('/api/ocr-image', files={'file': ('a.png', png())}, data={'ocr_engine': 'vietocr'})
    assert response.status_code == 422 and response.json()['detail'] == 'OCR_UNAVAILABLE'


def test_preview_edit_and_confirm_stores_review_provenance(client, monkeypatch):
    monkeypatch.setattr(main, 'recognize_image', lambda *a, **kw: OcrResult('Thời hạn 12 ngay.', 'tesseract'))
    preview = client.post('/api/ocr-preview', files={'file': ('sample.png', png())}).json()
    assert 'preview_id' in preview
    response = client.post('/api/sources/file', files={'file': ('sample.png', png())},
        data={'ocr_preview_id': preview['preview_id'], 'ocr_text': 'Thời hạn 12 ngày.'})
    assert response.status_code == 200
    provenance = response.json()['provenance']
    assert provenance['ocr_review_status'] == 'confirmed' and provenance['ocr_edited']


def test_preview_does_not_index_and_forged_confirmation_is_rejected(client, monkeypatch):
    monkeypatch.setattr(main, 'recognize_image', lambda *a, **kw: OcrResult('Chưa xác nhận', 'tesseract'))
    before = client.get('/api/sources').json()['sources']
    assert client.post('/api/ocr-preview', files={'file': ('sample.png', png())}).status_code == 200
    assert client.get('/api/sources').json()['sources'] == before
    assert client.post('/api/sources/file', files={'file': ('sample.png', png())}, data={'ocr_text': 'giả'}).status_code == 422


def test_preview_original_requires_owner(client, monkeypatch):
    monkeypatch.setattr(main, 'recognize_image', lambda *a, **kw: OcrResult('Chữ', 'tesseract'))
    preview = client.post('/api/ocr-preview', files={'file': ('sample.png', png())}).json()
    url = f"/api/ocr-preview/{preview['preview_id']}/pages/1"
    assert client.get(url).status_code == 200
    other = TestClient(main.app)
    assert other.get(url).status_code == 401
    other.post('/api/auth/register', json={'username': 'ocr_other', 'password': 'fixture-only-123'})
    other.post('/api/auth/login', json={'identifier': 'ocr_other', 'password': 'fixture-only-123'})
    assert other.get(url).status_code == 404
