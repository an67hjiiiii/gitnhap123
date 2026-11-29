"""Lỗi do bộ SDE (phần dev) phát hiện 29/11: Điều không dấu, khóa nhầm một nguồn, mã hồ sơ trùng."""
from app.analysis.domain_tools import evaluate_roster
from app.core.types import SourceChunk
from app.research.input_normalizer import normalize_user_input
from app.research.knowledge_source import has_relevant_document_evidence
from app.retrieval.source_focus import asks_other_kind


def chunk(sid, name, text):
    return SourceChunk(f"{sid}_c0", sid, name, text, 0)


def test_dieu_khong_dau_va_dieu_bi_loai():
    n = normalize_user_input("dieu 7 noi j? ko lay dieu 8")
    assert "điều 7" in n.normalized and "điều 8" in n.normalized
    assert "điều 7" in n.retrieval_query and "điều 8" not in n.retrieval_query
    assert "dieu kien" in normalize_user_input("dieu kien la gi").normalized  # chỉ đổi khi có số đi kèm
    assert "điều 5" in normalize_user_input("Không áp dụng điều 5 khi nào?").retrieval_query


def test_hoi_dich_danh_dieu_khong_bi_coi_la_lac_de():
    c = [chunk("s1", "a.md", "Điều 7. Giờ làm\nLàm việc từ 8 giờ.")]
    assert has_relevant_document_evidence("điều 7 gồm gì", c, bound=False)[0]
    assert not has_relevant_document_evidence("điều 99 gồm gì", c, bound=False)[1] == "article_locator"


def test_khong_khoa_mot_nguon_khi_cau_hoi_neu_loai_van_ban_khac():
    cs = [chunk("s1", "hd.md", "# HỢP ĐỒNG THUÊ XE"), chunk("s2", "qc.md", "# QUY CHẾ CHI TIÊU"), chunk("s3", "bc.md", "# BÁO CÁO")]
    assert asks_other_kind("Giá hợp đồng thuê xe và mức trần theo quy chế?", cs, ["s1"])
    assert not asks_other_kind("Hợp đồng thuê xe có giá bao nhiêu?", cs, ["s1"])
    assert not asks_other_kind("Giá hợp đồng thuê xe theo thông tư?", cs, ["s1"])  # không có nguồn loại đó


def test_canh_bao_ma_ho_so_trung_va_trong():
    r = evaluate_roster([{"label": "Điểm", "op": ">=", "value": 5, "column": 1}], ["Mã", "Điểm"],
                        [["A1", "6"], ["a1 ", "4"], ["", "7"], ["B2", "9"]], 0)
    assert len(r["warnings"]) == 2 and "2, 3" in r["warnings"][0] and "hàng 4" in r["warnings"][1]
    assert [x["status"] for x in r["results"]] == ["PASS", "FAIL", "PASS", "PASS"]  # chỉ cảnh báo, không đổi kết quả


def test_ngay_co_mui_gio_khong_bi_coi_la_khong_han():
    """PostgreSQL trả ngày có múi giờ; bản cũ trả None nên lời mời hết hạn vẫn dùng được (e2e_20)."""
    from datetime import datetime, timezone
    from app.api.org import _aware
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert _aware(t) == t and _aware(t.replace(tzinfo=None)) == t and _aware(None) is None


def test_yeu_cau_khong_chung_tu_nao_voi_doan_trich():
    from app.analysis.traceability import _no_shared_words
    doan = "POST /lich-hen tạo lịch hẹn và trả về mã đặt lịch"
    assert _no_shared_words("Hệ thống phản hồi nhanh.", doan)
    assert not _no_shared_words("Người dùng đặt lịch hẹn.", doan)
    assert not _no_shared_words("The system responds fast.", doan)  # khác ngôn ngữ: không kết luận


def test_dieu_mat_so_trong_cau_tra_loi():
    from app.research.vanilla import fill_article_number, lost_article_number
    assert lost_article_number("Theo Điều : Nghỉ phép") and lost_article_number("Theo Điều ...")
    assert not lost_article_number("Theo Điều 1: Nghỉ phép") and not lost_article_number("Điều kiện: đủ 5 năm")
    assert fill_article_number("Theo Điều : x", [chunk("s", "a", "Điều 7. A")]) == "Theo Điều 7: x"
    hai = [chunk("s", "a", "Điều 7. A\nĐiều 8. B")]
    assert fill_article_number("Theo Điều : x", hai) == "Theo Điều : x"  # hai Điều: không đoán


def test_hoi_con_so_dung_chu_de_khong_chuyen_sang_kien_thuc_chung():
    from app.research.knowledge_source import asks_document_fact
    assert asks_document_fact("Phụ cấp ca đêm là bao nhiêu?", True)
    assert not asks_document_fact("Phụ cấp ca đêm là bao nhiêu?", False)  # lạc đề tài liệu: vẫn được dùng kiến thức chung
    assert not asks_document_fact("Phụ cấp là gì?", True)


def test_dieu_kien_rieng_cua_nhom_khong_ap_cho_nguoi_ngoai_nhom():
    from app.analysis.casework import not_applicable as na
    rieng = "Giáo viên trường công lập phải có chứng chỉ."
    assert na(rieng, "Giáo viên trường ngoài công lập, dạy 5 năm.")
    assert not na(rieng, "Giáo viên trường công lập, dạy 5 năm.")
    assert na("Giáo viên trường ngoài công lập không bắt buộc có chứng chỉ.", "Giáo viên trường công lập, dạy 5 năm.")
    assert not na("Ứng viên phải thuộc trường công lập.", "Giáo viên trường ngoài công lập.")  # chính là điều kiện
    assert not na("Dạy từ 5 năm trở lên.", "Giáo viên trường ngoài công lập.")


def test_liet_ke_noi_dung_khong_phai_hoi_danh_sach_kho():
    from app.research.product_intents import is_library_question as lib
    assert not lib("Liệt kê endpoint có trong tài liệu.")
    assert not lib("Hai bản có mâu thuẫn không? Liệt kê các bảng trong tài liệu.")
    assert lib("Liệt kê các tài liệu trong kho") and lib("Kho đang có những tài liệu gì?")


def test_hoi_anh_huong_khi_so_phien_ban():
    from app.research.version_answer import answer
    cu, moi = "Điều 1. Nghỉ phép\nNhân viên nghỉ 12 ngày.\n\nĐiều 2. Xe\nBảo vệ giữ xe.", "Điều 1. Nghỉ phép\nNhân viên nghỉ 14 ngày.\n\nĐiều 2. Xe\nBảo vệ giữ xe."
    out = answer(("a", "cu", cu), ("b", "moi", moi), {}, "thay đổi gì và ảnh hưởng tới ai?")[0]
    phan = out.split("Có thể ảnh hưởng")[1]
    assert "nhân viên" in phan and "bảo vệ" not in phan and "suy ra" in phan  # Điều không đổi thì không kể
    assert "Có thể ảnh hưởng" not in answer(("a", "cu", cu), ("b", "moi", moi), {}, "thay đổi gì?")[0]
