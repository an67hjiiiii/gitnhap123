"""Lõi nghiệp vụ Trang `Soạn thảo AI` đa tài liệu vận hành bởi đội 11 Agent thật (OFFICE_PACK).

Quy trình 4 chặng khoa học bám sát đề tài C1SE.27:
1. Orchestrator (`suggest_outline`): đọc tên và tóm lược tài liệu nguồn đã chọn, lập dàn ý 3–6 mục
   và phân công đúng chuyên gia trong đội 11 Agent (`select_agents(..., pack="office")`).
2. RAG Specialist (`_retrieve_section_evidence`): truy xuất riêng theo từng mục (Hybrid BM25 + Vector)
   và phân bổ ngữ cảnh có kiểm soát ngân sách token, tránh nhồi trùng lặp.
3. Chuyên gia chuyên môn (`draft_section` / `rewrite_section`): biên soạn nội dung Markdown tiếng Việt
   theo giọng văn đã chọn, dùng structured JSON + `/no_think` để triệt tiêu chuỗi suy nghĩ rác.
4. Reviewer (hậu kiểm xác định tại máy): xác thực mã trích dẫn (`resolve_citations`), tính phép toán
   (`apply_calc`), phát hiện số liệu/Điều khoản chưa có nguyên văn trong nguồn (`unsupported_numbers`,
   `unsupported_articles`) và gắn nhãn độ tin cậy trung thực (`COMPLETE` / `PARTIAL` / `NO_EVIDENCE`).
"""

from __future__ import annotations

import json
import re
import time
from difflib import SequenceMatcher
from typing import Any, Callable

from app.analysis.domain_tools import document_validity
from app.analysis.traceability import bm25_rank, evidence_for
from app.api.office import AGENT_PERSONAS
from app.core.answer_checks import (
    apply_calc,
    clean as clean_answer_text,
    sanitize_evidence_text,
    unsupported_articles,
    unsupported_identifiers,
    unsupported_numbers,
)
from app.core.citations import resolve_citations
from app.core.config import RuntimeConfig
from app.core.types import RunMetrics, SourceChunk
from app.research.agent_selection import select_agents
from app.research.effective_docs import current_versions
from app.research.reviewer import review_answer, reviewer_enabled, revision_note
from app.research.version_answer import answer as version_answer, is_version_compare_question, pick_pair
from app.research.registry import OFFICE_PACK

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_LEADING_NUM_RE = re.compile(
    r"^(?:(?:phần|mục|chương)\s+)?(?:\d+(?:\.\d+)*|[IVXLCDM]+)\s*[.):\-–]\s+",
    re.IGNORECASE,
)
_INLINE_CHUNK_GROUP_RE = re.compile(
    r"\s*[\[(]\s*(?:(?:nguồn|mã\s*đoạn|tham\s*chiếu|trích\s*dẫn)\s*:\s*)?(?:`?src_[A-Za-z0-9_-]{3,}(?:_c\d{1,6})?`?(?:\s*[,;/]\s*)?)+\s*[\])]",
    re.IGNORECASE,
)
_INLINE_CHUNK_TAG_RE = re.compile(r"\s*`?src_[A-Za-z0-9_-]{3,}(?:_c\d{1,6})?`?", re.IGNORECASE)


def _clean_section_title(raw: str) -> str:
    """Loại bỏ tiền tố đánh số lặp (VD: '1. ', 'I. ', 'Mục 2: ') và mã đoạn nếu có khỏi tiêu đề mục."""
    cleaned = _strip_inline_chunk_tags(raw or "")
    for _ in range(2):
        nxt = _LEADING_NUM_RE.sub("", cleaned).strip()
        if not nxt or nxt == cleaned:
            break
        cleaned = nxt
    return cleaned[:160]


