"""VietOCR cục bộ. Không tải mạng; Tesseract định vị dòng, VietOCR nhận dạng."""
from __future__ import annotations

import csv
import io
import os
import threading
from functools import lru_cache
from pathlib import Path

_lock = threading.Lock()


def weights_path() -> Path:
    return Path(os.getenv('VIETOCR_WEIGHTS', str(Path(__file__).resolve().parents[2] / 'models/vietocr/vgg_seq2seq.pth')))


@lru_cache(maxsize=1)
def _predictor(path: str, stamp: int):
    import torch
    torch.set_num_threads(max(1, min(8, int(os.getenv('OCR_CPU_THREADS', '2')))))
    from vietocr.tool.predictor import Predictor
    # Cfg.load_config_from_name có thể tải cấu hình từ mạng; đọc YAML đi kèm gói.
    import yaml
    root = Path(path).parent
    with (root / 'base.yml').open(encoding='utf-8') as f:
        config = yaml.safe_load(f)
    with (root / 'vgg-seq2seq.yml').open(encoding='utf-8') as f:
        config.update(yaml.safe_load(f))
    config['weights'] = path
    config['device'] = 'cpu'
    config['cnn']['pretrained'] = False
    config['predictor']['beamsearch'] = False
    try:
        return Predictor(config)
    except Exception as exc:
        raise RuntimeError('OCR_FAILED: không nạp được mô hình VietOCR') from exc


def recognize(image, tsv: str) -> str:
    boxes: dict[tuple, list[int]] = {}
    for word in csv.DictReader(io.StringIO(tsv), delimiter='\t'):
        if word.get('level') != '5' or not word.get('text', '').strip():
            continue
        key = tuple(word[k] for k in ('page_num', 'block_num', 'par_num', 'line_num'))
        x, y, w, h = (int(word[k]) for k in ('left', 'top', 'width', 'height'))
        box = boxes.setdefault(key, [x, y, x + w, y + h])
        box[:] = [min(box[0], x), min(box[1], y), max(box[2], x+w), max(box[3], y+h)]
    if len(boxes) > 500:
        raise RuntimeError('OCR_LINE_LIMIT')
    if not boxes:
        from app.ingestion.ocr_preprocess import line_regions
        boxes = {('opencv', n): list(box) for n, box in enumerate(line_regions(image))}
    if not boxes:
        return ''
    path = weights_path()
    if not path.is_file():
        raise RuntimeError('OCR_UNAVAILABLE: thiếu trọng số VietOCR')
    with _lock:
        predictor = _predictor(str(path), path.stat().st_mtime_ns)
        texts = []
        for x1, y1, x2, y2 in boxes.values():
            crop = image.crop((max(0, x1-4), max(0, y1-4), min(image.width, x2+4), min(image.height, y2+4))).convert('RGB')
            text = predictor.predict(crop)
            if len(text) >= 127:
                raise RuntimeError('OCR_LINE_TOO_LONG')
            texts.append(text)
    return '\n'.join(texts)
