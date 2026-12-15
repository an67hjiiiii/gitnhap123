"""OCR cục bộ: OpenCV + Tesseract hoặc VietOCR; PDF scan kết xuất toàn trang qua PDFium."""
from __future__ import annotations

import io
import os
import shutil
import struct
import subprocess
import tempfile
import zlib
import importlib.util
import re
import unicodedata
import hashlib
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from importlib.metadata import version, PackageNotFoundError
from functools import lru_cache
from pathlib import Path

IMAGE_EXTENSIONS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".tif": "image/tiff", ".tiff": "image/tiff"}
_WINDOWS_DEFAULT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
LANGS = "vie"  # 21/11: "vie+eng" làm rơi dấu cả dòng khi Tesseract đoán nhầm tiếng Anh; gói vie đã có đủ chữ Latin


def tesseract_cmd() -> str | None:
    cmd = os.getenv("TESSERACT_CMD", "").strip() or shutil.which("tesseract")
    if not cmd and _WINDOWS_DEFAULT.is_file():
        cmd = str(_WINDOWS_DEFAULT)
    return cmd or None


def _tesseract_status() -> dict:
    """{available, languages, reason}: có chạy OCR tiếng Việt được không."""
    cmd = tesseract_cmd()
    if not cmd:
        return {"available": False, "reason": "Máy chủ chưa cài Tesseract OCR."}
    try:
        out = subprocess.run([cmd, "--list-langs"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "reason": f"Không chạy được Tesseract ({type(exc).__name__})."}
    langs = {line.strip() for line in (out.stdout + out.stderr).splitlines()[1:] if line.strip()}
    if "vie" not in langs:
        return {"available": False, "languages": sorted(langs), "reason": "Tesseract thiếu gói tiếng Việt (vie)."}
    return {"available": True, "languages": sorted(langs)}


@dataclass
class OcrResult:
    text: str
    engine: str
    preprocessing: list[str] = field(default_factory=list)
    pages: int = 1
    page_methods: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def provenance(self) -> dict:
        packages = {}
        for name in ('opencv-python-headless', 'pillow') + (('vietocr', 'torch') if self.engine == 'vietocr' else ()):
            try:
                packages[name] = version(name)
            except PackageNotFoundError:
                pass
        out = {'ocr': self.engine, 'ocr_langs': LANGS, 'ocr_preprocessing': self.preprocessing,
               'ocr_pages': self.pages, 'page_count': self.pages, 'ocr_packages': packages, 'ocr_pipeline': 'ocr-v3',
               'ocr_page_methods': self.page_methods, 'ocr_warnings': self.warnings,
               'ocr_review_status': 'unreviewed' if self.engine != 'text' else 'not_required'}
        if self.engine == 'vietocr':
            from app.ingestion.vietocr_engine import weights_path
            out['ocr_model'] = 'vgg_seq2seq'
            out['ocr_model_sha256'] = _model_hash(str(weights_path()), weights_path().stat().st_mtime_ns)
            out['ocr_line_detector'] = 'tesseract-tsv+opencv-fallback'
        return out


@lru_cache(maxsize=2)
def _model_hash(path: str, stamp: int) -> str:
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def resolve_engine(engine: str | None = None) -> str:
    selected = engine or os.getenv('OCR_ENGINE', 'tesseract')
    if selected not in ('tesseract', 'vietocr'):
        raise ValueError('OCR_ENGINE: bộ nhận dạng không hợp lệ')
    return selected


def engine_status(engine: str) -> dict:
    selected = resolve_engine(engine)
    status = _tesseract_status()
    if not status['available']:
        return status
    if selected == 'vietocr':
        from app.ingestion.vietocr_engine import weights_path
        if not weights_path().is_file():
            return {'available': False, 'reason': 'Chưa tải trọng số VietOCR. Chạy bước thiết lập OCR trên máy chủ.'}
        if not all((weights_path().parent / name).is_file() for name in ('base.yml', 'vgg-seq2seq.yml')):
            return {'available': False, 'reason': 'Thiếu cấu hình cục bộ VietOCR. Chạy lại bước thiết lập OCR.'}
        if any(importlib.util.find_spec(name) is None for name in ('vietocr', 'torch', 'torchvision')):
            return {'available': False, 'reason': 'Máy chủ chưa cài đủ thư viện VietOCR/PyTorch.'}
    return status


def ocr_status() -> dict:
    selected = resolve_engine()
    engines = {name: engine_status(name) for name in ('tesseract', 'vietocr')}
    return {**engines[selected], 'default_engine': selected, 'engines': engines}


def _tesseract(data: bytes, suffix: str = '.png', *, tsv: bool = False, psm: str | None = None) -> str:
    cmd = tesseract_cmd()
    if not cmd:
        raise RuntimeError("OCR_UNAVAILABLE")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"page{suffix}"
        path.write_bytes(data)
        args = [cmd, str(path), 'stdout', '-l', LANGS]
        if psm:
            args += ['--psm', psm]
        if tsv:
            args.append('tsv')
        out = subprocess.run(args, capture_output=True, timeout=180,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if out.returncode != 0:
        raise RuntimeError("OCR_FAILED: " + out.stderr.decode("utf-8", "replace")[:200])
    return out.stdout.decode("utf-8", "replace").strip()


def _recognize_single_image(data: bytes, selected: str) -> OcrResult:
    from app.ingestion.ocr_preprocess import prepare_image
    image, steps = prepare_image(data)
    status = engine_status(selected)
    if not status['available']:
        raise RuntimeError('OCR_UNAVAILABLE: ' + status['reason'])
    if selected == 'tesseract':
        # 10/12: trang có bảng kẻ ô (bảng học phí, bảng chứng chỉ) đọc theo lưới ô thay vì theo khối chữ
        import numpy as np
        from app.ingestion.ocr_tables import recognize_table_page

        def run_tsv(gray, psm):
            encoded = io.BytesIO()
            Image.fromarray(gray).save(encoded, format='PNG')
            return _tesseract(encoded.getvalue(), tsv=True, psm=psm)

        from PIL import Image
        table_text = recognize_table_page(np.array(image.convert('L')), run_tsv)
        if table_text:
            return OcrResult(table_text, selected, [*steps, 'ruled-table-grid'],
                             warnings=['Cần đối chiếu dấu, số liệu và thứ tự đọc với ảnh gốc.'])
    from app.ingestion.ocr_preprocess import column_regions
    regions = column_regions(image)
    parts = []
    for box in regions:
        region = image.crop(box)
        encoded = io.BytesIO()
        region.save(encoded, format='PNG')
        if selected == 'vietocr':
            try:
                from app.ingestion.vietocr_engine import recognize
                content = recognize(region, _tesseract(encoded.getvalue(), tsv=True))
            except (ValueError, KeyError, ImportError, OSError) as exc:
                raise RuntimeError('OCR_FAILED: VietOCR không nạp hoặc chạy được mô hình cục bộ') from exc
        else:
            content = _tesseract(encoded.getvalue())
        parts.append(content)
    if len(regions) > 1: steps.append('columns-left-to-right')
    text = '\n\n'.join(parts)
    return OcrResult(text, selected, steps, warnings=['Cần đối chiếu dấu, số liệu và thứ tự đọc với ảnh gốc.'])


def recognize_image(data: bytes, suffix: str = '.png', *, engine: str | None = None) -> OcrResult:
    selected = resolve_engine(engine)
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as image:
            count = getattr(image, 'n_frames', 1)
            if count > 50:
                raise RuntimeError('OCR_PAGE_LIMIT')
            if count > 1:
                texts, steps, warnings = [], [], []
                for n in range(count):
                    image.seek(n)
                    if image.width * image.height > 25_000_000:
                        raise RuntimeError('OCR_IMAGE_LIMIT')
                    encoded = io.BytesIO()
                    image.save(encoded, 'PNG')
                    result = _recognize_single_image(encoded.getvalue(), selected)
                    if not result.text.strip():
                        raise RuntimeError(f'OCR_PAGE_UNREADABLE: {n+1}')
                    texts.append(f'[Trang {n+1}]\n{result.text}')
                    steps.extend(s for s in result.preprocessing if s not in steps)
                    warnings.extend(w for w in result.warnings if w not in warnings)
                return OcrResult('\n\n'.join(texts), selected, steps, count, ['ocr']*count, warnings)
    except (UnidentifiedImageError, OSError):
        pass  # prepare_image trả lỗi thống nhất cho ảnh hỏng
    return _recognize_single_image(data, selected)


def ocr_image(data: bytes, suffix: str = '.png') -> str:
    return recognize_image(data, suffix).text


def _encode_png(width: int, height: int, raw: bytes, channels: int) -> bytes:
    """Đóng gói ảnh RGB/Grayscale/RGBA thô từ PDF XObject sang PNG chuẩn bằng stdlib (không cần Pillow)."""
    color_type = {1: 0, 3: 2, 4: 6}.get(channels)
    if color_type is None or width <= 0 or height <= 0:
        raise RuntimeError("UNSUPPORTED_COLOR_SPACE")
    row_bytes = width * channels
    if len(raw) < row_bytes * height:
        raise RuntimeError("TRUNCATED_IMAGE_STREAM")

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    scanlines = bytearray()
    for y in range(height):
        scanlines.append(0)  # filter type 0 (None)
        start = y * row_bytes
        scanlines.extend(raw[start : start + row_bytes])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(scanlines), 6)) + _chunk(b"IEND", b"")


