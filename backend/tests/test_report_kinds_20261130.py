"""Mọi loại kết quả mà giao diện gọi saveReport phải được máy chủ nhận (30/11: 'answer', 'compare' từng bị 422)."""
import re
from pathlib import Path
from typing import get_args

import pytest

from app.api.analysis import ReportKind

UI = Path(__file__).resolve().parents[2] / "frontend/src/studio/components"


@pytest.mark.skipif(not UI.is_dir(), reason="không có mã giao diện (trong ảnh Docker backend)")
def test_moi_loai_giao_dien_luu_deu_duoc_nhan():
    used = set()
    for f in UI.rglob("*.tsx"):
        text = f.read_text(encoding="utf-8")
        used |= set(re.findall(r"saveReport\(\{\s*kind:\s*'(\w+)'", text)) | set(re.findall(r"useRun\(\{[^}]*?\bkind: '(\w+)'", text))
    assert {"answer", "compare", "doc_profile", "design", "req_quality"} <= used
    assert used <= set(get_args(ReportKind))
