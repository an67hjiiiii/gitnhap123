"""Hồi quy bộ định tuyến kỹ năng ô chat (29/11): các câu đã thử thật trong đợt rà Kỹ năng 28/11."""
import pytest

from app.analysis.skill_router import SKILLS, route_skill

DOCS = ["contract", "regulation", "policy", None]


@pytest.mark.parametrize("question, skill", [
    ("Hợp đồng này có điều khoản nào bất lợi cho tôi không?", "contract_review"),  # trước: bị coi là 2 vế
    ("Kiểm tra hợp đồng giúp tôi", "contract_review"),
    ("Nghỉ phép 3 ngày cần ai ký?", "approver"),  # trước: thiếu "ai ký"
    ("Tạm ứng 7 triệu thì ai duyệt?", "approver"),
    ("Quy chế mới khác gì quy chế cũ?", "compare"),  # trước: không nhận
    ("So sánh quy chế 2024 và 2026", "compare"),
    ("Văn bản 05/2024/QĐ-MA còn hiệu lực không?", "validity"),
    ("Điều 4 quy định gì?", "lookup"),
    ("Tạo bộ câu hỏi thường gặp từ nội quy", "faq"),
    ("Tạo 5 câu hỏi trắc nghiệm về khóa chính", "quiz"),
    ("Tôi làm 6 năm có được nghỉ 13 ngày phép không?", "conditions"),
    ("Thủ tục xin nghỉ phép thế nào?", "procedure"),
])
def test_routes_to_expected_skill(question, skill):
    hit = route_skill(question, DOCS)
    assert hit and hit["skill"] == skill


@pytest.mark.parametrize("question", [
    "Rà soát hợp đồng rồi đề xuất kế hoạch sửa các điều khoản rủi ro",
    "Hiệu lực của hợp đồng là bao lâu?",  # điều khoản thời hạn, không phải hiệu lực văn bản
    "Tạm ứng 7 triệu thì ai duyệt và được trả bao nhiêu?",  # thật sự hai vế
    "So sánh chi phí công tác trong tỉnh và ngoài tỉnh",
])
def test_left_to_pipeline(question):
    assert route_skill(question, DOCS) is None


def test_chat_skill_names_match_skills_page():
    assert SKILLS["quiz"][0] == "Tạo câu hỏi ôn tập" and SKILLS["approver"][0] == "Duyệt đơn từ"


def test_compose_a_guide_goes_to_orchestration_not_procedure_skill():
    # 12/12: "soạn bản hướng dẫn … các bước theo thứ tự" là soạn tài liệu nhiều phần, kỹ năng quy trình chỉ trả danh sách bước
    from app.analysis.skill_router import route_skill
    assert route_skill("Dựa trên tài liệu công ty, hãy soạn bản hướng dẫn cho thực tập sinh: các bước theo thứ tự và cách tính tiền.", []) is None
    assert route_skill("Các bước xử lý khiếu nại của khách", [])["skill"] == "procedure"


def test_danh_sach_viec_danh_so_khong_gom_vao_mot_ky_nang():
    from app.analysis.skill_router import route_skill
    q = "Lập giúp tôi báo giá nháp. Tôi cần ba việc:\n1. Tính tổng tiền hàng.\n2. Đơn này có được miễn phí giao hàng không, vì sao.\n3. Phải xác nhận việc gì."
    assert route_skill(q, []) is None
    assert route_skill("Đơn này có được miễn phí giao hàng không", [])["skill"] == "conditions"
