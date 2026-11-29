"""Nhận dạng chữ (OCR) cho bản scan và ảnh chụp (đợt 10), chạy cục bộ bằng Tesseract có gói tiếng Việt.

Không thêm thư viện Python: gọi chương trình `tesseract` (TESSERACT_CMD, PATH, hoặc thư mục cài mặc định trên Windows).
PDF scan: lấy ảnh nhúng trong từng trang bằng pypdf (đã có sẵn) rồi nhận dạng. Máy chưa cài Tesseract thì báo rõ, không đoán.
"""
from __future__ import annotations

import io
import os
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

IMAGE_EXTENSIONS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".tif": "image/tiff", ".tiff": "image/tiff"}
_WINDOWS_DEFAULT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
LANGS = "vie"  # 21/11: "vie+eng" làm rơi dấu cả dòng khi Tesseract đoán nhầm tiếng Anh; gói vie đã có đủ chữ Latin


def tesseract_cmd() -> str | None:
    cmd = os.getenv("TESSERACT_CMD", "").strip() or shutil.which("tesseract")
    if not cmd and _WINDOWS_DEFAULT.is_file():
        cmd = str(_WINDOWS_DEFAULT)
    return cmd or None


def ocr_status() -> dict:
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


def ocr_image(data: bytes, suffix: str = ".png") -> str:
    cmd = tesseract_cmd()
    if not cmd:
        raise RuntimeError("OCR_UNAVAILABLE")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"page{suffix}"
        path.write_bytes(data)
        out = subprocess.run([cmd, str(path), "stdout", "-l", LANGS], capture_output=True, timeout=180)
    if out.returncode != 0:
        raise RuntimeError("OCR_FAILED: " + out.stderr.decode("utf-8", "replace")[:200])
    return out.stdout.decode("utf-8", "replace").strip()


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


def ocr_pdf(data: bytes, max_pages: int = 50) -> str:
    """Nhận dạng ảnh nhúng của từng trang PDF scan (hỗ trợ cả máy có hoặc không cài Pillow)."""
    from pypdf import PdfReader

    texts = []
    reader = PdfReader(io.BytesIO(data), strict=False)
    for number, page in enumerate(reader.pages[:max_pages], start=1):
        parts = []
        extracted: list[tuple[bytes, str]] = []
        try:
            for image in page.images:
                suffix = Path(image.name).suffix.lower() or ".png"
                extracted.append((image.data, suffix if suffix in IMAGE_EXTENSIONS else ".png"))
        except ImportError:
            extracted = _extract_pdf_xobject_images(page)
        except Exception:
            extracted = _extract_pdf_xobject_images(page)
        for img_bytes, suffix in extracted:
            parts.append(ocr_image(img_bytes, suffix))
        if any(p.strip() for p in parts):
            texts.append(f"## Trang {number}\n" + "\n".join(p for p in parts if p.strip()))
    return "\n\n".join(texts)


__all__ = ["IMAGE_EXTENSIONS", "ocr_image", "ocr_pdf", "ocr_status", "tesseract_cmd"]