def _extract_pdf_xobject_images(page) -> list[tuple[bytes, str]]:
    """Trích ảnh nhúng trực tiếp từ /Resources /XObject mà không cần Pillow (hỗ trợ JPEG và Flate RGB/Gray)."""
    out: list[tuple[bytes, str]] = []
    resources = page.get("/Resources")
    if resources is None:
        return out
    res_obj = resources.get_object()
    xobjects = res_obj.get("/XObject")
    if xobjects is None:
        return out
    xobj_dict = xobjects.get_object()
    for key in xobj_dict:
        try:
            obj = xobj_dict[key].get_object()
            if obj.get("/Subtype") != "/Image":
                continue
            flt = obj.get("/Filter")
            filters = [str(f) for f in flt] if isinstance(flt, list) else ([str(flt)] if flt else [])
            if "/DCTDecode" in filters:
                raw_jpeg = obj._data if hasattr(obj, "_data") else obj.get_data()
                out.append((bytes(raw_jpeg), ".jpg"))
                continue
            width = int(obj.get("/Width") or 0)
            height = int(obj.get("/Height") or 0)
            bpc = int(obj.get("/BitsPerComponent") or 8)
            if width <= 0 or height <= 0 or bpc != 8:
                continue
            cs = obj.get("/ColorSpace")
            if hasattr(cs, "get_object"):
                cs = cs.get_object()
            cs_name = str(cs[0] if isinstance(cs, list) and cs else cs or "")
            channels = 1 if "Gray" in cs_name else (4 if "CMYK" in cs_name else 3)
            if channels == 4:
                continue
            raw_pixels = obj.get_data()
            out.append((_encode_png(width, height, raw_pixels, channels), ".png"))
        except Exception:
            continue
    return out


