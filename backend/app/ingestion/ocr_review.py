"""Phiếu OCR tạm gắn người dùng và SHA tệp; xác nhận đúng tệp trước khi nhập."""
from dataclasses import asdict
import hashlib
import re
import secrets
import time
from threading import Lock
from app.ingestion.ocr import OcrResult

_lock = Lock()
_items = {}
TTL = 900


def create(owner: str, data: bytes, result: OcrResult) -> dict:
    now = time.monotonic()
    with _lock:
        for key in list(_items):
            if _items[key]['expires'] < now:
                del _items[key]
        if len(_items) >= 32 or sum(len(v['data']) for v in _items.values()) + len(data) > 64_000_000:
            raise RuntimeError('OCR_BUSY')
        key = secrets.token_urlsafe(24)
        _items[key] = {'owner': owner, 'hash': hashlib.sha256(data).hexdigest(), 'data': data, 'result': result, 'expires': now + TTL}
    return {'preview_id': key, **asdict(result), 'expires_in': TTL}


def original(owner: str, key: str) -> bytes:
    with _lock:
        item = _items.get(key)
        if not item or item['owner'] != owner or item['expires'] < time.monotonic():
            raise ValueError('OCR_REVIEW_EXPIRED')
        return item['data']


def page_png(data: bytes, page: int) -> bytes:
    import io
    import tempfile
    from pathlib import Path
    if b'%PDF' in data[:1024]:  # chuẩn PDF cho phép vài byte trước đầu tệp (CV từ TopCV có ký tự xuống dòng)
        from app.ingestion.page_render import _run
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'preview.pdf'
            path.write_bytes(data)
            return _run(str(path), page, 1400)
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(data)) as image:
        if not 1 <= page <= getattr(image, 'n_frames', 1):
            raise ValueError('OCR_REVIEW_PAGES')
        image.seek(page-1)
        rendered = ImageOps.exif_transpose(image).convert('RGB')
        rendered.thumbnail((1400, 2000))
        out = io.BytesIO()
        rendered.save(out, 'PNG')
        return out.getvalue()


def confirm(owner: str, key: str, data: bytes, text: str) -> tuple[OcrResult, dict]:
    if not text.strip() or len(text) > 1_000_000:
        raise ValueError('OCR_REVIEW_INVALID')
    with _lock:
        item = _items.get(key)
        if not item or item['expires'] < time.monotonic() or item['owner'] != owner or item['hash'] != hashlib.sha256(data).hexdigest():
            raise ValueError('OCR_REVIEW_EXPIRED')
        result = item['result']
        markers = lambda value: [line.strip() for line in value.splitlines() if re.fullmatch(r'\[Trang \d+\]', line.strip())]
        if markers(text) != markers(result.text):
            raise ValueError('OCR_REVIEW_PAGES')
        text = '\n'.join(text.splitlines())
        machine = '\n'.join(result.text.splitlines())
        metadata = {'ocr_review_status': 'confirmed', 'ocr_reviewed_by': owner,
                    'ocr_machine_text_sha256': hashlib.sha256(machine.encode()).hexdigest(), 'ocr_edited': machine != text,
                    'ocr_reviewed_text_sha256': hashlib.sha256(text.encode()).hexdigest()}
        return OcrResult(**{**asdict(result), 'text': text}), metadata
