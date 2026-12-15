"""Bộ định tuyến kỹ năng cho ô chat "Tự động" (đợt 4, bản làm thử 19/11).

Luật cố định, không gọi mô hình: câu hỏi khớp đúng MỘT kỹ năng (và có loại tài liệu phù hợp khi kỹ năng cần)
thì gọi kỹ năng đó; khớp nhiều kỹ năng hoặc không khớp thì trả None để pipeline sản phẩm tự chọn
trả lời thẳng hay chia việc cho nhiều tác tử (đã có sẵn). Chỉ dùng cho ô chat sản phẩm; thực nghiệm A/B/C không đi qua đây.
"""
from __future__ import annotations

import re

from app.ingestion.doc_type import _fold

# kỹ năng: (tên hiển thị, mẫu ý định trên chữ đã bỏ dấu, loại tài liệu cần có hoặc None)
SKILLS: dict[str, tuple[str, str, frozenset[str] | None]] = {
    "contract_review": (
        "Rà soát hợp đồng",
        r"\b(ra soat|kiem tra|xem xet|danh gia)\b.{0,30}\bhop dong\b|\bdieu khoan\b.{0,25}\b(bat loi|rui ro|phat|nguy hiem)\b",
        frozenset({"contract"}),
    ),
    # Đợt 4 + V9: chỉ kích hoạt so sánh phiên bản khi câu hỏi rõ ràng so sánh 2 văn bản/phiên bản (không bắt nhầm "so sánh chi phí năm 2026...")
    "compare": (
        "So sánh phiên bản",
        r"\b(so sanh|doi chieu)\b.{0,60}\b(phien ban|ban cu|ban moi|hai ban|2 ban|hai tai lieu|2 tai lieu|hai van ban|2 van ban|hai hop dong|2 hop dong|quy che|quy dinh|van ban)\b|\b(ban moi|phien ban moi)\b.{0,40}\b(khac|thay doi|diem moi)\b|\bthay doi gi\b.{0,40}\b(so voi|ban cu)\b|\b(moi|cu)\b.{0,40}\bkhac gi\b.{0,40}\b(cu|moi|truoc)\b",
        None,
    ),
    # Đợt 5 (P1-3): câu hỏi trắc nghiệm có phương án, đáp án, nguồn (dùng công cụ tạo câu hỏi sẵn có)
    "quiz": (
        "Tạo câu hỏi ôn tập",
        r"\b(trac nghiem|cau hoi on tap|de on tap|bo cau hoi|cau hoi kiem tra|ngan hang cau hoi)\b",
        None,
    ),
    "validity": (
        "Hiệu lực văn bản",
        r"\b(con hieu luc|het hieu luc|hieu luc tu|bi thay the|hieu luc)\b",
        frozenset({"legal_doc", "regulation"}),
    ),
    "approver": (
        "Duyệt đơn từ",
        r"\b(ai duyet|cap duyet|ai phe duyet|ai ky duyet|ai la nguoi duyet|can ai duyet|nguoi duyet|ai ky|can ai ky|ai phai ky)\b",
        None,
    ),
    "procedure": (
        "Quy trình từng bước",
        r"\b(thu tuc|quy trinh|cac buoc|trinh tu|can (nhung )?giay to gi|ho so gom)\b",
        None,
    ),
    "conditions": (
        "Kiểm tra điều kiện",
        r"\bco (duoc|du dieu kien)\b.{0,80}\bkhong\b|\b(du dieu kien|du tieu chuan)\b",
        None,
    ),
    # 29/11: thêm vào ô chat theo checklist Skills (G01 tra cứu, T02 hỏi đáp chính sách)
    "lookup": (
        "Tra cứu theo Điều",
        r"\b(dieu|khoan) \d+[a-z]?\b.{0,50}\b(quy dinh|noi dung|gom|la gi|nhu the nao|ra sao|noi gi)\b",
        None,
    ),
    "faq": (
        "Hỏi đáp chính sách",
        r"\b(cau hoi thuong gap|faq|bo hoi dap|hoi dap chinh sach)\b",
        None,
    ),
}


# yêu cầu soạn nội dung mới (câu hỏi ôn tập, tóm tắt, văn bản) không phải tra quy định: nhắc tới "quy trình" hay
# "hợp đồng" trong đó chỉ là chủ đề, nên để pipeline trả lời thay vì ép vào kỹ năng tra cứu
COMPOSE = r"\b(tao|soan|viet|lap)\b.{0,30}\b(cau hoi|de thi|bai kiem tra|trac nghiem|van ban|email|thu|bao cao|ban huong dan|tom tat)\b|\b(trac nghiem|on tap|tom tat|tom luoc)\b"