def _strip_inline_chunk_tags(text: str) -> str:
    """Xóa sạch mọi biến thể mã đoạn nội bộ (src_..._c0001, danh sách trong ngoặc, backtick) khỏi văn bản hiển thị."""
    out = _INLINE_CHUNK_GROUP_RE.sub("", text or "")
    out = _INLINE_CHUNK_TAG_RE.sub("", out)
    out = re.sub(r"\(\s*(?:(?:nguồn|mã\s*đoạn|tham\s*chiếu)\s*:)?\s*[,;:/\s-]*\)", "", out, flags=re.IGNORECASE)
    out = re.sub(r"\[\s*[,;:/\s-]*\]", "", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    return out.strip()

COMPOSER_SPECIALISTS: tuple[str, ...] = (
    "integrator",
    "analyst",
    "software",
    "business",
    "marketing",
    "hr",
    "finance",
    "education",
)

COMPOSER_TONES: dict[str, dict[str, str]] = {
    "formal": {
        "id": "formal",
        "label": "Trang trọng",
        "description": "Văn phong hành chính, chuẩn mực, rõ căn cứ — phù hợp trình lãnh đạo, đối tác, hội đồng.",
        "instruction": "Viết bằng văn phong trang trọng, hành chính, khách quan, mạch lạc, rõ căn cứ.",
    },
    "concise": {
        "id": "concise",
        "label": "Súc tích",
        "description": "Gọn gàng, ưu tiên gạch đầu dòng và kết luận trước — phù hợp đọc nhanh, email, thông báo.",
        "instruction": "Viết cực kỳ súc tích, đi thẳng vào trọng tâm, ưu tiên gạch đầu dòng ngắn gọn và nổi bật số liệu chính.",
    },
    "technical": {
        "id": "technical",
        "label": "Chuyên sâu",
        "description": "Phân tích kỹ thuật/nghiệp vụ chi tiết, giữ đầy đủ điều khoản, thông số và bảng đối chiếu.",
        "instruction": "Viết chuyên sâu, phân tích đầy đủ cơ chế, điều khoản, thông số kỹ thuật/tài chính và đối chiếu cụ thể.",
    },
}

COMPOSER_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "briefing",
        "name": "Tổng hợp tài liệu",
        "short_desc": "Gộp nhiều tài liệu thành một bản đủ ý.",
        "docx_kind": "bao_cao",
        "default_title": "Bản tổng hợp nội dung đa tài liệu",
        "sections": [
            {"title": "Bối cảnh & phạm vi tài liệu", "guidance": "Tóm tắt mục tiêu, đối tượng áp dụng và danh sách các tài liệu nguồn chính."},
            {"title": "Các nội dung & quy định trọng tâm", "guidance": "Tổng hợp có hệ thống các điểm cốt lõi từ tất cả tài liệu đã chọn."},
            {"title": "Số liệu, hạn mức & mốc thời gian quan trọng", "guidance": "Liệt kê đầy đủ con số, tỷ lệ, thời hạn, mức phí/thưởng (lập bảng nếu phù hợp)."},
            {"title": "Điểm cần lưu ý & khuyến nghị", "guidance": "Nêu rõ các điều kiện ngoại lệ, rủi ro hoặc điểm cần kiểm tra thêm."},
        ],
    },
    {
        "id": "announcement",
        "name": "Thông báo",
        "short_desc": "Phổ biến quy định, thay đổi cho tập thể.",
        "docx_kind": "thong_bao",
        "default_title": "Thông báo triển khai nội dung theo tài liệu",
        "sections": [
            {"title": "Mục đích & đối tượng áp dụng", "guidance": "Nêu ngắn gọn lý do ban hành, căn cứ văn bản và nhóm đối tượng chịu tác động."},
            {"title": "Nội dung chính & quy định cần nắm", "guidance": "Trình bày rõ ràng các quy định, thay đổi hoặc yêu cầu cốt lõi dễ đọc."},
            {"title": "Thời hạn & hướng dẫn thực hiện", "guidance": "Nêu cụ thể các bước thực hiện, mốc thời gian, biểu mẫu hoặc đầu mối nộp hồ sơ."},
            {"title": "Liên hệ giải đáp & lưu ý", "guidance": "Ghi nhận đầu mối phụ trách, chế tài (nếu có) và các lưu ý quan trọng."},
        ],
    },
    {
        "id": "comparison",
        "name": "So sánh phương án",
        "short_desc": "Bảng đối chiếu và khuyến nghị lựa chọn.",
        "docx_kind": "bao_cao",
        "default_title": "Báo cáo so sánh & đánh giá phương án",
        "sections": [
            {"title": "Mục tiêu & tiêu chí so sánh", "guidance": "Xác định các phương án/tài liệu được đối chiếu và bộ tiêu chí đánh giá chính."},
            {"title": "Bảng đối chiếu tổng hợp", "guidance": "Lập bảng Markdown so sánh trực tiếp theo từng tiêu chí, giữ nguyên số liệu gốc."},
            {"title": "Phân tích ưu điểm & hạn chế từng phương án", "guidance": "Đánh giá công bằng điểm mạnh, điểm yếu và rủi ro của từng lựa chọn."},
            {"title": "Khuyến nghị lựa chọn", "guidance": "Đưa ra đề xuất phương án phù hợp nhất dựa trên dữ liệu đã phân tích."},
        ],
    },
    {
        "id": "plan",
        "name": "Kế hoạch",
        "short_desc": "Giai đoạn, phân công, nguồn lực, rủi ro.",
        "docx_kind": "bao_cao",
        "default_title": "Kế hoạch triển khai thực hiện",
        "sections": [
            {"title": "Mục tiêu & kết quả đầu ra", "guidance": "Làm rõ mục tiêu cần đạt, chỉ tiêu đo lường và phạm vi công việc theo tài liệu."},
            {"title": "Các giai đoạn & hạng mục công việc", "guidance": "Chia rõ tiến độ theo từng giai đoạn, đầu việc cụ thể và mốc hoàn thành."},
            {"title": "Phân công trách nhiệm & nguồn lực", "guidance": "Nêu rõ vai trò, đơn vị/nhân sự phụ trách, ngân sách hoặc hạ tầng cần thiết."},
            {"title": "Rủi ro & biện pháp kiểm soát", "guidance": "Chỉ ra các trở ngại tiềm ẩn và phương án xử lý/phòng ngừa."},
        ],
    },
    {
        "id": "report",
        "name": "Báo cáo, tờ trình",
        "short_desc": "Hiện trạng, vấn đề và kiến nghị phê duyệt.",
        "docx_kind": "to_trinh",
        "default_title": "Báo cáo tổng hợp & Tờ trình đề xuất",
        "sections": [
            {"title": "Tóm tắt điều hành", "guidance": "Khái quát toàn bộ bức tranh, kết luận chính và nội dung xin phê duyệt trong 4–6 dòng."},
            {"title": "Hiện trạng & số liệu thực tế", "guidance": "Tổng hợp số liệu đo đạc, kết quả đạt được và diễn biến nổi bật từ các tài liệu nguồn."},
            {"title": "Vấn đề tồn đọng & nguyên nhân", "guidance": "Phân tích rõ các điểm nghẽn, chênh lệch hoặc hạn chế đang gặp phải."},
            {"title": "Đề xuất & kiến nghị phê duyệt", "guidance": "Trình bày cụ thể các kiến nghị, nguồn lực cần cấp và bước tiếp theo sau khi duyệt."},
        ],
    },
    {
        "id": "compliance",
        "name": "Rà soát tuân thủ",
        "short_desc": "Điểm đạt, điểm thiếu và cách khắc phục.",
        "docx_kind": "bien_ban",
        "default_title": "Biên bản rà soát tuân thủ tài liệu",
        "sections": [
            {"title": "Phạm vi & căn cứ đối chiếu", "guidance": "Liệt kê các văn bản quy định/tiêu chuẩn làm chuẩn và đối tượng được rà soát."},
            {"title": "Các hạng mục đạt yêu cầu", "guidance": "Ghi nhận những nội dung đã tuân thủ đầy đủ kèm trích dẫn điều khoản."},
            {"title": "Điểm thiếu, sai lệch hoặc rủi ro tuân thủ", "guidance": "Chỉ rõ từng hạng mục chưa đáp ứng, mâu thuẫn hoặc thiếu chứng từ căn cứ."},
            {"title": "Hành động khắc phục & thời hạn đề xuất", "guidance": "Đề xuất biện pháp chỉnh sửa, đơn vị chịu trách nhiệm và mức ưu tiên."},
        ],
    },
    {
        "id": "official_letter", "group": "admin", "layout": "letter",
        "name": "Công văn", "short_desc": "Gửi cơ quan, đối tác: nêu việc, căn cứ và đề nghị.",
        "docx_kind": "cong_van", "default_title": "Về việc triển khai nội dung theo tài liệu",
        "fields": [{"key": "recipient", "label": "Kính gửi", "hint": "Cơ quan, đơn vị nhận"}, {"key": "signer", "label": "Người ký", "hint": "Họ tên, chức vụ"}, {"key": "deadline", "label": "Hạn phản hồi", "hint": "Ví dụ 15/12/2026"}],
        "sections": [
            {"title": "Căn cứ và lý do", "guidance": "Một đoạn nêu căn cứ văn bản và lý do gửi công văn."},
            {"title": "Nội dung", "guidance": "Trình bày nội dung cần thông tin hoặc trao đổi, đúng số liệu trong tài liệu."},
            {"title": "Đề nghị", "guidance": "Nêu rõ đề nghị với bên nhận và thời hạn nếu tài liệu hoặc người dùng có nêu."},
        ],
    },
    {
        "id": "decision", "group": "admin", "layout": "numbered",
        "name": "Quyết định", "short_desc": "Căn cứ, các điều quyết định, trách nhiệm thi hành.",
        "docx_kind": "quyet_dinh", "default_title": "Quyết định về việc ban hành nội dung theo tài liệu",
        "fields": [{"key": "signer", "label": "Người ký", "hint": "Họ tên, chức vụ"}, {"key": "effective", "label": "Hiệu lực từ", "hint": "Ví dụ 01/01/2027"}],
        "sections": [
            {"title": "Căn cứ ban hành", "guidance": "Liệt kê các căn cứ có trong tài liệu, mỗi căn cứ một dòng."},
            {"title": "Nội dung quyết định", "guidance": "Viết thành các Điều rõ ràng, ngắn gọn, bám đúng tài liệu."},
            {"title": "Trách nhiệm và hiệu lực thi hành", "guidance": "Đơn vị, cá nhân chịu trách nhiệm và thời điểm hiệu lực."},
        ],
    },
    {
        "id": "minutes", "group": "admin", "layout": "numbered",
        "name": "Biên bản họp", "short_desc": "Thành phần, diễn biến, kết luận và việc cần làm.",
        "docx_kind": "bien_ban", "default_title": "Biên bản họp",
        "fields": [{"key": "time", "label": "Thời gian, địa điểm", "hint": "Ví dụ 9h ngày 30/11, phòng họp 2"}, {"key": "attendees", "label": "Thành phần", "hint": "Chủ trì, thư ký, người dự"}],
        "sections": [
            {"title": "Thời gian, địa điểm, thành phần", "guidance": "Ghi đúng thông tin người dùng cung cấp hoặc có trong tài liệu; thiếu thì ghi rõ là thiếu."},
            {"title": "Nội dung trao đổi", "guidance": "Tóm tắt từng vấn đề đã bàn và ý kiến chính."},
            {"title": "Kết luận và phân công", "guidance": "Lập bảng: việc, người phụ trách, thời hạn."},
        ],
    },
    {
        "id": "email", "group": "work", "layout": "letter",
        "name": "Email công việc", "short_desc": "Thư ngắn, vào thẳng việc, có lời chào và lời kết.",
        "docx_kind": "thong_bao", "default_title": "Thông tin cần bạn nắm",
        "fields": [{"key": "recipient", "label": "Gửi tới", "hint": "Anh/chị, nhóm, khách hàng"}, {"key": "signer", "label": "Người gửi", "hint": "Tên của bạn"}, {"key": "deadline", "label": "Cần phản hồi trước", "hint": "Ngày, giờ"}],
        "sections": [
            {"title": "Mở đầu", "guidance": "Một đến hai câu nêu lý do viết thư. Không viết lời chào, không ký tên."},
            {"title": "Nội dung chính", "guidance": "Các ý cần người nhận nắm, ngắn gọn, đúng số liệu."},
            {"title": "Việc cần làm", "guidance": "Việc người nhận cần làm và thời hạn nếu có. Không viết lời chào kết."},
        ],
    },
    {
        "id": "application", "group": "work", "layout": "letter",
        "name": "Thư xin việc, thực tập", "short_desc": "Giới thiệu bản thân theo hồ sơ, nêu chỗ phù hợp và xin phỏng vấn.",
        "docx_kind": "thong_bao", "default_title": "Thư ứng tuyển",
        "fields": [{"key": "recipient", "label": "Gửi tới", "hint": "Phòng, công ty"}, {"key": "signer", "label": "Người gửi", "hint": "Tên của bạn"}],
        "sections": [
            {"title": "Lý do viết thư", "guidance": "Hai đến ba câu: em là ai, học ngành gì, xin vào vị trí nào. Không kể kinh nghiệm hay kỹ năng."},
            {"title": "Kinh nghiệm và kỹ năng phù hợp", "guidance": "Một đến hai đoạn, kể kinh nghiệm và kỹ năng có trong hồ sơ, nói vì sao hợp với nơi nhận. Không giới thiệu lại tên, trường, ngành. Không xin phỏng vấn ở mục này."},
            {"title": "Nguyện vọng", "guidance": "Hai đến ba câu: số ngày đi làm mỗi tuần nếu hồ sơ có ghi, xin một buổi phỏng vấn, lời cảm ơn. Không đặt hạn trả lời cho nơi nhận, không tự thêm ngày."},
        ],
    },
    {
        "id": "proposal", "group": "work", "layout": "numbered",
        "name": "Đề xuất", "short_desc": "Vấn đề, giải pháp, chi phí, lợi ích và bước tiếp theo.",
        "docx_kind": "to_trinh", "default_title": "Đề xuất thực hiện",
        "fields": [{"key": "recipient", "label": "Trình", "hint": "Người duyệt"}, {"key": "budget", "label": "Ngân sách dự kiến", "hint": "Nếu có"}],
        "sections": [
            {"title": "Vấn đề cần giải quyết", "guidance": "Nêu vấn đề bằng số liệu, dẫn chứng trong tài liệu."},
            {"title": "Giải pháp đề xuất", "guidance": "Mô tả giải pháp và phạm vi."},
            {"title": "Chi phí và lợi ích", "guidance": "Lập bảng chi phí, lợi ích chỉ từ số liệu có thật."},
            {"title": "Rủi ro và bước tiếp theo", "guidance": "Rủi ro chính và việc cần làm ngay khi được duyệt."},
        ],
    },
    {
        "id": "progress", "group": "work", "layout": "numbered",
        "name": "Báo cáo tiến độ", "short_desc": "Đã làm, đang làm, vướng mắc và kế hoạch kỳ tới.",
        "docx_kind": "bao_cao", "default_title": "Báo cáo tiến độ",
        "fields": [{"key": "period", "label": "Kỳ báo cáo", "hint": "Ví dụ tuần 48, tháng 11"}, {"key": "recipient", "label": "Gửi", "hint": "Người nhận báo cáo"}],
        "sections": [
            {"title": "Kết quả trong kỳ", "guidance": "Việc đã hoàn thành kèm số liệu."},
            {"title": "Việc đang làm", "guidance": "Lập bảng: việc, tình trạng, hạn."},
            {"title": "Vướng mắc", "guidance": "Vấn đề và hỗ trợ cần thiết."},
            {"title": "Kế hoạch kỳ tới", "guidance": "Việc sẽ làm và mốc thời gian."},
        ],
    },
    {
        "id": "guide", "group": "knowledge", "layout": "numbered",
        "name": "Hướng dẫn từng bước", "short_desc": "Biến quy định thành các bước làm theo được.",
        "docx_kind": "bao_cao", "default_title": "Hướng dẫn thực hiện",
        "fields": [{"key": "audience", "label": "Dành cho", "hint": "Ví dụ nhân viên mới"}],
        "sections": [
            {"title": "Khi nào áp dụng", "guidance": "Đối tượng và điều kiện áp dụng."},
            {"title": "Chuẩn bị", "guidance": "Giấy tờ, điều kiện cần có trước khi làm."},
            {"title": "Các bước thực hiện", "guidance": "Đánh số từng bước: ai làm, làm gì, trong bao lâu."},
            {"title": "Lưu ý thường gặp", "guidance": "Ngoại lệ, lỗi hay gặp và cách xử lý theo tài liệu."},
        ],
    },
    {
        "id": "faq", "group": "knowledge", "layout": "numbered",
        "name": "Sổ tay hỏi đáp", "short_desc": "Các câu hay hỏi kèm câu trả lời đúng tài liệu.",
        "docx_kind": "bao_cao", "default_title": "Sổ tay hỏi đáp",
        "fields": [{"key": "audience", "label": "Dành cho", "hint": "Ai sẽ đọc"}],
        "sections": [
            {"title": "Câu hỏi chung", "guidance": "4 đến 6 cặp Hỏi và Đáp ngắn về quy định chung. Mỗi câu hỏi in đậm."},
            {"title": "Điều kiện và thủ tục", "guidance": "4 đến 6 cặp Hỏi và Đáp về điều kiện, hồ sơ, các bước."},
            {"title": "Trường hợp đặc biệt", "guidance": "3 đến 5 cặp Hỏi và Đáp về ngoại lệ, thời hạn, hậu quả."},
        ],
    },
    {
        "id": "lesson", "group": "knowledge", "layout": "numbered",
        "name": "Đề cương bài giảng", "short_desc": "Mục tiêu, nội dung, hoạt động và câu hỏi kiểm tra.",
        "docx_kind": "de_cuong", "default_title": "Đề cương bài giảng",
        "fields": [{"key": "audience", "label": "Người học", "hint": "Ví dụ sinh viên năm 2"}, {"key": "duration", "label": "Thời lượng", "hint": "Ví dụ 90 phút"}],
        "sections": [
            {"title": "Mục tiêu bài học", "guidance": "Người học biết, hiểu, làm được gì."},
            {"title": "Nội dung trọng tâm", "guidance": "Khái niệm chính và giải thích theo tài liệu."},
            {"title": "Ví dụ và hoạt động", "guidance": "Ví dụ lấy từ tài liệu và hoạt động trên lớp."},
            {"title": "Câu hỏi kiểm tra", "guidance": "5 câu hỏi kèm đáp án đúng theo tài liệu."},
        ],
    },
    {
        "id": "custom",
        "name": "Dàn ý tự do",
        "short_desc": "Tự đặt các mục theo ý bạn.",
        "docx_kind": "bao_cao",
        "default_title": "Văn bản tổng hợp theo yêu cầu",
        "sections": [
            {"title": "Tổng quan vấn đề", "guidance": "Trình bày bối cảnh và các thông tin cốt lõi liên quan đến yêu cầu."},
            {"title": "Phân tích chi tiết", "guidance": "Phân tích sâu các nội dung chính dựa trên tài liệu nguồn."},
            {"title": "Kết luận & hành động tiếp theo", "guidance": "Tóm tắt các điểm chốt và đề xuất bước triển khai tiếp theo."},
        ],
    },
]

