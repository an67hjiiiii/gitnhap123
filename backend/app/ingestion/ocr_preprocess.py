"""Chuẩn hóa ảnh OCR, giữ nét/dấu; chỉ chỉnh góc nhỏ khi độ tách dòng tăng rõ."""
from __future__ import annotations

import io
import warnings

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PIXELS = 25_000_000


def prepare_image(data: bytes) -> tuple[Image.Image, list[str]]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as original:
                if getattr(original, 'n_frames', 1) > 1:
                    raise RuntimeError('OCR_MULTI_FRAME')
                if original.width * original.height > MAX_PIXELS:
                    raise RuntimeError('OCR_IMAGE_LIMIT')
                image = ImageOps.exif_transpose(original).convert('RGBA')
                white = Image.new('RGBA', image.size, 'white')
                white.alpha_composite(image)
                gray = np.array(white.convert('L'))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise RuntimeError('OCR_INVALID_IMAGE') from exc
    steps = ['opencv', 'exif', 'grayscale']
    h, w = gray.shape
    if max(h, w) > 5000:
        gray = cv2.resize(gray, None, fx=5000 / max(h, w), fy=5000 / max(h, w), interpolation=cv2.INTER_AREA)
        steps.append('resize')
    elif w < 1200:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        steps.append('upscale')
    # Dùng ảnh nhị phân để đo góc; ảnh trả về vẫn giữ sắc độ, tránh mất dấu nhỏ.
    small = cv2.resize(gray, (min(gray.shape[1], 900), max(1, round(gray.shape[0] * min(1, 900 / gray.shape[1])))))
    _, mask = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    sh, sw = mask.shape

    def score(angle: float) -> float:
        matrix = cv2.getRotationMatrix2D((sw / 2, sh / 2), angle, 1)
        rotated = cv2.warpAffine(mask, matrix, (sw, sh))
        return float(np.var(np.sum(rotated, axis=1)))

    base = score(0)
    angle = max(np.arange(-5, 5.1, .5), key=score)
    if abs(angle) >= .5 and base > 0 and score(angle) > base * 1.15:
        h, w = gray.shape
        matrix = cv2.getRotationMatrix2D((w / 2, h / 2), float(angle), 1)
        gray = cv2.warpAffine(gray, matrix, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)
        steps.append(f'deskew:{angle:g}')
    return Image.fromarray(gray), steps


def line_regions(image) -> list[tuple[int, int, int, int]]:
    """Tìm dòng từ nét ảnh, không phụ thuộc bộ OCR có đọc ra được từ hay không."""
    gray = np.array(image.convert('L'))
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    joined = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_RECT, (max(8, image.width // 40), 3)))
    contours, _ = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if h >= 5 and w >= 10 and w*h >= 60:
            boxes.append((max(0, x-2), max(0, y-2), min(image.width, x+w+2), min(image.height, y+h+2)))
    boxes.sort(key=lambda box: (box[1], box[0]))
    if len(boxes) > 500:
        raise RuntimeError('OCR_LINE_LIMIT')
    return boxes


def column_regions(image) -> list[tuple[int, int, int, int]]:
    """Tách hai cột có rãnh trắng rõ; bảng có đường kẻ dọc giữ thứ tự hàng."""
    mask = np.array(image.convert('L')) < 170
    h, w = mask.shape
    active = mask.sum(axis=0)
    if h < 250 or w < 800 or np.any(active > h*.65):
        return [(0, 0, w, h)]
    blank = active < max(2, active.max()*.02)
    runs = []
    start = None
    for x in range(int(w*.2), int(w*.8)):
        if blank[x] and start is None: start = x
        if not blank[x] and start is not None:
            if x-start >= w*.05: runs.append((start, x))
            start = None
    if not runs:
        return [(0, 0, w, h)]
    a, b = max(runs, key=lambda run: run[1]-run[0])
    if mask[:, :a].sum() < 100 or mask[:, b:].sum() < 100:
        return [(0, 0, w, h)]
    middle = (a+b)//2
    return [(0, 0, middle, h), (middle, 0, w, h)]