# chữ một ký tự có dấu đứng một mình mà vẫn là từ thật ("ở", "ý", "à")
_REAL_LONE = frozenset("ởýàôạừếéứồ")
_ICONS = re.compile("[\ue000-\uf8ff\ufffe\uffff]")  # biểu tượng của phông chữ trong CV, trang giới thiệu: không phải chữ
TRUSTED_WORDS = 40


def broken_accents(text: str) -> bool:
    """15/12: CV xuất từ TopCV, Canva bị pypdf tách rời chữ có dấu ("Ki ề u Đ ứ c Chung"): AI đọc sai cả tên người."""
    tokens = text.split()
    lone = sum(1 for t in tokens if len(t) == 1 and t.isalpha() and not t.isascii() and t.lower() not in _REAL_LONE)
    return lone >= 5 and lone >= len(tokens) * .04


def _pdfium_text(path: str, number: int) -> str:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    try:
        return doc[number - 1].get_textpage().get_text_range().replace('\r\n', '\n').strip()
    finally:
        doc.close()


def _fold(text: str) -> str:
    plain = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in plain if not unicodedata.combining(c))))


def add_new_lines(native: str, scanned: str) -> str:
    """Trang có chữ thật kèm hình nền (CV thiết kế): giữ chữ thật, chỉ thêm dòng quét được mà chữ thật chưa có (chữ nằm trong hình).
    Trước đây ghép cả hai nên mỗi dòng có hai bản, bản quét sai chính tả và sai số điện thoại."""
    lines = [f for line in native.splitlines() if (f := _fold(line))]
    words = set(' '.join(lines).split())
    extra = []
    for line in scanned.splitlines():
        key = _fold(line)
        parts = key.split()
        if len(key) < 4 or sum(w in words for w in parts) >= .5 * len(parts) \
                or any(SequenceMatcher(None, key, other).ratio() >= .6 for other in lines):
            continue
        extra.append(line.strip())
    return native if not extra else native + '\n\n' + '\n'.join(extra)


