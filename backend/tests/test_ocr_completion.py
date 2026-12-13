"""Hồi quy việc không được bỏ sót trang và dòng OCR."""
import io
from types import SimpleNamespace

import pytest
from PIL import Image
from app.ingestion import ocr


def test_mixed_pdf_keeps_text_and_reads_scan(monkeypatch):
    import pypdf
    from app.ingestion import page_render
    pages = [SimpleNamespace(extract_text=lambda: 'Nội dung gốc', images=[]),
             SimpleNamespace(extract_text=lambda: '', images=[1])]
    monkeypatch.setattr(pypdf, 'PdfReader', lambda *a, **k: SimpleNamespace(pages=pages))
    calls = []
    monkeypatch.setattr(page_render, '_run', lambda path, page, width: calls.append(page) or b'png')
    monkeypatch.setattr(ocr, 'recognize_image', lambda *a, **kw: ocr.OcrResult('Trang scan đã đọc', 'tesseract'))
    result = ocr.recognize_pdf(b'pdf')
    assert calls == [2]
    assert '[Trang 1]\nNội dung gốc' in result.text
    assert '[Trang 2]\nTrang scan đã đọc' in result.text


def test_multiframe_tiff_reads_both_pages(monkeypatch):
    out = io.BytesIO()
    Image.new('RGB', (120, 120), 'white').save(out, 'TIFF', save_all=True, append_images=[Image.new('RGB', (120, 120), 'black')])
    monkeypatch.setattr(ocr, '_recognize_single_image', lambda data, engine: ocr.OcrResult('Nội dung trang', engine))
    result = ocr.recognize_image(out.getvalue(), '.tiff')
    assert result.pages == 2
    assert '[Trang 1]' in result.text and '[Trang 2]' in result.text


def test_unreadable_scan_does_not_return_partial_document(monkeypatch):
    import pypdf
    from app.ingestion import page_render
    monkeypatch.setattr(pypdf, 'PdfReader', lambda *a, **k: SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: '', images=[1])]))
    monkeypatch.setattr(page_render, '_run', lambda *a: b'png')
    monkeypatch.setattr(ocr, 'recognize_image', lambda *a, **kw: ocr.OcrResult('', 'tesseract'))
    with pytest.raises(RuntimeError, match='OCR_PAGE_UNREADABLE'):
        ocr.recognize_pdf(b'pdf')


def test_handwriting_line_detection_works_without_tesseract_words(monkeypatch, tmp_path):
    from PIL import ImageDraw
    from app.ingestion import vietocr_engine
    image = Image.new('RGB', (600, 180), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 400, 45), fill='black')
    draw.rectangle((20, 90, 400, 115), fill='black')
    model = tmp_path / 'weights.pth'; model.write_bytes(b'fixture')
    monkeypatch.setattr(vietocr_engine, 'weights_path', lambda: model)
    monkeypatch.setattr(vietocr_engine, '_predictor', lambda *a: SimpleNamespace(predict=lambda image: 'Dòng đã đọc'))
    result = vietocr_engine.recognize(image, 'level\ttext\n')
    assert result.splitlines() == ['Dòng đã đọc', 'Dòng đã đọc']


def test_two_columns_have_separate_reading_regions():
    from PIL import ImageDraw
    from app.ingestion.ocr_preprocess import column_regions
    image = Image.new('L', (1800, 1000), 255); draw = ImageDraw.Draw(image)
    for y in (100, 300, 500):
        draw.rectangle((80, y, 650, y+40), fill=0)
        draw.rectangle((1050, y, 1700, y+40), fill=0)
    left, right = column_regions(image)
    assert left[2] <= right[0] and left[2] < 1050 and right[0] > 650
