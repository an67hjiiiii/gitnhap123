import pytest
from app.ingestion import ocr_review
from app.ingestion.ocr import OcrResult


def test_review_binds_user_and_file_and_records_edits():
    preview = ocr_review.create('alice', b'file', OcrResult('[Trang 1]\n12 ngay', 'tesseract'))
    for owner, data in [('bob', b'file'), ('alice', b'other')]:
        with pytest.raises(ValueError):
            ocr_review.confirm(owner, preview['preview_id'], data, '[Trang 1]\n12 ngày')
    result, meta = ocr_review.confirm('alice', preview['preview_id'], b'file', '[Trang 1]\n12 ngày')
    assert result.text.endswith('12 ngày') and meta['ocr_edited']
    assert meta['ocr_review_status'] == 'confirmed'


def test_cannot_drop_page_markers():
    preview = ocr_review.create('a', b'f', OcrResult('[Trang 1]\nA\n[Trang 2]\nB', 'tesseract'))
    with pytest.raises(ValueError, match='OCR_REVIEW_PAGES'):
        ocr_review.confirm('a', preview['preview_id'], b'f', '[Trang 1]\nA')


def test_expired_review_is_rejected(monkeypatch):
    preview = ocr_review.create('a', b'f', OcrResult('A', 'tesseract'))
    monkeypatch.setattr(ocr_review.time, 'monotonic', lambda: float('inf'))
    with pytest.raises(ValueError, match='EXPIRED'):
        ocr_review.confirm('a', preview['preview_id'], b'f', 'A')


def test_browser_multipart_line_endings_do_not_change_page_identity():
    preview = ocr_review.create('a', b'f', OcrResult('[Trang 1]\nA\n\n[Trang 2]\nB', 'tesseract'))
    reviewed, _ = ocr_review.confirm('a', preview['preview_id'], b'f', '[Trang 1]\r\nA\r\n\r\n[Trang 2]\r\nB')
    assert 'Trang 2' in reviewed.text
