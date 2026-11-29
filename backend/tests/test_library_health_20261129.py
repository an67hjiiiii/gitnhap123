"""Sức khỏe kho: tài liệu ngắn không phải lỗi; báo giá, biên bản, báo cáo có loại riêng."""
import pytest

from app.analysis.insights import quality_report
from app.ingestion.doc_type import classify_document
from app.core.types import SourceChunk


def _levels(n):
    return [i["level"] for i in quality_report([SourceChunk("c", "s", "a.txt", " ".join(f"chữ{i}" for i in range(n)), 0)], [])["issues"] if i["code"] == "too_short"]


@pytest.mark.parametrize("words,level", [(0, ["high"]), (19, ["high"]), (20, ["low"]), (115, ["low"]), (149, ["low"]), (150, [])])
def test_nguong_tai_lieu_ngan(words, level):
    assert _levels(words) == level


@pytest.mark.parametrize("name,body,kind", [
    ("Bao_gia_NCC_A.pdf", "BÁO GIÁ\nThời hạn hợp đồng 12 tháng. Thanh toán 30 ngày.", "quotation"),
    ("SM_bien_ban_Hoa_Sen.txt", "Cuộc họp bắt đầu lúc 9 giờ.", "minutes"),
    ("tong_hop.docx", "BÁO CÁO DOANH THU QUÝ 4\nDoanh thu tăng.", "report"),
    ("Tieu_chi_mua_sam_noi_bo.docx", "TIÊU CHÍ MUA SẮM NỘI BỘ\nGiá trị hợp đồng dưới 50 triệu: trưởng phòng duyệt. Thanh toán chậm nhất 30 ngày.", "internal_policy"),
    ("hd.docx", "HỢP ĐỒNG DỊCH VỤ\nBên A theo báo giá ngày 1/1. Bên B lập biên bản nghiệm thu và báo cáo.", "contract"),
    ("quy_che.docx", "QUY CHẾ BÁO CÁO NỘI BỘ\nĐiều 1. Phạm vi", "regulation"),
    ("ghi_chu.txt", "Nhớ xin báo giá trước thứ Ba, lập biên bản sau.\nMang laptop.", "other"),
    ("nhac_viec.txt", "Việc tuần này\nXin báo giá, lập biên bản, nộp báo cáo.", "other"),
])
def test_loai_tai_lieu_moi(name, body, kind):
    assert classify_document(name, body) == kind


def test_giao_dien_va_may_chu_cung_danh_sach_loai():
    import re
    from pathlib import Path
    from app.ingestion.doc_type import DOC_TYPES
    ts = (Path(__file__).parents[2] / "frontend/src/studio/services/api.ts").read_text(encoding="utf-8")
    block = ts.split("export const DOC_TYPES", 1)[1].split("};", 1)[0]
    assert dict(re.findall(r"(\w+): '([^']+)'", block)) == DOC_TYPES