_GROUP = {"report": "admin", "announcement": "admin", "compliance": "check", "comparison": "check", "plan": "work",
          "briefing": "knowledge", "custom": "custom"}
_FIELDS: dict[str, list[dict[str, str]]] = {
    "report": [{"key": "recipient", "label": "Kính trình", "hint": "Người hoặc cấp phê duyệt"}, {"key": "signer", "label": "Người trình", "hint": "Họ tên, đơn vị"}],
    "announcement": [{"key": "recipient", "label": "Gửi tới", "hint": "Toàn thể nhân viên, lớp, phòng ban"}, {"key": "effective", "label": "Áp dụng từ", "hint": "Ngày có hiệu lực"}],
    "comparison": [{"key": "criteria", "label": "Tiêu chí quan trọng", "hint": "Ví dụ giá, thời hạn, bảo hành"}],
    "plan": [{"key": "period", "label": "Thời gian", "hint": "Ví dụ quý I/2027"}, {"key": "owner", "label": "Phụ trách", "hint": "Đơn vị, cá nhân"}],
    "compliance": [{"key": "target", "label": "Đối tượng rà soát", "hint": "Hồ sơ, hợp đồng, quy trình nào"}],
}
for _t in COMPOSER_TEMPLATES:
    _t.setdefault("group", _GROUP.get(_t["id"], "work"))
    _t.setdefault("layout", "numbered")
    _t.setdefault("fields", _FIELDS.get(_t["id"], []))

COMPOSER_LENGTHS: dict[str, dict[str, Any]] = {
    "short": {"id": "short", "label": "Ngắn", "rule": "Viết ngắn, khoảng 60–110 từ.", "tokens": 650},
    "standard": {"id": "standard", "label": "Vừa", "rule": "", "tokens": 1100},
    "long": {"id": "long", "label": "Dài", "rule": "Viết đầy đủ, khoảng 250–400 từ, nhưng chỉ khi tài liệu có đủ ý; không kéo dài bằng câu chung chung.", "tokens": 1500},
}
_TEMPLATES_BY_ID: dict[str, dict[str, Any]] = {t["id"]: t for t in COMPOSER_TEMPLATES}

_OUTLINE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "guidance": {"type": "string"},
                },
                "required": ["title", "guidance"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "sections"],
    "additionalProperties": False,
}

_SECTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "content": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
        "missing_info": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["content", "citations", "missing_info"],
    "additionalProperties": False,
}


def get_template(template_id: str) -> dict[str, Any]:
    return _TEMPLATES_BY_ID.get(template_id, _TEMPLATES_BY_ID["briefing"])