# Đợt 8 Văn phòng 3D: câu có từ hai vế hỏi trở lên ("ai duyệt … và được trả bao nhiêu") để bộ điều phối chia việc;
# trước đây kỹ năng chỉ trả lời vế đầu và bỏ mất vế sau.
_ASKS = (r"\bbao nhieu\b", r"\bai\b", r"\bbao lau\b", r"\bthe nao\b", r"\bnhung gi\b", r"\bo dau\b", r"\bngay nao\b",
         r"\bkhi nao\b", r"\bla gi\b", r"\bco\b[^?,]{0,60}\bkhong\b",
         r"\b(?:hang muc|khoan|muc|co che|loai|truong hop|dieu khoan|bang|kenh|phuong an|cach|tai lieu)\s+(?:[a-z0-9]+\s+){0,2}nao\b")


# 13/12: cả kiểu "1. …" đầu dòng; trước đây báo giá ba việc bị gom vào kỹ năng "Kiểm tra điều kiện" vì việc 2 hỏi "có được … không"
_ENUM_PARTS = re.compile(r"(?:^|\s)(?:\(\s*[1-9]\s*\)|[1-9]\))\s+|^\s*[1-9]\.\s+", re.M)


_INLINE_ENUM = re.compile(r"(?:^|[\s:;])([1-9])\.\s+(?=[^\W\d_])")


def is_multi_part(text: str) -> bool:
    if len(_ENUM_PARTS.findall(text)) >= 2 or text.count("?") >= 2:
        return True
    # 15/12 (kiểm toán QA-01): "… ba việc: 1. Tính … 2. Đơn này … 3. Trước khi …" dán thành một dòng vẫn là ba việc
    nums = _INLINE_ENUM.findall(text)
    if any(nums[i:i + 2] == ["1", "2"] for i in range(len(nums))):
        return True
    spans = [m.span() for p in _ASKS if (m := re.search(p, text))]
    # 29/11: "có điều khoản nào bất lợi không" là MỘT câu hỏi: vế "nào" nằm trong vế "có … không" thì không tính riêng
    outer = [s for s in spans if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in spans)]
    return len(outer) >= 2


def route_skill(query: str, doc_types: list[str | None]) -> dict | None:
    """Trả {"skill", "label", "reason"} hoặc None (để pipeline xử lý)."""
    text = _fold(query)
    if is_multi_part(text):
        return None
    if re.search(SKILLS["faq"][1], text):  # "bộ câu hỏi thường gặp" là hỏi đáp chính sách, không phải trắc nghiệm
        return {"skill": "faq", "label": SKILLS["faq"][0], "reason": 'Yêu cầu bộ câu hỏi thường gặp', "doc_types": None}
    if re.search(SKILLS["quiz"][1], text):  # tạo câu hỏi trắc nghiệm là kỹ năng riêng, đi trước luật "soạn nội dung"
        return {"skill": "quiz", "label": SKILLS["quiz"][0], "reason": 'Yêu cầu tạo câu hỏi trắc nghiệm', "doc_types": None}
    if re.search(COMPOSE, text):
        return None
    # 29/11: "rà soát hợp đồng rồi đề xuất kế hoạch sửa" có thêm việc mà kỹ năng tra cứu không làm; gom vào một kỹ năng là mất vế sau
    if re.search(r"\b(de xuat|lap ke hoach|doi chieu .{0,30}\bvoi)\b", text) and not re.search(SKILLS["compare"][1], text):
        return None
    types = {t for t in doc_types if t}
    hits = [key for key, (_, pattern, _) in SKILLS.items() if re.search(pattern, text)]
    usable = [k for k in hits if SKILLS[k][2] is None or SKILLS[k][2] & types]
    if "validity" in usable and re.search(r"\bhop dong\b", text) and not re.search(r"\b(van ban|quyet dinh|thong tu|nghi dinh|so hieu)\b", text):
        usable.remove("validity")  # "hiệu lực của hợp đồng là bao lâu" hỏi điều khoản thời hạn, không phải hiệu lực văn bản
    if len(usable) != 1:
        return None  # không khớp, hoặc yêu cầu nhiều mảng: để bộ điều phối nhiều tác tử
    key = usable[0]
    label, _, needs = SKILLS[key]
    reason = f'Câu hỏi khớp kỹ năng "{label}"'
    if needs:
        reason += " và có tài liệu phù hợp trong phạm vi hỏi"
    return {"skill": key, "label": label, "reason": reason, "doc_types": sorted(needs) if needs else None}


__all__ = ["SKILLS", "is_multi_part", "route_skill"]