def recognize_pdf(data: bytes, max_pages: int = 50, *, engine: str | None = None) -> OcrResult:
    """Dựng toàn trang qua worker PDFium cô lập; không bỏ trang âm thầm."""
    from pypdf import PdfReader
    from app.ingestion.page_render import _run
    selected = resolve_engine(engine)
    from app.ingestion.page_stats import PageProbe
    texts = []
    reader = PdfReader(io.BytesIO(data), strict=False)
    count = len(reader.pages)
    # Giới hạn áp cho số trang phải OCR; trang có sẵn chữ chỉ đọc text nên PDF luật dài (79 trang) vẫn nạp được.
    if count > max_pages * 20:
        raise RuntimeError('OCR_PAGE_LIMIT')
    ocr_pages = 0
    steps, methods, warnings = [], [], []
    native_pages: list[tuple[int, int, object, str]] = []  # (vị trí trong texts, số trang, trang, chữ) để dựng lại bảng
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'scan.pdf'
        path.write_bytes(data)
        for number in range(1, count + 1):
            page = reader.pages[number-1]
            probe = PageProbe(page)
            try:
                native = (page.extract_text(visitor_operand_before=probe) or '').strip()
            except TypeError:  # đối tượng tối thiểu trong test
                native = (page.extract_text() or '').strip()
            if broken_accents(native):
                native = _pdfium_text(str(path), number) or native
            native = _ICONS.sub('', native).strip()
            if native and sum(share for _, share in probe.images) < .30:
                native_pages.append((len(texts), number, page, native))
                texts.append(f'[Trang {number}]\n{native}')
                methods.append('text')
                continue
            ocr_pages += 1
            if ocr_pages > max_pages:
                raise RuntimeError('OCR_PAGE_LIMIT')
            result = recognize_image(_run(str(path), number, 2200), engine=selected)
            if 'pdfium-full-page' not in steps:
                steps.append('pdfium-full-page')
            steps.extend(s for s in result.preprocessing if s not in steps)
            warnings.extend(w for w in result.warnings if w not in warnings)
            if result.text.strip():
                content = result.text
                if native and not probe.hidden_text and len(native.split()) >= TRUSTED_WORDS:
                    content = add_new_lines(native, content)
                elif native:
                    existing = {line.strip().casefold() for line in content.splitlines()}
                    extra = [line for line in native.splitlines() if line.strip().casefold() not in existing]
                    content = '\n'.join(extra + [content])
                texts.append(f'[Trang {number}]\n{content}')
                methods.append('hybrid' if native else 'ocr')
            elif native:
                raise RuntimeError(f'OCR_PAGE_UNREADABLE: {number}')
            elif probe.images or probe.content > 4000 or getattr(page, 'images', []):
                raise RuntimeError(f'OCR_PAGE_UNREADABLE: {number}')
            else:
                methods.append('blank')
    # bảng số bị pypdf đọc theo cột trên trang có chữ: dựng lại theo dòng (chỉ tiêu | năm: số), cùng cách với documents.py
    from app.ingestion.pdf_tables import boilerplate_lines, table_aware_page_text
    bp = boilerplate_lines([native for *_, native in native_pages])
    for pos, number, page, native in native_pages:
        rebuilt = table_aware_page_text(page, native, bp)
        if rebuilt != native:
            texts[pos] = f'[Trang {number}]\n{rebuilt}'
    actual_engine = selected if any(m in ('ocr', 'hybrid') for m in methods) else 'text'
    return OcrResult('\n\n'.join(texts), actual_engine, steps, count, methods, warnings)


def ocr_pdf(data: bytes, max_pages: int = 50) -> str:
    return recognize_pdf(data, max_pages).text


__all__ = ["IMAGE_EXTENSIONS", "ocr_image", "ocr_pdf", "ocr_status", "tesseract_cmd"]