def get_tone(tone_id: str) -> dict[str, str]:
    return COMPOSER_TONES.get(tone_id, COMPOSER_TONES["formal"])


def get_length(length_id: str) -> dict[str, Any]:
    return COMPOSER_LENGTHS.get(length_id, COMPOSER_LENGTHS["standard"])


def details_block(template_id: str, details: dict[str, str] | None) -> str:
    """Thông tin người dùng tự điền (người nhận, hạn, kỳ…): được phép dùng trong bài dù tài liệu không có."""
    names = {f["key"]: f["label"] for f in get_template(template_id)["fields"]}
    lines = [f"- {names[k]}: {v.strip()}" for k, v in (details or {}).items() if k in names and v.strip()]
    return "THÔNG TIN NGƯỜI DÙNG CUNG CẤP (được dùng nguyên văn):\n" + "\n".join(lines) if lines else ""


def evidence_budget_chars(provider: Any, output_tokens: int) -> int:
    """Chừa chỗ cho lời dặn và phần trả lời trong num_ctx; trước đây nhồi 9.600 ký tự vào 4.096 token nên phần đầu
    (gồm quy tắc không bịa) có thể bị cắt âm thầm. Tiếng Việt với qwen khoảng 2,6 ký tự mỗi token."""
    ctx = int(getattr(provider, "num_ctx", 0) or RuntimeConfig.from_env().ollama_num_ctx)
    return max(1800, min(9600, int((ctx - output_tokens - 1000) * 2.6)))


def pick_sources(chunks: list[SourceChunk], query: str, limit: int = 6) -> list[str]:
    """Tài liệu liên quan nhất tới yêu cầu (BM25 theo đoạn, gộp theo tài liệu). Tài liệu đứng đầu kém xa thì bỏ."""
    ranked = bm25_rank(query, chunks)[:24]
    score: dict[str, float] = {}
    for pos, ch in enumerate(ranked):
        score[ch.source_id] = score.get(ch.source_id, 0.0) + 1.0 / (pos + 2)
    if not score:
        return []
    best = max(score.values())
    return [sid for sid, v in sorted(score.items(), key=lambda kv: -kv[1]) if v >= best * 0.3][:limit]


def agent_metadata(agent_id: str) -> dict[str, str]:
    key = agent_id if agent_id in AGENT_PERSONAS else "integrator"
    if key == "general":
        key = "integrator"
    persona = AGENT_PERSONAS.get(key, AGENT_PERSONAS["integrator"])
    return {
        "agent_id": key,
        "agent_name": persona["name"],
        "agent_title_vi": persona["title_vi"],
        "agent_focus": persona["focus"],
    }


def assign_composer_agent(
    section_title: str,
    guidance: str,
    *,
    requested_agent: str | None = None,
    embed: Callable[[str], tuple[float, ...]] | None = None,
) -> dict[str, str]:
    """Gán đúng chuyên gia trong đội 11 Agent (`OFFICE_PACK`) cho từng mục văn bản."""
    req = (requested_agent or "").strip().lower()
    if req and req != "auto" and req in COMPOSER_SPECIALISTS:
        return agent_metadata(req)

    query = f"{section_title}. {guidance}".strip()
    if not query:
        return agent_metadata("integrator")
    try:
        selection = select_agents(query, embed=embed, pack=OFFICE_PACK)
        primary = str(selection.get("primary") or "general")
    except Exception:
        primary = "general"
    mapped = "integrator" if primary == "general" else primary
    return agent_metadata(mapped)


def _strip_think(raw: str) -> str:
    text = _THINK_RE.sub("", raw or "").strip()
    return _CODE_FENCE_RE.sub("", text).strip()


