"""Thống kê từng trang PDF lúc nạp: trang không đọc được chữ, trang chủ yếu là hình. Luật cố định, không gọi mô hình.

Tệp gốc không được lưu nên chỉ đo được ở lúc nạp; kết quả nằm trong provenance của tài liệu.
"""
from __future__ import annotations

from collections import Counter

PICTURE_AREA = 0.30  # phần trang do hình chiếm
PICTURE_WORDS = 40   # trang còn ít hơn chừng này từ thì ý chính nằm trong hình
# hình giống nhau ở nhiều trang là nền, logo của mẫu trình chiếu
_BACKGROUND_SHARE = 0.3


class PageProbe:
    """Dùng làm visitor_operand_before của pypdf: ghi diện tích hiển thị của từng ảnh trên một trang."""

    def __init__(self, page):
        self.images: list[tuple[object, float]] = []
        self.content = 0
        self.hidden_text = False  # lớp chữ vô hình do máy quét chèn dưới ảnh trang (Tr 3)
        try:
            box = page.mediabox
            self.area = abs(float(box.width) * float(box.height)) or 1.0
            xobjects = (page.get("/Resources") or {}).get("/XObject") or {}
            xobjects = xobjects.get_object() if hasattr(xobjects, "get_object") else xobjects
            self.names = {}
            for name in xobjects:
                if xobjects[name].get("/Subtype") == "/Image":
                    ref = xobjects.raw_get(name)
                    self.names[name] = getattr(ref, "idnum", None) or name
            contents = page.get_contents()
            self.content = len(contents.get_data()) if contents is not None else 0
        except Exception:  # tệp lạ: bỏ thống kê của trang này, không làm hỏng việc nạp
            self.area, self.names = 1.0, {}

    def __call__(self, op, args, cm, _tm) -> None:
        if op == b"Tr" and args and int(args[0]) == 3:
            self.hidden_text = True
        if op == b"Do" and args and args[0] in self.names:
            self.images.append((self.names[args[0]], min(1.0, abs(cm[0] * cm[3] - cm[1] * cm[2]) / self.area)))


def page_findings(pages: list[tuple[str, PageProbe]]) -> dict[str, list[int]]:
    """pages: (chữ của trang, số đo). Trả về số trang (từ 1)."""
    seen = Counter(key for _, probe in pages for key in {k for k, _ in probe.images})
    background = {k for k, n in seen.items() if n >= 3 and n >= len(pages) * _BACKGROUND_SHARE}
    unread, picture = [], []
    for number, (text, probe) in enumerate(pages, start=1):
        own = sum(share for key, share in probe.images if key not in background)
        words = len(text.split())
        if not words:
            # trang trắng thật thì bỏ qua: chỉ báo khi có hình riêng, hoặc có nhiều nét vẽ (chữ đã chuyển thành đường nét)
            if own >= 0.05 or (not probe.images and probe.content > 4000):
                unread.append(number)
        elif words < PICTURE_WORDS and own >= PICTURE_AREA:
            picture.append(number)
    return {"pages_unread": unread, "pages_picture": picture}
