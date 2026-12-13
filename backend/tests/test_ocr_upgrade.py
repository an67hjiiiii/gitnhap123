import io

import pytest
from PIL import Image, ImageDraw
from app.ingestion import ocr


def image_bytes():
    image = Image.new('RGB', (600, 180), 'white')
    ImageDraw.Draw(image).text((20, 50), 'OCR TEST', fill='black')
    out = io.BytesIO()
    image.save(out, format='PNG')
    return out.getvalue()


def test_unknown_engine_rejected():
    with pytest.raises(ValueError, match='OCR_ENGINE'):
        ocr.recognize_image(image_bytes(), engine='unknown')


def test_invalid_image_rejected_before_engine():
    with pytest.raises(RuntimeError, match='OCR_INVALID_IMAGE'):
        ocr.recognize_image(b'not an image')


def test_preprocess_preserves_size_and_readable_image():
    from app.ingestion.ocr_preprocess import prepare_image
    image, steps = prepare_image(image_bytes())
    assert image.width >= 600 and image.height >= 180
    assert 'opencv' in steps


def test_vietocr_missing_weights_does_not_download(monkeypatch, tmp_path):
    monkeypatch.setenv('VIETOCR_WEIGHTS', str(tmp_path / 'absent.pth'))
    status = ocr.engine_status('vietocr')
    assert status['available'] is False
    assert status['reason']


def test_pdf_over_page_limit_rejected():
    from pypdf import PdfWriter
    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(width=100, height=100)
    out = io.BytesIO()
    writer.write(out)
    with pytest.raises(RuntimeError, match='OCR_PAGE_LIMIT'):
        ocr.recognize_pdf(out.getvalue(), max_pages=2)


def test_pdf_render_whole_page(monkeypatch):
    from pypdf import PdfWriter
    from app.ingestion import page_render
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    out = io.BytesIO()
    writer.write(out)
    calls = []
    monkeypatch.setattr(page_render, '_run', lambda path, page, width: calls.append(page) or image_bytes())
    monkeypatch.setattr(ocr, 'recognize_image', lambda *a, **kw: ocr.OcrResult('Điều 1', 'tesseract', ['opencv']))
    result = ocr.recognize_pdf(out.getvalue())
    assert calls == [1]
    assert '[Trang 1]' in result.text and 'Điều 1' in result.text
    assert result.engine == 'tesseract'
    assert result.provenance()['page_count'] == 1


def test_page_metadata_survives_ocr():
    assert ocr.OcrResult('[Trang 1]\nA\n[Trang 2]\nB', 'tesseract', [], 2).provenance()['page_count'] == 2


def test_model_error_is_reported_as_ocr_error(monkeypatch):
    from app.ingestion import vietocr_engine
    monkeypatch.setattr(ocr, 'engine_status', lambda engine: {'available': True})
    monkeypatch.setattr(ocr, '_tesseract', lambda *a, **kw: 'tsv')
    def broken_model(*args):
        raise ValueError('incompatible weights')
    monkeypatch.setattr(vietocr_engine, 'recognize', broken_model)
    with pytest.raises(RuntimeError, match='OCR_FAILED'):
        ocr.recognize_image(image_bytes(), engine='vietocr')


def test_oversized_image_rejected(monkeypatch):
    from app.ingestion import ocr_preprocess
    monkeypatch.setattr(ocr_preprocess, 'MAX_PIXELS', 100)
    with pytest.raises(RuntimeError, match='OCR_IMAGE_LIMIT'):
        ocr_preprocess.prepare_image(image_bytes())


def test_transparency_becomes_white_background():
    from app.ingestion.ocr_preprocess import prepare_image
    image = Image.new('RGBA', (80, 80), (0, 0, 0, 0))
    out = io.BytesIO()
    image.save(out, 'PNG')
    result, _ = prepare_image(out.getvalue())
    assert result.getpixel((0, 0)) == 255


def test_multiframe_tiff_is_not_silently_truncated():
    from app.ingestion.ocr_preprocess import prepare_image
    out = io.BytesIO()
    Image.new('RGB', (100, 100), 'white').save(out, 'TIFF', save_all=True,
        append_images=[Image.new('RGB', (100, 100), 'black')])
    with pytest.raises(RuntimeError, match='OCR_MULTI_FRAME'):
        prepare_image(out.getvalue())


def _text_pdf(pages: int) -> bytes:
    """PDF tối thiểu có lớp chữ thật ở mọi trang (không cần OCR)."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for n in range(pages):
        stream = f"BT /F1 12 Tf 10 50 Td (Dieu {n + 1} noi dung van ban) Tj ET".encode()
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode()}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Resources << /Font << /F1 3 0 R >> >> /Contents {len(objs)} 0 R >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {pages} >>"
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, body in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n{body}\nendobj\n".encode())
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    out.write("".join(f"{o:010d} 00000 n \n" for o in offsets).encode())
    out.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()


def test_long_text_pdf_not_limited_by_ocr_page_cap():
    # Bộ luật Lao động 2019 bản PDF có chữ dài 79 trang từng bị từ chối OCR_PAGE_LIMIT dù không cần OCR trang nào
    result = ocr.recognize_pdf(_text_pdf(5), max_pages=2)
    assert result.text.count('[Trang ') == 5
    assert 'Dieu 5' in result.text