def _parse_json_object(raw: str) -> dict[str, Any] | None:
    cleaned = _strip_think(raw)
    if not cleaned:
        return None
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(cleaned[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


def _tokens_of(res: Any) -> int:
    usage = getattr(res, "usage", None)
    return int(getattr(usage, "total_tokens", 0) or 0)


async def _generate_json(
    provider: Any,
    *,
    system: str,
    user: str,
    schema: dict[str, Any],
    max_tokens: int,
) -> tuple[dict[str, Any] | None, str, int, int]:
    started = time.perf_counter()
    sys_prompt = f"{system.strip()}\nChỉ trả về duy nhất một đối tượng JSON hợp lệ bằng tiếng Việt, không kèm giải thích ngoài JSON.\n/no_think"
    if hasattr(provider, "generate_structured"):
        res = await provider.generate_structured(
            system=sys_prompt,
            user=user,
            response_schema=schema,
            max_output_tokens=max_tokens,
        )
    else:
        res = await provider.generate(system=sys_prompt, user=user)
    latency_ms = round((time.perf_counter() - started) * 1000)
    raw_text = str(getattr(res, "text", "") or "")
    return _parse_json_object(raw_text), _strip_think(raw_text), latency_ms, _tokens_of(res)


def _build_corpus_preview(chunks: list[SourceChunk], max_chars: int = 3600) -> str:
    by_source: dict[str, list[SourceChunk]] = {}
    for ch in chunks:
        by_source.setdefault(ch.source_id, []).append(ch)
    parts: list[str] = []
    used = 0
    for sid, items in by_source.items():
        items.sort(key=lambda c: c.index)
        first = items[0]
        excerpt = sanitize_evidence_text(" ".join(c.text for c in items[:2]))[:650].strip()
        block = f"- Tài liệu: {first.source_name} ({len(items)} đoạn)\n  Trích đoạn mở đầu: {excerpt}"
        if used + len(block) > max_chars and parts:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


async def suggest_outline(
    provider: Any,
    *,
    template_id: str,
    instruction: str,
    chunks: list[SourceChunk],
    embed: Callable[[str], tuple[float, ...]] | None = None,
    length: str = "standard",
    details: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Orchestrator gợi ý tiêu đề + dàn ý 3–6 mục bám đúng tài liệu nguồn và phân công chuyên gia 11 Agent."""
    template = get_template(template_id)
    preview = _build_corpus_preview(chunks)
    default_sections_text = "\n".join(
        f"  {i + 1}. {s['title']} — {s['guidance']}" for i, s in enumerate(template["sections"])
    )

    system = (
        "Bạn là Orchestrator (Điều phối trưởng) của hệ thống OrchestrIQ Studio. "
        "Nhiệm vụ: lập tiêu đề văn bản và dàn ý gồm 3 đến 5 mục cụ thể bằng tiếng Việt chuẩn mực "
        "để biên soạn văn bản dựa đúng trên các tài liệu nguồn người dùng đã chọn. "
        "Không bịa tên tài liệu hoặc chủ đề hoàn toàn không có trong danh sách tài liệu."
    )
    user = (
        f"Loại văn bản mẫu: {template['name']} ({template['short_desc']})\n"
        f"Khung gợi ý của mẫu:\n{default_sections_text}\n\n"
        f"Yêu cầu trọng tâm của người dùng: {instruction.strip() or '(Không có yêu cầu thêm — bám sát khung mẫu và nội dung các tài liệu nguồn)'}\n\n"
        f"{details_block(template_id, details)}\n"
        f"Tóm lược các tài liệu nguồn đã chọn:\n{preview}\n\n"
        "Hãy trả về JSON gồm `title` (tiêu đề văn bản cụ thể, tiếng Việt) và `sections` "
        f"(mảng {({'short': '2–3', 'long': '4–6'}).get(length, '3–5')} phần tử, mỗi phần tử có `title` ngắn gọn và `guidance` mô tả nội dung cần viết trong 1–2 câu)."
    )

    parsed, _raw, latency_ms, tokens = await _generate_json(
        provider,
        system=system,
        user=user,
        schema=_OUTLINE_SCHEMA,
        max_tokens=700,
    )

    title = ""
    raw_sections: list[dict[str, str]] = []
    if isinstance(parsed, dict):
        if isinstance(parsed.get("title"), str) and parsed["title"].strip():
            title = parsed["title"].strip()[:200]
        if isinstance(parsed.get("sections"), list):
            for item in parsed["sections"][:8]:
                if isinstance(item, dict):
                    st = _clean_section_title(str(item.get("title") or ""))
                    sg = str(item.get("guidance") or "").strip()
                    if st:
                        raw_sections.append({"title": st, "guidance": sg[:500]})

    if not raw_sections:
        raw_sections = [{"title": s["title"], "guidance": s["guidance"]} for s in template["sections"]]
    if not title:
        title = (instruction.strip()[:120] if instruction.strip() else template["default_title"])

    sections_out: list[dict[str, Any]] = []
    for idx, sec in enumerate(raw_sections, start=1):
        meta = assign_composer_agent(sec["title"], sec["guidance"], embed=embed)
        sections_out.append({
            "id": f"sec_{idx}",
            "title": sec["title"],
            "guidance": sec["guidance"],
            "agent_id": meta["agent_id"],
            "agent_name": meta["agent_name"],
            "agent_title_vi": meta["agent_title_vi"],
        })

    return {
        "title": title,
        "template_id": template["id"],
        "docx_kind": template["docx_kind"],
        "sections": sections_out,
        "latency_ms": latency_ms,
        "total_tokens": tokens,
    }


def _retrieve_section_evidence(
    pipeline: Any,
    *,
    query: str,
    all_chunks: list[SourceChunk],
    source_ids: list[str],
    top_k: int = 6,
) -> list[SourceChunk]:
    """RAG Specialist: truy xuất Hybrid (BM25 + Vector) riêng cho từng mục và bảo đảm bao phủ đủ tài liệu nguồn đã chọn."""
    min_score = RuntimeConfig.from_env().retrieval_min_score
    effective_k = max(top_k, min(12, len(source_ids) * 2)) if len(source_ids) >= 2 else top_k
    selected = evidence_for(
        pipeline,
        query,
        all_chunks,
        top_k=effective_k,
        min_score=min_score,
        source_ids=source_ids,
    )

    by_id: dict[str, SourceChunk] = {}
    ordered: list[SourceChunk] = []
    for ch in selected:
        if ch.chunk_id not in by_id:
            by_id[ch.chunk_id] = ch
            ordered.append(ch)

    # Bảo đảm phân bổ ngữ cảnh đa tài liệu (Overlap-Aware Context Allocation):
    # Khi người dùng chủ động chọn 2..8 tài liệu (VD: 3 báo giá NCC, 4 file báo cáo học kỳ),
    # không để tài liệu nào bị lọt khỏi ngữ cảnh truy xuất.
    supplemented: list[SourceChunk] = []
    covered_sources = {c.source_id for c in ordered}
    missing_sources = [sid for sid in source_ids[:8] if sid not in covered_sources]
    if missing_sources:
        chunks_by_src: dict[str, list[SourceChunk]] = {}
        for ch in all_chunks:
            chunks_by_src.setdefault(ch.source_id, []).append(ch)
        for sid in missing_sources:
            src_chunks = sorted(chunks_by_src.get(sid) or [], key=lambda c: c.index)
            if not src_chunks:
                continue
            per_src = evidence_for(
                pipeline,
                query,
                src_chunks,
                top_k=1,
                min_score=0.0,
                source_ids=[sid],
            )
            chosen = per_src[0] if per_src else src_chunks[0]
            if chosen.chunk_id not in by_id:
                by_id[chosen.chunk_id] = chosen
                supplemented.append(chosen)

    if ordered or supplemented:
        cap = max(effective_k, min(12, len(source_ids) + 4))
        # DS-11: luôn giữ đủ các nguồn vừa bù đa tài liệu, chỉ rút bớt phần dư của các nguồn ban đầu
        keep_base = max(0, cap - len(supplemented))
        return (ordered[:keep_base] + supplemented)[:cap]

    fallback: list[SourceChunk] = []
    seen_sources: set[str] = set()
    for ch in sorted(all_chunks, key=lambda c: (c.source_id, c.index)):
        if ch.source_id not in seen_sources:
            seen_sources.add(ch.source_id)
            fallback.append(ch)
            if len(fallback) >= min(6, max(top_k, len(source_ids))):
                break
    return fallback


def verified_changes_block(all_chunks: list[SourceChunk], text: str) -> str:
    """Yêu cầu nói về điểm mới/thay đổi giữa hai bản (cặp bản cũ/bản mới trong nguồn đã chọn): danh sách thay đổi do mã tính,
    đưa cho mọi mục làm căn cứ chung để các mục không viết sai hoặc nói ngược nhau (28/11)."""
    if not is_version_compare_question(text, strict=False):
        return ""
    by_src: dict[str, list[SourceChunk]] = {}
    for c in all_chunks:
        by_src.setdefault(c.source_id, []).append(c)
    for chs in by_src.values():
        chs.sort(key=lambda c: c.index)
    docs = [(sid, chs[0].source_name, "\n\n".join(c.text for c in chs)) for sid, chs in by_src.items()]
    pair = pick_pair(docs, text)
    done = version_answer(pair[0], pair[1], by_src) if pair else None
    if done is None:
        return ""
    body = re.sub(r"\s*\[src_[0-9a-f]+_c\d+\]", "", done[0])
    return ("DANH SÁCH THAY ĐỔI ĐÃ KIỂM CHỨNG BẰNG MÃ (căn cứ chính khi nói về khác biệt giữa hai bản; "
            "điều không có trong danh sách là giữ nguyên, không được viết ngược lại):\n" + body)


def _format_evidence_block(chunks: list[SourceChunk], max_chars: int = 9600) -> str:
    blocks: list[str] = []
    used = 0
    for ch in chunks:
        safe_text = sanitize_evidence_text(ch.text)
        block = f"[{ch.chunk_id}] (Tài liệu: {ch.source_name}, đoạn #{ch.index + 1})\n{safe_text}"
        if used + len(block) > max_chars and blocks:
            break
        blocks.append(block)
        used += len(block)
    return "\n\n---\n\n".join(blocks)


def _fit_evidence(chunks: list[SourceChunk], max_chars: int) -> tuple[str, list[SourceChunk]]:
    """Khối căn cứ vừa ngân sách, kèm đúng các đoạn đã đưa vào (không kiểm chứng bằng đoạn mô hình chưa được đọc)."""
    used, kept = 0, []
    for ch in chunks:
        safe = sanitize_evidence_text(ch.text)
        header_overhead = len(ch.chunk_id) + len(ch.source_name) + 32
        size = len(safe) + header_overhead
        if kept and used + size > max_chars:
            continue  # đoạn này dài quá, thử đoạn sau ngắn hơn
        if not kept and size > max_chars:
            # DS-12: tôn trọng trần max_chars ngay cả với đoạn đầu tiên quá dài
            excerpt_cap = max(120, max_chars - header_overhead)
            ch = SourceChunk(**{**ch.__dict__, 'text': safe[:excerpt_cap].rstrip()})
            size = len(ch.text) + header_overhead
        kept.append(ch)
        used += size
    return _format_evidence_block(kept, max_chars=max_chars), kept


def _format_source_refs(citation_ids: list[str], evidence: list[SourceChunk]) -> list[dict[str, Any]]:
    by_id = {c.chunk_id: c for c in evidence}
    refs: list[dict[str, Any]] = []
    for cid in citation_ids:
        ch = by_id.get(cid)
        if ch is None:
            continue
        refs.append({
            "chunk_id": ch.chunk_id,
            "source_id": ch.source_id,
            "source_name": ch.source_name,
            "index": ch.index,
            "excerpt": ch.text[:260].strip(),
        })
    return refs


def _extract_section_payload(parsed: dict[str, Any] | None, fallback_raw: str) -> tuple[str, list[str], list[str]]:
    if isinstance(parsed, dict):
        content = ""
        for key in ("content", "answer", "text", "summary", "body", "reply"):
            val = parsed.get(key)
            if isinstance(val, str) and val.strip():
                content = val.strip()
                break
        raw_cites = parsed.get("citations")
        cites = [str(x).strip() for x in raw_cites] if isinstance(raw_cites, list) else []
        raw_missing = parsed.get("missing_info")
        missing = [str(x).strip() for x in raw_missing if str(x).strip()] if isinstance(raw_missing, list) else []
        if content:
            return content, cites, missing
    raw = fallback_raw.strip()
    cut = re.search(r'"content"\s*:\s*"((?:[^"\\]|\\.)*)', raw, re.S) if raw.startswith("{") else None
    if cut:  # JSON bị cắt giữa chừng vì hết token: giữ phần content đã viết, không dán JSON thô lên giấy
        try:
            text = json.loads('"' + cut.group(1).rstrip("\\") + '"', strict=False)
        except json.JSONDecodeError:
            text = cut.group(1).replace("\\n", "\n").replace('\\"', '"')
        return text.strip(), re.findall(r"src_[A-Za-z0-9_-]+_c\d+", raw[cut.end():]), ["Mục này dài quá giới hạn nên có thể bị ngắt ở cuối."]
    return ("" if raw.startswith("{") else raw), [], []


def _strip_duplicate_heading(content: str, section_title: str) -> str:
    """Loại bỏ dòng đầu nếu mô hình lặp lại nguyên tiêu đề mục (VD: '### Tóm tắt điều hành')."""
    lines = (content or "").splitlines()
    if not lines:
        return content
    first = re.sub(r"^[#*\s\d.)–—-]+|[*:\s]+$", "", lines[0]).strip().casefold()
    target = re.sub(r"^[#*\s\d.)–—-]+|[*:\s]+$", "", section_title or "").strip().casefold()
    # mô hình hay chép lại tiêu đề sai vài chữ ("cần nhắm" thay vì "cần nắm")
    if first and target and SequenceMatcher(None, first, target).ratio() >= 0.85:
        return "\n".join(lines[1:]).lstrip()
    return content


def _split_inline_bullets(text: str) -> str:
    """Mô hình hay dồn nhiều gạch đầu dòng "• a • b" trên một dòng: tách thành danh sách."""
    out = []
    for line in text.splitlines():
        if line.count("•") >= 2 or line.lstrip().startswith("•"):
            head, *items = line.split("•")
            out += ([head.rstrip(), ""] if head.strip() else []) + [f"- {i.strip()}" for i in items if i.strip()]
        else:
            out.append(line)
    return "\n".join(out)


async def suggest_title(provider: Any, template_id: str, instruction: str, titles: list[str]) -> str:
    """Tiêu đề cụ thể khi người dùng tự lập dàn ý nhưng để trống tiêu đề."""
    template = get_template(template_id)
    if not instruction.strip() or instruction.strip() == template["short_desc"]:
        return template["default_title"]
    try:
        parsed, _raw, _ms, _tok = await _generate_json(
            provider, system="Đặt một tiêu đề văn bản tiếng Việt, dưới 16 từ, cụ thể theo yêu cầu, không bịa số liệu. Trả JSON {\"title\": \"...\"}.",
            user=f"Loại văn bản: {template['name']}\nYêu cầu: {instruction[:600]}\nCác mục: {'; '.join(titles)[:400]}",
            schema={"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"], "additionalProperties": False}, max_tokens=80)
    except Exception:  # tiêu đề chỉ là phần phụ: không có thì dùng tiêu đề mẫu
        parsed = None
    title = str((parsed or {}).get("title") or "").strip().strip('"“”').rstrip(".")
    known = set(re.findall(r"\d+", instruction))
    return title[:200] if title and not [n for n in re.findall(r"\d+", title) if n not in known] else template["default_title"]


def drop_replaced(source_ids: list[str], chunks: list[SourceChunk], text: str, template_id: str) -> list[str]:
    """Văn bản đã có bản thay thế trong cùng kho thì không tự chọn làm căn cứ, trừ khi đề bài là so sánh."""
    if template_id == "comparison" or is_version_compare_question(text, strict=False):
        return source_ids
    by: dict[str, list[SourceChunk]] = {}
    for c in chunks:
        by.setdefault(c.source_id, []).append(c)
    docs = [(sid, cs[0].source_name, "\n\n".join(c.text for c in sorted(cs, key=lambda c: c.index))) for sid, cs in by.items()]
    info = document_validity(docs)["documents"]
    old = {o["source_id"] for o in info for n in info if o is not n and o.get("number") and o["number"] in n["replaces"]}
    old |= set(current_versions(text, chunks)["dropped"])
    return [s for s in source_ids if s not in old] or source_ids


def strip_letter_frame(content: str) -> str:
    """Thư đã in sẵn lời kính gửi và chữ ký: bỏ phần mô hình viết lại ở đầu và cuối mục."""
    text = re.sub(r"(?i)\A\s*(?:\**)(?:kính gửi|thân gửi|gửi|dear)\b[^\n]{0,160}(?:\n+|\Z)", "", content)
    text = re.sub(r"(?i)\n\s*\**(?:trân trọng|kính thư|thân mến)\**\s*[,.!]?[^\n]{0,60}(?:\n[^\n]{0,60}){0,2}\s*\Z", "", text)
    return text.strip() or content


def keep_em_pronoun(content: str, instruction: str) -> str:
    """Người dùng xưng "em" trong yêu cầu thì cả thư xưng "em", không đoạn "em" đoạn "tôi"."""
    if not re.search(r"(?i)\bem\b", instruction):
        return content
    return re.sub(r"\b([Tt])ôi\b", lambda m: "Em" if m[1] == "T" else "em", content)


def drop_repeated_sentences(content: str, previous: str) -> str:
    """Thư nối liền các mục: bỏ câu gần như chép lại câu đã có ở mục trước."""
    split = lambda t: [s.strip() for s in re.split(r"(?<=[.!?])\s+", t) if len(s.split()) >= 8]  # noqa: E731
    words = lambda s: set(re.findall(r"\w+", s.casefold()))  # noqa: E731
    seen = [words(s) for s in split(previous)]
    for s in split(content):
        w = words(s)
        if any(len(w & old) >= 0.7 * len(w) for old in seen):
            content = content.replace(s, "", 1)
    return re.sub(r"[ \t]{2,}", " ", content).strip()


def _review_section(
    *,
    section_title: str = "",
    content: str,
    raw_citations: list[str],
    missing_info: list[str],
    evidence: list[SourceChunk],
    extra_text: str = "",
) -> dict[str, Any]:
    """Lớp Reviewer tại máy (xác định): kiểm chứng mã trích dẫn, số liệu, số Điều và phân loại trạng thái trung thực."""
    cleaned = _strip_duplicate_heading(clean_answer_text(apply_calc(content)), section_title)
    evidence_text = "\n\n".join([*(c.text for c in evidence), extra_text])

    valid_cites, invalid_cites = resolve_citations(
        raw_citations,
        evidence,
        cleaned,
        allow_grounded_fallback=True,
    )
    cleaned = _split_inline_bullets(_strip_inline_chunk_tags(cleaned))
    cleaned = re.sub(r"(?i)\b(được|là|của|và|cho|với) \1\b", r"\1", cleaned)  # qwen3:4b hay lặp chữ: "xin được được"
    bad_nums = unsupported_numbers(cleaned, evidence_text)
    bad_ids = unsupported_identifiers(cleaned, evidence_text)
    bad_arts = unsupported_articles(cleaned, evidence_text)

    warnings: list[str] = []
    if bad_nums:
        warnings.append(
            f"Con số cần đối chiếu lại với bản gốc: {', '.join(bad_nums[:6])}."
        )
    if bad_arts:
        warnings.append(
            f"Số Điều cần đối chiếu lại với bản gốc: {', '.join(f'Điều {a}' for a in bad_arts[:5])}."
        )
    if bad_ids:
        warnings.append(f"Không có trong tài liệu (có thể do mô hình tự đặt): {', '.join(bad_ids[:5])}.")
    if invalid_cites:
        warnings.append(f"Đã tự động loại bỏ {len(invalid_cites)} mã trích dẫn không hợp lệ.")

    if not evidence or not valid_cites:
        status = "NO_EVIDENCE"
    elif missing_info or bad_nums or bad_arts or bad_ids:
        status = "PARTIAL"
    else:
        status = "COMPLETE"

    cleaned_missing = [m for m in (_strip_inline_chunk_tags(x) for x in missing_info) if m]

    return {
        "content": cleaned,
        "status": status,
        "citations": valid_cites,
        "sources": _format_source_refs(valid_cites, evidence),
        "missing_info": cleaned_missing[:6],
        "warnings": warnings,
        "unsupported_numbers": bad_nums[:8],
        "unsupported_articles": bad_arts[:6],
        "unsupported_identifiers": bad_ids[:6],
        "evidence_chunks": len(evidence),
    }


async def _llm_review(provider: Any, system: str, user: str, reviewed: dict[str, Any], raw_cites: list[str],
                      section_title: str, evidence: list[SourceChunk], verified: str) -> tuple[dict[str, Any], int]:
    """28/11: "Đủ căn cứ" chỉ khi Reviewer (mô hình) đối chiếu từng ý với tài liệu. Ý không thấy → viết lại một lần;
    còn sót thì ghi rõ và hạ xuống "Một phần"."""
    if reviewed["status"] == "NO_EVIDENCE" or not reviewer_enabled(complex_request=True):
        return reviewed, 0
    evidence_text = "\n\n".join([*([verified] if verified else []), *(c.text for c in evidence)])
    metrics = RunMetrics()
    tokens = 0
    review = await review_answer(provider, reviewed["content"], evidence_text, metrics)
    if review["status"] == "ok" and review["unsupported"]:
        fix_parsed, fix_raw, _ms, fix_tokens = await _generate_json(
            provider, system=system,
            user=f"{user}\n\nBẢN NHÁP TRƯỚC:\n{reviewed['content']}\n\n{revision_note(review['unsupported'])}",
            schema=_SECTION_SCHEMA, max_tokens=1100)
        tokens += fix_tokens
        content, cites, missing = _extract_section_payload(fix_parsed, fix_raw)
        if content.strip():
            reviewed = _review_section(section_title=section_title, content=content, raw_citations=cites or raw_cites,
                                       missing_info=missing, evidence=evidence, extra_text=verified)
            review = await review_answer(provider, reviewed["content"], evidence_text, metrics)
    tokens += int(metrics.input_tokens + metrics.output_tokens)
    if review["status"] == "skipped":
        return reviewed, tokens
    if review["status"] != "ok":
        reviewed["warnings"].append("Reviewer chưa đối chiếu được mục này; hãy tự kiểm tra với nguồn.")
    elif review["unsupported"]:
        reviewed["warnings"].append("Reviewer chưa thấy trong tài liệu: " + "; ".join(f"“{c}”" for c in review["unsupported"][:5]))
    else:
        return reviewed, tokens
    if reviewed["status"] == "COMPLETE":
        reviewed["status"] = "PARTIAL"
    return reviewed, tokens


async def draft_section(
    provider: Any,
    pipeline: Any,
    *,
    doc_title: str,
    template_id: str,
    tone_id: str,
    instruction: str,
    section_id: str,
    section_title: str,
    section_guidance: str,
    requested_agent: str | None,
    all_chunks: list[SourceChunk],
    source_ids: list[str],
    previous_summaries: list[str] | None = None,
    embed: Callable[[str], tuple[float, ...]] | None = None,
    length: str = "standard",
    details: dict[str, str] | None = None,
) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Biên soạn hoàn chỉnh 1 mục bởi đúng chuyên gia trong đội 11 Agent + Reviewer kiểm chứng bằng chứng."""
    started = time.perf_counter()
    template = get_template(template_id)
    tone = get_tone(tone_id)
    agent = assign_composer_agent(section_title, section_guidance, requested_agent=requested_agent, embed=embed)

    query = f"{section_title}. {section_guidance}. {instruction}".strip()
    evidence = _retrieve_section_evidence(
        pipeline,
        query=query,
        all_chunks=all_chunks,
        source_ids=source_ids,
        top_k=6,
    )

    if not evidence:
        return (
            {
                "section_id": section_id,
                "title": section_title,
                "guidance": section_guidance,
                **agent,
                "content": "Chưa tìm thấy đoạn căn cứ phù hợp trong các tài liệu đã chọn cho mục này. Bạn có thể bổ sung thêm tài liệu nguồn hoặc tự nhập nội dung trực tiếp.",
                "status": "NO_EVIDENCE",
                "citations": [],
                "sources": [],
                "missing_info": ["Không có đoạn tài liệu phù hợp trong phạm vi nguồn đã chọn."],
                "warnings": [],
                "unsupported_numbers": [],
                "unsupported_articles": [],
                "evidence_chunks": 0,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "total_tokens": 0,
            },
            [],
        )

    size = get_length(length)
    budget = evidence_budget_chars(provider, size["tokens"])
    verified = verified_changes_block(all_chunks, f"{instruction} {section_title} {section_guidance}")[: budget // 2]
    given = details_block(template_id, details)
    evidence_block, evidence = _fit_evidence(evidence, budget - len(verified) - len(given))
    if verified:
        evidence_block = f"{verified}\n\n{evidence_block}"
    extra = "\n".join(x for x in (verified, given) if x)
    prev_ctx = ""
    if previous_summaries:
        prev_ctx = "\nCác mục đã viết trước đó (tránh lặp lại y nguyên):\n" + "\n".join(
            f"- {s}" for s in previous_summaries[-4:]
        )

    system = (
        f"Bạn là {agent['agent_name']} ({agent['agent_title_vi']}) thuộc đội 11 Agent của OrchestrIQ Studio.\n"
        f"Chuyên môn cốt lõi: {agent['agent_focus']}.\n"
        f"Phong cách biên soạn: {tone['instruction']} {size['rule']}\n"
        + ("Đây là thư: viết thành đoạn văn liền mạch, không đặt tiêu đề mục. Lời kính gửi và chữ ký đã in sẵn trên giấy nên không viết lại. Không lặp ý đã có ở mục trước.\n" if template["layout"] == "letter" else "")
        +         "QUY TẮC TRUNG THỰC KHOA HỌC BẮT BUỘC:\n"
        "1. Chỉ viết dựa trên các đoạn tài liệu gốc được cung cấp dưới đây. TUYỆT ĐỐI KHÔNG tự bịa số liệu, ngày tháng, tên điều khoản hay tên người.\n"
        "2. Nếu yêu cầu của mục có phần tài liệu không đề cập, hãy ghi rõ phần thiếu đó vào mảng `missing_info`, KHÔNG bịa để lấp chỗ trống.\n"
        "3. Mọi đoạn tài liệu bạn sử dụng phải được liệt kê đúng mã đoạn (ví dụ `src_..._c0001`) trong mảng `citations`.\n"
        "4. Trường `content` viết bằng Markdown tiếng Việt sạch, tự nhiên (không lặp lại tiêu đề mục bằng `#`, không chèn mã `src_..._c0001` thô vào giữa câu, có thể dùng gạch đầu dòng hoặc bảng Markdown khi so sánh/liệt kê số liệu)."
    )
    user = (
        f"Văn bản đang soạn: {doc_title} (Mẫu: {template['name']})\n"
        f"Yêu cầu chung: {instruction.strip() or 'Tổng hợp đầy đủ, chính xác và có căn cứ.'}\n"
        f"Mục cần viết: {section_title}\n"
        f"Hướng dẫn chi tiết cho mục này: {section_guidance or 'Trình bày rõ ràng theo đúng nội dung tài liệu nguồn.'}"
        f"{prev_ctx}\n\n{given}\n"
        f"CÁC ĐOẠN TÀI LIỆU NGUỒN ĐÃ TRUY XUẤT:\n{evidence_block}\n\n"
        "Trả về JSON với các trường: `content` (Markdown tiếng Việt), `citations` (danh sách mã đoạn đã dùng), "
        "`missing_info` (danh sách thông tin còn thiếu trong tài liệu, để mảng rỗng [] nếu đã đủ)."
    )

    parsed, fallback_raw, _llm_ms, tokens = await _generate_json(
        provider,
        system=system,
        user=user,
        schema=_SECTION_SCHEMA,
        max_tokens=size["tokens"],
    )
    raw_content, raw_cites, missing_info = _extract_section_payload(parsed, fallback_raw)
    if not raw_content.strip():
        raise ValueError("EMPTY_SECTION")
    reviewed = _review_section(
        section_title=section_title,
        content=raw_content,
        raw_citations=raw_cites,
        missing_info=missing_info,
        evidence=evidence,
        extra_text=extra,
    )
    if made_up := reviewed["unsupported_identifiers"]:  # ngày, mã số mô hình tự đặt: viết lại một lần, chỉ nhận bản sạch hơn
        again, again_raw, _ms, more = await _generate_json(
            provider, system=system, schema=_SECTION_SCHEMA, max_tokens=size["tokens"],
            user=f"{user}\n\nBẢN NHÁP TRƯỚC:\n{reviewed['content']}\n\nBản nháp có chi tiết KHÔNG có trong tài liệu: {', '.join(made_up)}. "
                 "Viết lại mục này, bỏ hẳn các chi tiết đó, không thay bằng ngày hay số khác.")
        tokens += more
        content2, cites2, missing2 = _extract_section_payload(again, again_raw)
        if content2.strip():
            second = _review_section(section_title=section_title, content=content2, raw_citations=cites2 or raw_cites,
                                     missing_info=missing2, evidence=evidence, extra_text=extra)
            if second["status"] != "NO_EVIDENCE" and len(second["unsupported_identifiers"]) < len(made_up):
                reviewed = second
    reviewed, extra_tokens = await _llm_review(provider, system, user, reviewed, raw_cites, section_title, evidence, extra)
    if template["layout"] == "letter":
        body = keep_em_pronoun(strip_letter_frame(reviewed["content"]), instruction)
        reviewed["content"] = drop_repeated_sentences(body, "\n".join(previous_summaries or [])) or body
    tokens += extra_tokens

    return (
        {
            "section_id": section_id,
            "title": section_title,
            "guidance": section_guidance,
            **agent,
            **reviewed,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "total_tokens": tokens,
        },
        evidence,
    )


_REWRITE_PROMPTS: dict[str, str] = {
    "shorten": "Rút gọn nội dung xuống còn khoảng 50% độ dài, cực kỳ súc tích nhưng BẮT BUỘC giữ nguyên toàn bộ số liệu, mốc thời gian và điều khoản quan trọng có trong tài liệu gốc.",
    "expand": "Mở rộng và phân tích chi tiết hơn dựa trên các đoạn tài liệu gốc cung cấp, bổ sung đầy đủ chi tiết, điều kiện và số liệu có thật trong nguồn.",
    "table": "Chuyển đổi toàn bộ nội dung của mục này thành bảng Markdown rõ cột, rõ hàng, dễ đối chiếu (kèm 1–2 câu nhận xét ngắn bên dưới nếu cần), giữ nguyên 100% số liệu gốc.",
    "formal": "Viết lại bằng giọng trang trọng, chuẩn mực hành chính; giữ nguyên ý, số liệu và độ dài.",
    "simple": "Viết lại cho dễ hiểu, câu ngắn, từ thông dụng; giữ nguyên ý và số liệu.",
    "fix": "Sửa các điểm bị cảnh báo: ý hoặc con số không có trong tài liệu thì bỏ hoặc sửa đúng theo tài liệu; phần còn lại giữ nguyên.",
    "custom": "Chỉnh sửa nội dung mục theo đúng yêu cầu cụ thể của người dùng, vẫn giữ tuyệt đối trung thực theo tài liệu gốc.",
}


async def rewrite_section(
    provider: Any,
    pipeline: Any,
    *,
    doc_title: str,
    section_id: str,
    section_title: str,
    current_content: str,
    mode: str,
    custom_instruction: str,
    tone_id: str,
    requested_agent: str | None,
    all_chunks: list[SourceChunk],
    source_ids: list[str],
    embed: Callable[[str], tuple[float, ...]] | None = None,
) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Viết lại riêng 1 mục (shorten / expand / table / custom) không làm ảnh hưởng các mục khác."""
    started = time.perf_counter()
    tone = get_tone(tone_id)
    agent = assign_composer_agent(section_title, current_content[:240], requested_agent=requested_agent, embed=embed)
    top_k = 8 if mode == "expand" else 6
    query = f"{section_title}. {custom_instruction}. {current_content[:300]}".strip()
    evidence = _retrieve_section_evidence(
        pipeline,
        query=query,
        all_chunks=all_chunks,
        source_ids=source_ids,
        top_k=top_k,
    )

    mode_rule = _REWRITE_PROMPTS.get(mode, _REWRITE_PROMPTS["custom"])
    verified = verified_changes_block(all_chunks, f"{section_title} {custom_instruction} {current_content[:300]}")
    room = evidence_budget_chars(provider, 1100) - min(len(current_content), 3000) - len(verified)
    evidence_block, evidence = _fit_evidence(evidence, max(1500, room)) if evidence else ("(Không có đoạn nguồn bổ sung)", [])
    if verified:
        evidence_block = f"{verified}\n\n{evidence_block}"

    system = (
        f"Bạn là {agent['agent_name']} ({agent['agent_title_vi']}) thuộc đội 11 Agent của OrchestrIQ Studio.\n"
        f"Phong cách: {tone['instruction']}\n"
        f"Yêu cầu biên tập: {mode_rule}\n"
        "TUYỆT ĐỐI KHÔNG tự thêm số liệu hay điều khoản không có trong tài liệu gốc. "
        "Liệt kê đầy đủ mã đoạn đã dùng trong `citations` và các thông tin còn thiếu trong `missing_info`."
    )
    user = (
        f"Văn bản: {doc_title}\n"
        f"Mục cần chỉnh sửa: {section_title}\n"
        f"Chỉ dẫn bổ sung của người dùng: {custom_instruction.strip() or '(Theo chế độ biên tập đã chọn)'}\n\n"
        f"NỘI DUNG HIỆN TẠI CỦA MỤC:\n{current_content}\n\n"
        f"TÀI LIỆU NGUỒN ĐỐI CHIẾU:\n{evidence_block}\n\n"
        "Trả về JSON với các trường: `content`, `citations`, `missing_info`."
    )

    parsed, fallback_raw, _llm_ms, tokens = await _generate_json(
        provider,
        system=system,
        user=user,
        schema=_SECTION_SCHEMA,
        max_tokens=1100,
    )
    raw_content, raw_cites, missing_info = _extract_section_payload(parsed, fallback_raw)
    if not raw_content.strip():
        raise ValueError("EMPTY_SECTION")
    reviewed = _review_section(
        section_title=section_title,
        content=raw_content,
        raw_citations=raw_cites,
        missing_info=missing_info,
        evidence=evidence,
        extra_text=f"{verified}\n{custom_instruction}",
    )
    # chữ "Đủ căn cứ" chỉ hiện khi Reviewer đã đối chiếu, kể cả mục viết lại
    reviewed, extra_tokens = await _llm_review(provider, system, user, reviewed, raw_cites, section_title, evidence, verified)
    tokens += extra_tokens

    return (
        {
            "section_id": section_id,
            "title": section_title,
            **agent,
            **reviewed,
            "mode": mode,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "total_tokens": tokens,
        },
        evidence,
    )


async def check_section(provider: Any, pipeline: Any, *, section_title: str, content: str, template_id: str,
                        details: dict[str, str] | None, all_chunks: list[SourceChunk], source_ids: list[str],
                        ) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Kiểm chứng lại nội dung người dùng tự sửa. Không đổi một chữ nào; chỉ trả trạng thái, nguồn và cảnh báo."""
    evidence = _retrieve_section_evidence(pipeline, query=f"{section_title}. {content[:600]}", all_chunks=all_chunks,
                                          source_ids=source_ids, top_k=8)
    given = details_block(template_id, details)
    _block, evidence = _fit_evidence(evidence, evidence_budget_chars(provider, 500) - min(len(content), 4000))
    reviewed = _review_section(content=content, raw_citations=[], missing_info=[], evidence=evidence, extra_text=given)
    if reviewed["status"] != "NO_EVIDENCE" and reviewer_enabled(complex_request=True):
        review = await review_answer(provider, content, "\n\n".join([given, *(c.text for c in evidence)]), RunMetrics())
        if review["status"] == "ok" and review["unsupported"]:
            reviewed["warnings"].append("Reviewer chưa thấy trong tài liệu: " + "; ".join(f"“{c}”" for c in review["unsupported"][:5]))
            reviewed["status"] = "PARTIAL"
        elif review["status"] not in ("ok", "skipped"):
            reviewed["warnings"].append("Reviewer chưa đối chiếu được mục này; hãy tự kiểm tra với nguồn.")
            reviewed["status"] = "PARTIAL"
    reviewed.pop("content")
    return reviewed, evidence


_TEXT_PROMPTS = {
    "shorten": "Rút gọn còn khoảng một nửa.", "expand": "Viết rõ hơn một chút, không thêm dữ kiện mới.",
    "formal": "Viết lại trang trọng hơn.", "simple": "Viết lại dễ hiểu, câu ngắn.",
}


async def rewrite_text(provider: Any, *, text: str, mode: str, context: str, custom_instruction: str = "") -> dict[str, Any]:
    """Viết lại đúng đoạn đang bôi đen. Con số mới (không có trong đoạn gốc và mục chứa nó) thì từ chối."""
    rule = _TEXT_PROMPTS.get(mode) or custom_instruction.strip() or _TEXT_PROMPTS["simple"]
    parsed, _raw, _ms, tokens = await _generate_json(
        provider,
        system=("Bạn biên tập văn bản tiếng Việt. Chỉ viết lại đúng đoạn được giao, giữ nguyên mọi số liệu, ngày, tên riêng, "
                "không thêm dữ kiện, không thêm lời dẫn. Trả JSON {\"text\": \"...\"}."),
        user=f"Yêu cầu: {rule}\n\nNgữ cảnh (không viết lại phần này):\n{context[:1500]}\n\nĐOẠN CẦN VIẾT LẠI:\n{text}",
        schema={"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False},
        max_tokens=700,
    )
    out = _strip_inline_chunk_tags(str((parsed or {}).get("text") or (parsed or {}).get("content") or "")).strip()
    if not out:
        raise ValueError("EMPTY_TEXT")
    # nghiêm hơn unsupported_numbers (bỏ qua số nhỏ): đoạn viết lại không được có con số nào mới
    known = set(re.findall(r"\d+", f"{text} {context} {custom_instruction}"))
    added = [n for n in re.findall(r"\d+", out) if n not in known]
    if added:
        raise ValueError("NEW_NUMBERS: " + ", ".join(added[:4]))
    return {"text": out, "total_tokens": tokens}


__all__ = [
    "COMPOSER_LENGTHS",
    "check_section",
    "pick_sources",
    "rewrite_text",
    "COMPOSER_SPECIALISTS",
    "COMPOSER_TEMPLATES",
    "COMPOSER_TONES",
    "agent_metadata",
    "assign_composer_agent",
    "draft_section",
    "get_template",
    "get_tone",
    "rewrite_section",
    "suggest_outline",
]
