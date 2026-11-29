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


def test_cung_mau_khac_gia_khong_bi_coi_la_ban_trung():
    from app.analysis.reading import library_quality
    base = "BÁO GIÁ máy in văn phòng gồm vận chuyển lắp đặt bảo hành tận nơi cho khách hàng đơn giá {} đồng thanh toán chuyển khoản"
    gia = {"a": "5.000.000", "b": "6.500.000", "c": "5.000.000"}
    out = library_quality([{"source_id": x, "source_name": f"{x}.pdf"} for x in gia],
                          {x: [SourceChunk(f"{x}_c0", x, f"{x}.pdf", base.format(g), 0)] for x, g in gia.items()})
    flags = {frozenset((p["a_id"], p["b_id"])): p["numbers_differ"] for p in out["duplicates"]}
    assert flags == {frozenset("ab"): True, frozenset("ac"): False, frozenset("bc"): True}
    assert {d["source_id"] for d in out["docs"] for i in d["issues"] if i["code"] == "duplicate_doc"} == {"a", "c"}


@pytest.mark.parametrize("name, body, kind", [
    ("Lecture 2 - SA Drivers.pdf", "Software Architecture Drivers\n" + "use case API shall FR-01 FR-02 FR-03 NFR-04 PostgreSQL Redis endpoint " * 4, "lecture"),
    ("Bai_giang_kien_truc.pdf", "Kiến trúc hệ thống\n" + "use case API shall FR-01 FR-02 endpoint " * 4, "lecture"),
    ("SRS_PayNhanh.md", "Software Requirements Specification\nFR-01 hệ thống shall. Xem lecture note.", "software_spec"),
])
def test_ten_bai_giang_thang_tu_ngu_kien_truc(name, body, kind):
    assert classify_document(name, body) == kind


# ---------- 30/11: thiếu trang, nhiều hình, chữ vỡ
def _issues(text, name="a.pdf", **meta):
    return {i["code"]: i for i in quality_report([SourceChunk("c", "s", name, text, 0, provenance=meta)], [])["issues"]}


def test_thieu_trang_va_nhieu_hinh_theo_so_do_luc_nap():
    long = " ".join(f"chữ{i} nội dung" for i in range(120))
    a = _issues(long, page_count=10, pages_unread=[5, 8], pages_picture=[1, 2, 3])
    assert a["pages_unread"]["level"] == "medium" and a["pages_unread"]["message"].startswith("Trang 5, 8 không")
    assert a["pages_picture"]["level"] == "medium" and "3/10" in a["pages_picture"]["message"]
    b = _issues(long, page_count=10, pages_unread=list(range(1, 9)), pages_picture=[1])
    assert b["pages_unread"]["level"] == "high" and "và 2 trang khác" in b["pages_unread"]["message"]
    assert b["pages_picture"]["level"] == "low"
    assert not {"pages_unread", "pages_picture"} & set(_issues(long, page_count=10, pages_unread=[], pages_picture=[]))


def test_tep_nap_truoc_day_suy_tu_so_trang_co_chu():
    body = lambda ns: "\n\n".join(f"[Page {n}]\nnội dung trang này đủ dài" for n in ns)
    assert "Trang 3, 4" in _issues(body([1, 2, 5]), page_count=5)["pages_unread"]["message"]
    assert "pages_unread" not in _issues(body(range(1, 30)), page_count=30)  # thiếu một trang: có thể là trang trắng
    assert "pages_unread" not in _issues("không có mốc trang", page_count=5)
    assert "pages_unread" not in _issues(body([1]), name="a.docx")


@pytest.mark.parametrize("text, broken", [
    ("bcdfghjk lmnpqrst vwxzbcdf " * 20, True),
    ("N h à t r ư ờ n g t h ô n g b á o " * 8, True),
    ("Quychelamvieccuacongtynam2026apdungtoanbonhanvien " * 40, True),
    ("Quy chế làm việc của công ty áp dụng cho toàn bộ nhân viên. " * 10, False),
    ("The system shall authenticate users and log every request. " * 10, False),
    ("def get_user(id): return db.query(User).filter(User.id == id).first() " * 10, False),
    ("Cho hàm f(x) = a x + b, tìm a, b sao cho f liên tục tại x và y. " * 10, False),
    ("ngắn", False),
])
def test_chu_vo(text, broken):
    assert ("garbled" in _issues(text, name="a.txt")) is broken


def test_bang_so_va_sql_khong_bi_coi_la_chu_vo():
    assert "garbled" not in _issues("| a | b | c |\n" * 60, name="a.xlsx")
    assert "garbled" not in _issues("SELECT a, b, c FROM t WHERE x = y AND z = k; " * 30, name="a.sql")


class _Probe:
    def __init__(self, *images, content=0):
        self.images, self.content = list(images), content


def test_do_tung_trang_bo_qua_nen_va_trang_trang():
    from app.ingestion.page_stats import page_findings
    chu = "một trang có rất nhiều chữ " * 10
    nen = [(chu, _Probe(("nen", 1.0))) for _ in range(6)]
    pages = nen + [("", _Probe(("nen", 1.0))), ("", _Probe(("anh", 0.8))), ("Hình 1", _Probe(("so_do", 0.5), ("nen", 1.0))), ("", _Probe()), ("", _Probe(content=9000)), ("Tiêu đề", _Probe(("logo", 0.02)))]
    assert page_findings(pages) == {"pages_unread": [8, 11], "pages_picture": [9]}


def test_do_trang_tren_pdf_that():
    """3 trang: có chữ, chỉ có ảnh, trắng. Chữ trích ra như cũ; trang ảnh bị báo, trang trắng thì không."""
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject
    from app.ingestion.documents import extract_document
    w = PdfWriter()
    img = DecodedStreamObject()
    img.set_data(b"\x00\x00\x00")
    img.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"), NameObject("/Width"): NumberObject(1),
                NameObject("/Height"): NumberObject(1), NameObject("/ColorSpace"): NameObject("/DeviceRGB"), NameObject("/BitsPerComponent"): NumberObject(8)})
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
    for ops in (b"BT /F1 12 Tf 50 700 Td (Noi dung trang mot) Tj ET", b"q 500 0 0 700 0 0 cm /Im0 Do Q", b""):
        page = w.add_blank_page(612, 792)
        st = DecodedStreamObject()
        st.set_data(ops)
        page[NameObject("/Contents")] = w._add_object(st)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
                                                           NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): w._add_object(img.clone(w))})})
    buf = BytesIO()
    w.write(buf)
    doc = extract_document(buf.getvalue(), "a.pdf")
    assert doc.text == "[Page 1]\nNoi dung trang mot"
    assert (doc.provenance["page_count"], doc.provenance["pages_unread"], doc.provenance["pages_picture"]) == (3, [2], [])


def test_chung_vai_trang_khong_bi_bao_giong():
    page = lambda k: " ".join(f"tu{k}x{i}" for i in range(30))
    mine = [SourceChunk(f"c{k}", "s", "a.pdf", page(k), k) for k in range(8)]
    level = lambda n: next((i["level"] for i in quality_report(mine, [SourceChunk(f"o{k}", "o", "b.pdf", page(k), k) for k in range(n)])["issues"]
                            if i["code"] == "near_duplicate_docs"), None)
    assert [level(0), level(1), level(2)] == [None, "low", "medium"]
