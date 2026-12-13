"""Giới hạn toàn lượt OCR; không để model/PDF treo vòng lặp phục vụ hoặc mang bí mật sang worker."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import BoundedSemaphore

from app.ingestion.ocr import OcrResult

_slots = BoundedSemaphore(2)
TIMEOUT = 240


def _run(data: bytes, kind: str, suffix: str, engine: str | None) -> OcrResult:
    if not _slots.acquire(timeout=5):
        raise RuntimeError('OCR_BUSY')
    try:
        env = {k: v for k, v in os.environ.items() if k in {
            'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'LANG', 'LC_ALL',
            'TESSERACT_CMD', 'TESSDATA_PREFIX', 'VIETOCR_WEIGHTS', 'OCR_ENGINE', 'OCR_CPU_THREADS'}}
        env.update(PYTHONUTF8='1', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2')
        request = {'data': base64.b64encode(data).decode('ascii'), 'kind': kind, 'suffix': suffix, 'engine': engine}
        try:
            process = subprocess.run([sys.executable, '-m', 'app.ingestion.ocr_worker'],
                input=json.dumps(request).encode(), capture_output=True, timeout=TIMEOUT,
                cwd=Path(__file__).resolve().parents[2], env=env,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('OCR_TIMEOUT') from exc
        if process.returncode:
            raise RuntimeError('OCR_FAILED')
        try:
            output = json.loads(process.stdout)
        except (ValueError, UnicodeError) as exc:
            raise RuntimeError('OCR_FAILED') from exc
        if 'error' in output:
            raise RuntimeError(output['error'])
        return OcrResult(**output['result'])
    finally:
        _slots.release()


def recognize_image(data: bytes, suffix='.png', *, engine=None):
    return _run(data, 'image', suffix, engine)


def recognize_pdf(data: bytes, *, engine=None):
    return _run(data, 'pdf', '.pdf', engine)
