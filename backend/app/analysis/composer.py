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
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Callable

from app.analysis import composer_personal as personal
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
from app.research.attribution import lexical_match, match_sentences, split_answer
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
        "name": "Thư xin việc, thực tập", "short_desc": "Từ CV và tin tuyển dụng: giới thiệu, nêu chỗ phù hợp, xin phỏng vấn.",
        "docx_kind": "thong_bao", "default_title": "Thư ứng tuyển",
        "fields": [{"key": "recipient", "label": "Gửi tới", "hint": "Phòng, công ty"}, {"key": "position", "label": "Vị trí", "hint": "Vị trí muốn ứng tuyển"},
                   {"key": "signer", "label": "Người gửi", "hint": "Tên của bạn"}, {"key": "study", "label": "Đang học, làm", "hint": "Ví dụ sinh viên năm 4, ngành Marketing"}, {"key": "phone", "label": "Điện thoại", "hint": "Lấy từ CV nếu để trống"},
                   {"key": "email", "label": "Email", "hint": "Lấy từ CV nếu để trống"}, {"key": "available", "label": "Thời gian làm được", "hint": "Ví dụ 4 ngày mỗi tuần, từ 01/2027"},
                   {"key": "pronoun", "label": "Xưng hô", "hint": "em hoặc tôi"}],
        "sections": [
            {"title": "Mở đầu", "guidance": "Hai câu: tên, đang học hoặc làm gì (đúng dòng Đang học, làm); xin vào vị trí nào của nơi nhận. Chưa kể kỹ năng, dự án, nơi từng làm."},
            {"title": "Điểm phù hợp", "guidance": "Chọn hai đến ba điểm hồ sơ đáp ứng đúng việc nơi nhận cần; nêu tên dự án, kỹ năng, kết quả cụ thể có trong hồ sơ và nói nó giúp gì cho công việc đó."},
            {"title": "Lý do chọn nơi này", "guidance": "Hai đến ba câu: một điều có thật về nơi nhận (lĩnh vực, sản phẩm, cách làm việc) và điều người viết muốn học, muốn góp ở đó."},
            {"title": "Lời kết", "guidance": "Một đến hai câu: gửi kèm CV, xin một buổi phỏng vấn, cảm ơn. Nêu thời gian làm được chỉ khi người dùng có điền."},
        ],
    },
    {
        "id": "petition", "group": "work", "layout": "petition",
        "name": "Đơn xin, đơn đề nghị", "short_desc": "Đơn có quốc hiệu: xin thực tập, xin việc, nghỉ phép, xác nhận.",
        "docx_kind": "thong_bao", "default_title": "Đơn xin thực tập",
        "fields": [{"key": "recipient", "label": "Kính gửi", "hint": "Phòng, công ty, trường"}, {"key": "signer", "label": "Người làm đơn", "hint": "Họ và tên"},
                   {"key": "birthday", "label": "Ngày sinh", "hint": "Ví dụ 01/02/2005"}, {"key": "study", "label": "Đang học, làm", "hint": "Ví dụ sinh viên năm 4, ngành Marketing"},
                   {"key": "phone", "label": "Điện thoại", "hint": "Lấy từ CV nếu để trống"}, {"key": "email", "label": "Email", "hint": "Lấy từ CV nếu để trống"},
                   {"key": "position", "label": "Vị trí", "hint": "Nếu xin việc, xin thực tập"}, {"key": "available", "label": "Thời gian", "hint": "Ví dụ từ 05/01 đến 05/04/2027"},
                   {"key": "pronoun", "label": "Xưng hô", "hint": "em hoặc tôi"}],
        "sections": [
            {"title": "Nội dung xin", "guidance": "Hai đến ba câu: nói rõ xin việc gì và lý do. Xin thực tập hoặc xin việc thì nêu vị trí và vì sao chọn nơi nhận."},
            {"title": "Căn cứ và năng lực", "guidance": "Xin thực tập hoặc xin việc: hai đến ba điểm trong hồ sơ đáp ứng yêu cầu nơi nhận, nêu tên dự án, kỹ năng cụ thể. Đơn khác: điều kiện, quy định liên quan trong tài liệu."},
            {"title": "Cam kết và cảm ơn", "guidance": "Hai câu: cam kết chấp hành nội quy và chịu trách nhiệm về thông tin trong đơn; mong được xem xét và cảm ơn."},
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
    "standard": {"id": "standard", "label": "Vừa", "rule": "Viết gọn, khoảng 100–200 từ. Bảng thì tối đa 8 dòng, mỗi ô một ý ngắn trên cùng một dòng.", "tokens": 1100},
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
    return max(1800, min(13000, int((ctx - output_tokens - 1000) * 2.6)))


def whole_if_fits(chunks: list[SourceChunk], max_chars: int) -> list[SourceChunk]:
    """15/12: tài liệu ngắn thì đưa trọn theo thứ tự đọc. Chọn 6 đoạn "liên quan nhất" từng bỏ sót cả bản CV tiếng Anh."""
    total = sum(len(c.text) + len(c.chunk_id) + len(c.source_name) + 40 for c in chunks)
    order = {sid: i for i, sid in enumerate(dict.fromkeys(c.source_id for c in chunks))}
    return sorted(chunks, key=lambda c: (order[c.source_id], c.index)) if total <= max_chars else []


def title_is_grounded(title: str, known: str) -> bool:
    """Tên riêng trong tiêu đề phải có trong yêu cầu hoặc tài liệu: từng tự đặt "Công ty ABC"."""
    have = set(personal.fold(known).split())
    return not [w for w in re.findall(r"(?<!^)\b[A-ZĐÀ-Ỹ][\wÀ-ỹ]*", title) if not set(personal.fold(w).split()) <= have]


USER_SOURCE = "user"
NO_SOURCE_RULE = ("Người dùng KHÔNG đưa tài liệu nào. Chỉ viết từ YÊU CẦU và THÔNG TIN NGƯỜI DÙNG CUNG CẤP. Chi tiết cần có mà người dùng chưa nói "
                  "(tên, ngày, số, địa điểm) thì để dấu chấm \"…………\" cho người dùng điền, tuyệt đối không tự đặt. "
                  "Không kể nguyên nhân, kết quả, chủ đề, quy định, thống kê, lời hứa mà người dùng chưa nói. Viết ngắn, đúng việc, câu tự nhiên.\n")


def language_rule(lang: str) -> str:
    return "" if lang != "en" else ("\nLANGUAGE: write every sentence of the output in natural, professional ENGLISH, even if the sources are Vietnamese. "
                                    "Keep proper names as they are; write Vietnamese names without changing their order.\n")


async def sentence_evidence(provider: Any, content: str, evidence: list[SourceChunk], given: str = "",
                            roles: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Căn cứ của TỪNG câu: câu nào lấy từ đoạn nào, dòng nào. kind: source | user (lời người dùng) | wish (lời chào, nguyện vọng) | none."""
    rows: list[dict[str, Any]] = []
    content = re.sub(r"(?m)^[ \t]*\|.*\|[ \t]*\n(?=[ \t]*\|[ \t:|-]+\|[ \t]*$)", "", content)  # dòng tên cột của bảng không phải một câu cần căn cứ
    for line in split_answer(content):
        for piece in line:
            raw = piece.raw.strip()
            if raw.startswith("|"):
                cells = [c.strip() for c in raw.strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c) and any(re.search(r"\d", c) or len(c.split()) > 3 for c in cells):
                    rows.append({"text": " · ".join(c for c in cells if c), "kind": "none", "table": True})
            elif piece.check and rows and raw[:1].islower() and not rows[-1].get("table"):  # "Co., Ltd. specializes…" bị tách giữa câu
                rows[-1]["text"] += f" {raw.replace('**', '')}"
            elif piece.check:
                rows.append({"text": re.sub(r"^\s*(?:[-*+•]|\d+[.)])\s+", "", raw).replace("**", ""), "kind": "none"})
    given_chunk = [SourceChunk("user", "user", "Bạn cung cấp", given, 0)] if given.strip() else []
    by_id = {c.chunk_id: c for c in evidence}
    ask: list[dict[str, Any]] = []
    for row in rows:
        if personal.sentence_kind(row["text"]) == "wish" and roles is not None:
            row["kind"] = "wish"
            # "Quý công ty chuyên…, em mong…": câu dài có kèm sự việc thì vẫn tìm chỗ gốc; không thấy thì vẫn là nguyện vọng
            if len(row["text"].split()) >= 14 and not personal.is_courtesy(row["text"]):
                ask.append(row)
        elif given_chunk and lexical_match(row["text"], given_chunk):
            row["kind"] = "user"
        elif row.get("table"):
            if hit := lexical_match(row["text"], evidence) or _cells_covered(row["text"], evidence):
                row.update(kind="source", chunk_id=hit)
        else:
            ask.append(row)
    if ask and evidence:
        extra = set(re.findall(r"\d+(?:[.,]\d+)*", given))
        found = await match_sentences(provider, [r["text"] for r in ask], evidence, RunMetrics(), extra_allowed=extra, max_single=3) or [[] for _ in ask]
        for row, ids in zip(ask, found):
            if roles and personal.is_self_claim(row["text"]):  # nói về mình thì căn cứ phải là hồ sơ của mình
                mine = [c for c in evidence if roles.get(c.source_id) == personal.PROFILE]
                ids = [i for i in ids if roles.get(by_id[i].source_id) == personal.PROFILE] or ([hit] if (hit := personal.terms_covered(row["text"], mine)) else [])
            if ids:
                row.update(kind="source", chunk_id=ids[0])
            elif given.strip() and personal.no_vietnamese(row["text"]) == personal.no_vietnamese(given) and (kind := personal.said_kind(row["text"], given)) == "user":  # nói lại lời người dùng bằng cách khác
                row["kind"] = kind
            elif (roles is None or not personal.is_self_claim(row["text"])) and (
                    hit := _covered_across(row["text"], [c for c in evidence if roles is None or roles.get(c.source_id) != personal.PROFILE])):
                row.update(kind="source", chunk_id=hit)
    if not any(c.source_id != USER_SOURCE for c in evidence):
        for row in rows:
            row["kind"] = personal.said_kind(row["text"], given)
            row.pop("chunk_id", None)
    for row in rows:
        if row["kind"] == "none" and (near := _nearest(row["text"], [c for c in evidence if c.source_id != USER_SOURCE])):
            row["chunk_id"] = near  # chưa khớp hẳn: vẫn chỉ đoạn gần nhất để người dùng tự đối chiếu
        if row.get("chunk_id"):
            ch = by_id[row["chunk_id"]]
            row.update(source_id=ch.source_id, source_name=ch.source_name, index=ch.index, quote=personal.best_quote(row["text"], ch.text))
        row.pop("table", None)
    return rows


def _nearest(sentence: str, evidence: list[SourceChunk]) -> str | None:
    words = {w for w in personal.fold(sentence).split() if len(w) > 1}
    best = max(evidence, key=lambda c: len(words & set(personal.fold(c.text).split())), default=None)
    return best.chunk_id if best and words and len(words & set(personal.fold(best.text).split())) >= .5 * len(words) else None


def _covered_across(sentence: str, evidence: list[SourceChunk]) -> str | None:
    """Câu gộp ý của hai đoạn liền nhau trong cùng tài liệu: mọi con số và gần hết chữ đều có, chỉ là không nằm trọn một đoạn."""
    words, nums = {w for w in personal.fold(sentence).split() if len(w) > 1}, set(re.findall(r"\d+", sentence))
    if len(words) < 5:
        return None
    by: dict[str, list[SourceChunk]] = {}
    for c in evidence:
        by.setdefault(c.source_id, []).append(c)
    for group in by.values():
        have = {c.chunk_id: set(personal.fold(c.text).split()) for c in group}
        every = set().union(*have.values())
        best = max(group, key=lambda c: len(words & have[c.chunk_id]))
        if {n.lstrip("0") for n in nums} <= {w.lstrip("0") for w in every} and len(words & every) >= .85 * len(words) and len(words & have[best.chunk_id]) >= .5 * len(words):
            return best.chunk_id
    return None


def _cells_covered(row: str, evidence: list[SourceChunk]) -> str | None:
    """Dòng bảng so sánh lấy mỗi ô từ một tài liệu: ô nào cũng phải nằm gần trọn trong một tài liệu; cột đầu là tên tiêu chí."""
    first = None
    for cell in row.split(" · ")[1:]:
        words = [w for w in personal.fold(re.sub(r"[*`]", "", cell)).split() if len(w) > 1 or w.isdigit()]
        if not words or re.match(r"(?i)\W*(?:không (?:có|đề cập|nêu|rõ)|chưa (?:có|nêu)|[-–—]+$)", cell):
            continue
        hit = max(evidence, key=lambda c: len(set(words) & set(personal.fold(c.text).split())), default=None)
        have = set(personal.fold(" ".join(c.text for c in evidence if hit and c.source_id == hit.source_id)).split())
        if not hit or len([w for w in words if w in have]) < .8 * len(words) or any(w.isdigit() and w not in have for w in words):
            return None
        first = first or hit.chunk_id
    return first


def drop_made_up(reviewed: dict[str, Any], rows: list[dict[str, Any]], review: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Câu không có căn cứ mà còn chứa ngày, mã số không nơi nào có ("trước ngày 31/03/2026"): bỏ khỏi giấy và ghi vào "Đã bỏ"."""
    odd = reviewed.get("unsupported_identifiers") or []
    bad = [r["text"] for r in rows if r["kind"] == "none" and any(x in r["text"] for x in odd) and r["text"] in reviewed["content"]]
    if not bad or len(bad) == len(rows):
        return reviewed, rows
    text = re.sub(r"(?m)^[ \t]*(?:[-*+•]|\d+[.)])?[ \t]*[.:;,]?[ \t]*$\n?", "", personal.drop_sentences(reviewed["content"], bad)).strip()
    return {**review(text), "removed": bad}, [r for r in rows if r["text"] not in bad]


def title_from_request(instruction: str, fallback: str) -> str:
    """Không đặt được tiêu đề thì lấy chính lời nhờ, bỏ phần "soạn giúp tôi", còn hơn một tiêu đề chung chung."""
    t = re.split(r"[.;:\n]", instruction.strip(), maxsplit=1)[0]
    t = re.sub(r"(?i)^(?:(?:hãy|nhờ|giúp(?: (?:tôi|mình|em))?|bạn)\s+)*(?:viết|soạn(?: thảo)?|làm|tạo|lập)\s+(?:(?:giúp|cho|hộ)\s+(?:tôi|mình|em)\s+)?(?:(?:một|1)\s+)?(?:bản\s+)?", "", t).strip(" ,-")
    return t[:1].upper() + t[1:] if 3 <= len(t.split()) <= 18 else fallback


def apply_evidence(reviewed: dict[str, Any], rows: list[dict[str, Any]], evidence: list[SourceChunk]) -> dict[str, Any]:
    """Nguồn của mục là nguồn của từng câu, không phải danh sách mô hình tự khai; "Đủ căn cứ" thì câu nào cũng phải chỉ ra được chỗ."""
    ids = list(dict.fromkeys(r["chunk_id"] for r in rows if r["kind"] == "source"))
    reviewed["evidence"] = rows
    if ids:
        reviewed["citations"], reviewed["sources"] = ids, _format_source_refs(ids, evidence)
    missing = [r["text"] for r in rows if r["kind"] == "none"]
    if missing and reviewed["status"] == "COMPLETE":
        reviewed["status"] = "PARTIAL"
    if missing and not any("Reviewer chưa thấy" in w for w in reviewed["warnings"]):
        reviewed["warnings"].append("Chưa chỉ ra được đoạn gốc cho: " + "; ".join(f"“{t[:160]}”" for t in missing[:4]))
    return reviewed


_PICK_STOP = frozenset("viết soạn thảo giúp cho tôi mình em một bản cái của và các những để về theo dựa trên này đó thông báo đơn xin email thư công văn quyết định biên báo cáo tờ trình kế hoạch "
                       "toàn bộ tài liệu văn tóm tắt tổng hợp so sánh hỏi đáp ngày tháng năm gửi đến với là có không được cần hãy làm ra từ họp nhóm".split())


def pick_sources(chunks: list[SourceChunk], query: str, limit: int = 6) -> list[str]:
    """Tài liệu liên quan nhất tới yêu cầu: điểm của đoạn khớp nhất trong mỗi tài liệu, kém xa tài liệu đầu thì bỏ.
    CV chỉ được chọn khi yêu cầu nói tới hồ sơ, xin việc (15/12: email nhắc nghỉ phép từng kéo theo cả CV)."""
    roles, names = personal.source_roles(chunks), {c.source_id: personal.fold(c.source_name) for c in chunks}
    applying = bool(re.search(r"(?i)thực tập|xin việc|ứng tuyển|cover letter|\bintern", query))
    about_me = applying or bool(re.search(r"(?i)\bcv\b|hồ sơ|lý lịch|ứng viên|resume", query))
    score: dict[str, float] = {}
    words = {w for w in personal.fold(query).split() if len(w) > 2}
    for ch in bm25_rank(query, [c for c in chunks if about_me or roles[c.source_id] != personal.PROFILE]):
        score.setdefault(ch.source_id, ch.score * (1 + .15 * len(words & set(names[ch.source_id].split()))))
    if about_me and not applying and (mine := [sid for sid in roles if roles[sid] == personal.PROFILE]):  # "so sánh hai bản CV"
        score = {sid: score.get(sid, 0.0) for sid in mine}
    elif not applying:  # tài liệu chỉ trùng vài chữ chung ("ngày", "nhóm") thì không phải căn cứ
        ask = {w for w in re.findall(r"[^\W\d_]{2,}", query.casefold()) if w not in _PICK_STOP}
        body: dict[str, set[str]] = {}
        for c in chunks:
            body.setdefault(c.source_id, set(re.findall(r"[^\W\d_]{2,}", c.source_name.casefold().replace("_", " ")))).update(re.findall(r"[^\W\d_]{2,}", c.text.casefold()))
        score = {sid: v for sid, v in score.items() if personal.no_vietnamese(query) or (ask and len(ask & body[sid]) >= .6 * len(ask))}
    ranked = sorted(score, key=lambda sid: -score[sid])
    best = score[ranked[0]] if ranked else 0.0
    picked = [sid for sid in ranked if score[sid] >= best * .45]
    if applying:  # thư xin việc cần cả hồ sơ lẫn tài liệu bên nhận: bên nào bị điểm thấp thì vẫn lấy một tài liệu
        for role in (personal.PROFILE, personal.TARGET):
            if not any(roles[sid] == role for sid in picked) and (more := next((sid for sid in [*ranked, *roles] if roles[sid] == role and (role == personal.PROFILE or sid in score)), None)):
                picked.append(more)
    return [sid for i, sid in enumerate(picked) if names[sid] not in {names[x] for x in picked[:i]}][:limit]  # cùng tên tệp là cùng một tài liệu tải hai lần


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
    lang = personal.language_of(instruction)
    preview = _build_corpus_preview(chunks) if chunks else "(Không có tài liệu. Chỉ dựa vào yêu cầu và thông tin người dùng.)"
    default_sections_text = "\n".join(
        f"  {i + 1}. {s['title']} — {s['guidance']}" for i, s in enumerate(template["sections"])
    )

    system = (
        "Bạn là Orchestrator (Điều phối trưởng) của hệ thống OrchestrIQ Studio. "
        "Nhiệm vụ: lập tiêu đề văn bản và dàn ý gồm 3 đến 5 mục cụ thể bằng tiếng Việt chuẩn mực "
        "để biên soạn văn bản dựa đúng trên các tài liệu nguồn người dùng đã chọn. "
        "Không bịa tên tài liệu hoặc chủ đề hoàn toàn không có trong danh sách tài liệu. Không tự đặt tên công ty, tên người." + language_rule(lang)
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
            known = f"{instruction} {' '.join((details or {}).values())} {template['name']} {template['default_title']} " + " ".join(f"{c.source_name} {c.text}" for c in chunks)
            if lang == "vi" and not title_is_grounded(title, known):
                title = title_from_request(instruction, template["default_title"])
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
    lang = personal.language_of(instruction)
    if not instruction.strip() or instruction.strip() == template["short_desc"]:
        return template["default_title"]
    try:
        parsed, _raw, _ms, _tok = await _generate_json(
            provider, system="Đặt một tiêu đề văn bản tiếng Việt, dưới 16 từ, cụ thể theo yêu cầu, không bịa số liệu, không tự đặt tên công ty, tên người. Trả JSON {\"title\": \"...\"}." + language_rule(lang),
            user=f"Loại văn bản: {template['name']}\nYêu cầu: {instruction[:600]}\nCác mục: {'; '.join(titles)[:400]}",
            schema={"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"], "additionalProperties": False}, max_tokens=80)
    except Exception:  # tiêu đề chỉ là phần phụ: không có thì dùng tiêu đề mẫu
        parsed = None
    title = str((parsed or {}).get("title") or "").strip().strip('"“”').rstrip(".")
    # tên loại đã in riêng trên giấy ("THÔNG BÁO"): tiêu đề không nhắc lại lần nữa
    if (kind := {"announcement": "thông báo", "decision": "quyết định", "minutes": "biên bản", "official_letter": "công văn", "email": "email"}.get(template_id)) \
            and title.casefold().startswith(f"{kind} ") and len(title.split()) > len(kind.split()) + 2:
        title = re.sub(r"(?i)^(?:về việc|v/v|về)\s+", "", title[len(kind):].strip(" :-"))
        title = title[:1].upper() + title[1:]
    known = set(re.findall(r"\d+", instruction))
    ok = title and not [n for n in re.findall(r"\d+", title) if n not in known] and (
        lang == "en" or title_is_grounded(title, f"{instruction} {' '.join(titles)} {template['name']} {template['default_title']}"))
    return title[:200] if ok else title_from_request(instruction, template["default_title"])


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
    text = re.sub(r"(?i)\A\s*(?:(?:xin |kính )?chào|kính gửi|dear)\s+(?:(?:các )?(?:quý|anh|chị|bạn|thầy|cô|mọi người|khách|professor|mr|ms|sir|\[)[^,.!\n]{0,60})[,.!:]\s*", "", text)
    text = re.sub(r"(?i)\n\s*\**(?:trân trọng|kính thư|thân mến|(?:yours )?sincerely|(?:best|kind|warm) regards|best wishes)\**\s*[,.!]?[^\n]{0,60}(?:\n[^\n]{0,60}){0,2}\s*\Z", "", text)
    return text.strip() or content


def keep_em_pronoun(content: str, instruction: str) -> str:
    """Người dùng xưng "em" trong yêu cầu thì cả thư xưng "em", không đoạn "em" đoạn "tôi"."""
    if not re.search(r"(?i)\bem\b", instruction):
        return content
    return re.sub(r"\b([Tt])ôi\b", lambda m: "Em" if m[1] == "T" else "em", content)


def strip_added_year(text: str, known: str) -> str:
    """Nguồn chỉ ghi "31/03" mà mô hình tự thêm năm ("31/03/2026"): bỏ năm, giữ ngày."""
    return re.sub(r"\b(\d{1,2}/\d{1,2})/\d{4}\b", lambda m: m.group(0) if m.group(0) in known or not re.search(rf"\b{m.group(1)}\b(?!/)", known) else m.group(1), text)


_DATE_TOKEN = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\bngày\s+\d{1,2}\s+tháng\s+\d{1,2}(?:\s+năm\s+\d{4})?", re.I)
_DEADLINE_CUE = re.compile(r"\b(?:hạn|thời hạn|trước ngày|trước|chậm nhất|muộn nhất|kịp|deadline|by|before|due)\b[^.\n]{0,12}$", re.I)


def drop_unasked_dates(content: str, asked: str) -> str:
    """Bỏ câu đặt hạn bằng ngày người dùng không đưa ra; người dùng dặn "không thêm ngày" thì bỏ mọi ngày không có trong lời dặn.
    15/12 (kiểm toán QA-07, DA-WR01): email QAT-1215 tự ghi hạn 18/11/2026, ngày đối chiếu của hồ sơ khác, vẫn "Đủ căn cứ"."""
    from app.core.answer_checks import _drop_sentences
    forbid = re.search(r"không\s+(?:được\s+)?(?:tự\s+)?(?:thêm|đưa|ghi|đặt)[^.;\n]{0,40}\bngày", asked or "", re.I)

    def bad(sentence: str) -> bool:
        return any(m.group(0) not in (asked or "") and (forbid or _DEADLINE_CUE.search(sentence[:m.start()]))
                   for m in _DATE_TOKEN.finditer(sentence))
    kept = _drop_sentences(content or "", bad)
    return kept if re.search(r"\w", kept) else content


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
    size = get_length(length)
    budget = evidence_budget_chars(provider, size["tokens"])
    given = details_block(template_id, details)
    lang = personal.language_of(instruction)
    user_only = not all_chunks
    evidence = ([user_chunk(template_id, instruction, details)] if instruction.strip() or given else []) if user_only else (
        whole_if_fits(all_chunks, budget - len(given)) or _retrieve_section_evidence(
            pipeline,
            query=query,
            all_chunks=all_chunks,
            source_ids=source_ids,
            top_k=6,
        ))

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

    verified = verified_changes_block(all_chunks, f"{instruction} {section_title} {section_guidance}")[: budget // 2]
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
        + (NO_SOURCE_RULE if user_only else "")
        + "QUY TẮC TRUNG THỰC KHOA HỌC BẮT BUỘC:\n"
        "1. Chỉ viết dựa trên các đoạn tài liệu gốc được cung cấp dưới đây. TUYỆT ĐỐI KHÔNG tự bịa số liệu, ngày tháng, tên điều khoản hay tên người.\n"
        "2. Nếu yêu cầu của mục có phần tài liệu không đề cập, hãy ghi rõ phần thiếu đó vào mảng `missing_info`, KHÔNG bịa để lấp chỗ trống.\n"
        "3. Mọi đoạn tài liệu bạn sử dụng phải được liệt kê đúng mã đoạn (ví dụ `src_..._c0001`) trong mảng `citations`.\n"
        "4. Trường `content` viết bằng Markdown tiếng Việt sạch, tự nhiên (không lặp lại tiêu đề mục bằng `#`, không chèn mã `src_..._c0001` thô vào giữa câu, có thể dùng gạch đầu dòng hoặc bảng Markdown khi so sánh/liệt kê số liệu). Không viết \"theo tài liệu\", \"tài liệu cho biết\"."
        + language_rule(lang)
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
    reviewed["content"] = drop_unasked_dates(reviewed["content"], f"{instruction}\n{given}")
    repeated = False
    if template["layout"] == "letter":
        body = keep_em_pronoun(strip_letter_frame(reviewed["content"]), instruction)
        body = strip_added_year(body, "\n".join([instruction, given, *(c.text for c in evidence)]))
        rest = drop_repeated_sentences(body, "\n".join(previous_summaries or []))
        reviewed["content"], repeated = rest or body, bool(body) and not re.search(r"\w{2}", rest)
    tokens += extra_tokens
    rows = await sentence_evidence(provider, reviewed["content"], evidence, f"{given}\n{instruction}")
    if not user_only:
        reviewed, rows = drop_made_up(reviewed, rows, lambda text: _review_section(
            section_title=section_title, content=text, raw_citations=raw_cites, missing_info=missing_info, evidence=evidence, extra_text=extra))
    reviewed = apply_evidence(reviewed, rows, evidence)
    if user_only:
        reviewed = as_user_only(reviewed)

    return (
        {
            "section_id": section_id,
            "title": section_title,
            "guidance": section_guidance,
            **agent,
            **reviewed,
            **({"repeated": True} if repeated else {}),
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "total_tokens": tokens,
        },
        evidence,
    )


async def prepare_personal(provider: Any, *, template_id: str, instruction: str, chunks: list[SourceChunk],
                           details: dict[str, str] | None, lang: str = "vi") -> dict[str, Any]:
    """Đọc hồ sơ và tài liệu bên nhận: điền ô còn trống, đối chiếu yêu cầu, ghi chú khi nộp. Ô người dùng đã điền thì không đụng."""
    roles = personal.source_roles(chunks)
    me, them = personal.role_text(chunks, roles, personal.PROFILE), personal.role_text(chunks, roles, personal.TARGET)
    sources = f"HỒ SƠ NGƯỜI VIẾT:\n{me[:6000] or '(không có)'}\n\nTÀI LIỆU BÊN NHẬN:\n{them[:7000] or '(không có)'}"
    tokens = 0
    try:
        raw, _t, _ms, tokens = await _generate_json(provider, system=personal.FACTS_SYSTEM, user=f"YÊU CẦU CỦA NGƯỜI VIẾT (cũng là nguồn cho PERSON và TARGET): {instruction}\n\n{sources}",
                                                    schema=personal.FACTS_SCHEMA, max_tokens=500)
    except Exception:  # không trích được thì người dùng tự điền; email, điện thoại vẫn lấy bằng mã
        raw = None
    facts = personal.clean_facts(raw, me, them, instruction)
    job = personal.is_job(template_id, instruction)
    match: list[dict[str, str]] = []
    if job and me and them:
        try:
            raw, _t, _ms, more = await _generate_json(provider, system=personal.MATCH_SYSTEM, user=f"YÊU CẦU CỦA BÊN NHẬN:\n{them[:7000]}\n\nHỒ SƠ:\n{me[:6000]}",
                                                      schema=personal.MATCH_SCHEMA, max_tokens=900)
            tokens += more
            match = personal.clean_match(raw, me, them)
        except Exception:
            match = []
    who, to = facts["person"], facts["target"]
    if lang == "en" and (vi := {k: to[k] for k in ("recipient", "company", "position") if to.get(k) and not to[k].isascii()}):
        try:  # thư tiếng Anh thì tên vị trí, phòng ban, công ty cũng bằng tiếng Anh
            keys_en = {f"{k}_in_english": k for k in vi}
            raw, _t, _ms, more = await _generate_json(
                provider, system="You translate Vietnamese to English. Example: \"Phòng Nhân sự\" → \"Human Resources Department\"; \"Công ty TNHH Phần mềm Sao Mai\" → \"Sao Mai Software Co., Ltd.\"; "
                                 "\"Nhân viên kinh doanh\" → \"Sales Executive\". Write every value in English only, without Vietnamese accents.",
                user="Translate to English:\n" + "\n".join(f"{k}: {v}" for k, v in vi.items()),
                schema={"type": "object", "properties": {k: {"type": "string"} for k in keys_en}, "required": list(keys_en), "additionalProperties": False}, max_tokens=160)
            tokens += more
            to.update({keys_en[k]: str(v).strip(" ") for k, v in (raw or {}).items() if k in keys_en and isinstance(v, str) and v.strip() and personal.no_vietnamese(v)
                       and (keys_en[k] != "company" or set(personal.fold(vi["company"]).split()[-2:]) <= set(personal.fold(v).split()))})  # tên riêng "Sông Hàn" không được dịch thành "Han River"
        except Exception:  # không dịch được thì giữ tiếng Việt, người dùng sửa trên giấy
            pass
    study = ", ".join(x for x in (who.get("major", ""), who.get("school", "")) if x) if lang == "en" else ", ".join(
        x for x in (f"sinh viên {who['class_year']}" if who.get("class_year") else "", f"ngành {who['major']}" if who.get("major") else "", who.get("school", "")) if x)
    if not study and (m := re.search(r"(?i)\b(?:tôi|em|mình) (?:tên )?là [^,.;\n]{3,50},\s*((?:sinh viên|học sinh|học viên|nhân viên|giáo viên|giảng viên|kỹ sư|công nhân|cán bộ|trưởng|phó)[^,.;\n]{0,80})", instruction)):
        study = m.group(1).strip()
    asked = re.search(r"(?i)\bvị trí\s+([^,.;\n]{3,60}?)(?=\s+(?:ở|tại|của|cho|gửi|dựa|với|bằng)\b|[,.;\n]|$)", instruction)
    found = {"recipient": personal.recipient_of(to), "position": (to.get("position", "") or (asked.group(1).strip() if asked else "")) if job else "", "signer": personal.with_accents(who.get("name", ""), me) if lang == "vi" else who.get("name", ""), "birthday": who.get("birthday", ""), "place": who.get("city", ""),
             "study": study[:1].upper() + study[1:], "phone": who.get("phone", ""), "email": who.get("email", ""),
             "pronoun": personal.pronoun_of(instruction, me, (details or {}).get("pronoun", ""))}
    keys = {f["key"] for f in get_template(template_id)["fields"]}
    filled = {k: v for k, v in found.items() if (k in keys or k == "place") and v and not (details or {}).get(k, "").strip()}
    title = personal.application_title(facts, lang, instruction, template_id) if template_id == "application" or lang == "en" else personal.petition_title(instruction, facts)
    notes = {k: to[k] for k in ("deadline", "submit_to", "email_subject", "contact_person") if to.get(k)} if job else {}
    return {"details": {**(details or {}), **filled}, "filled": list(filled), "match": match, "notes": notes, "title": title, "roles": roles,
            "has_profile": bool(me), "total_tokens": tokens}


async def personal_check(provider: Any, text: str, evidence: list[SourceChunk], chunks: list[SourceChunk], roles: dict[str, str], said: str,
                         pronoun: str, lang: str, clean: bool = True) -> tuple[dict[str, Any], list[str]]:
    """Đối chiếu một đoạn thư: câu nói về mình phải có trong hồ sơ. Trả mục đã gắn căn cứ và các câu chưa có căn cứ."""
    me, them = personal.role_text(chunks, roles, personal.PROFILE), personal.role_text(chunks, roles, personal.TARGET)
    if clean:
        text = strip_letter_frame(_strip_inline_chunk_tags(text))
        text = personal.natural(re.sub(r"(?m)^\s*(?:[-*•]\s+|#+\s+)", "", text))
        text = text if lang == "en" else personal.fix_pronoun(text, pronoun)
    reviewed = _review_section(content=text, raw_citations=[], missing_info=[], evidence=evidence, extra_text=said)
    rows = await sentence_evidence(provider, reviewed["content"], evidence, said, roles)
    borrowed: dict[str, list[str]] = {}
    for r in rows:
        if terms := personal.borrowed_terms(r["text"], me, them, said):
            borrowed[r["text"]] = terms
            r.update(kind="none")
            for k in ("chunk_id", "source_id", "source_name", "index", "quote"):
                r.pop(k, None)
    if borrowed:
        reviewed["warnings"].append("Hồ sơ không có: " + ", ".join(dict.fromkeys(t for ts in borrowed.values() for t in ts)) + ".")
    bad = [r["text"] for r in rows if r["kind"] == "none"]
    if reviewed["status"] == "NO_EVIDENCE":  # đoạn chỉ có lời chào, nguyện vọng: không có gì cần căn cứ
        reviewed["status"] = "PARTIAL" if reviewed["warnings"] or bad else "COMPLETE"
    return apply_evidence(reviewed, rows, evidence), bad


def user_chunk(template_id: str, instruction: str, details: dict[str, str] | None) -> SourceChunk:
    """Không có tài liệu nào: căn cứ duy nhất là lời người dùng."""
    return SourceChunk(USER_SOURCE, USER_SOURCE, "Lời bạn viết", f"{instruction.strip()}\n{details_block(template_id, details)}".strip(), 0)


BLANK = "…………"


def as_user_only(section: dict[str, Any]) -> dict[str, Any]:
    """Mục viết chỉ từ lời người dùng: bỏ câu nêu việc người dùng chưa nói, và không treo nhãn "Đủ căn cứ" vì không có tài liệu để đối chiếu."""
    rows = section.get("evidence") or []
    bad = [r["text"] for r in rows if r["kind"] == "none"]
    content = section["content"]
    if bad:
        content = personal.drop_sentences(content.replace("**", ""), bad)
        content = re.sub(r"(?m)^[ \t]*(?:[-*+•]|\d+[.)])?[ \t]*[.:;,]?[ \t]*$\n?", "", content).strip()
    section.update(content=content or BLANK, citations=[], sources=[], warnings=[], status="USER_INPUT", unsupported_numbers=[], unsupported_identifiers=[],
                   evidence=[r for r in rows if r["kind"] != "none"], missing_info=[] if content else ["Bạn chưa nói nội dung cho mục này."])
    if bad:
        section["removed"] = [*(section.get("removed") or []), *bad]
    return section


_PLAIN_EXAMPLE = (
    "VÍ DỤ. Yêu cầu: \"thông báo cúp điện sáng thứ bảy 05/10, mọi người làm ở nhà, việc gấp gọi anh Nam\"\n"
    "Viết ĐÚNG: \"Sáng thứ Bảy, ngày 05/10, văn phòng cúp điện. Trong buổi sáng này, toàn thể nhân viên làm việc tại nhà. Trường hợp có việc gấp, đề nghị liên hệ anh Nam. Rất mong mọi người chủ động sắp xếp công việc.\"\n"
    "Viết SAI vì tự thêm: \"do điện lực bảo trì\", \"theo Quyết định số\", \"trước 17 giờ\", \"gửi email báo cáo\", \"vi phạm sẽ bị xử lý\".\n"
)


async def write_plain(provider: Any, *, template_id: str, tone_id: str, instruction: str, sections: list[dict[str, Any]], details: dict[str, str],
                      length: str = "standard", lang: str = "vi") -> list[dict[str, Any]]:
    """Không có tài liệu: viết cả bài trong một lần gọi, chỉ gồm phần người dùng có nói, rồi bỏ câu nêu việc người dùng chưa nói.
    sections rỗng: không ép theo dàn ý mẫu, vì ép thì mô hình bịa cho đủ mục."""
    started = time.perf_counter()
    template, given = get_template(template_id), details_block(template_id, details)
    said, letter = f"{given}\n{instruction}", template["layout"] == "letter"
    text_only = {"type": "string"}
    if sections:
        keys = [f"s{i + 1}" for i in range(len(sections))]
        ask = "Viết các mục (mục nào người dùng chưa nói gì thì để chuỗi rỗng):\n" + "\n".join(f"- {k} ({x['title']}): {x.get('guidance') or x['title']}" for k, x in zip(keys, sections))
    elif letter:
        keys, sections = ["body"], [{"id": "sec_1", "title": "Nội dung", "guidance": ""}]
        ask = "Viết `body`: phần thân thư, hai đến ba đoạn ngắn, đoạn cuối nêu điều mong người nhận làm."
    else:
        keys = ["parts"]
        ask = ("Viết `parts`: một đến ba phần, mỗi phần có `title` ngắn (không đánh số) và `content`. Chỉ lập phần nào người dùng đã nói đủ nội dung. "
               "`content` là câu văn trọn vẹn, có chủ ngữ; chỉ khi liệt kê từ hai việc hoặc hai người trở lên mới dùng gạch đầu dòng \"- \", không dùng bảng.")
    schema = {"type": "object", "required": keys, "additionalProperties": False, "properties": {"parts": {"type": "array", "minItems": 1, "maxItems": 4, "items": {
        "type": "object", "properties": {"title": text_only, "content": text_only}, "required": ["title", "content"], "additionalProperties": False}}}
        if keys == ["parts"] else {k: text_only for k in keys}}
    system = (f"Bạn viết thay người dùng một văn bản hoàn chỉnh, gửi đi được ngay. Loại: {template['name']}. Giọng: {get_tone(tone_id)['instruction']}\n{NO_SOURCE_RULE}"
               "Nói đủ mọi việc, mọi người, mọi mốc trong YÊU CẦU, mỗi ý một lần. Không ghi số hiệu văn bản, không viết căn cứ pháp lý.\n"
               + ("Không viết lời kính gửi, lời chào và chữ ký: đã in sẵn trên giấy.\n" if letter else "") + ("" if lang == "en" else _PLAIN_EXAMPLE) + language_rule(lang))
    user = f"YÊU CẦU: {instruction.strip()}\n{given}\n\n{ask}" + ("\nWrite everything in English." if lang == "en" else "")
    parsed, _raw, _ms, tokens = await _generate_json(provider, max_tokens=1300, schema=schema, system=system, user=user)
    if parsed and (lost_numbers := sorted(_digits(instruction) - _digits(json.dumps(parsed, ensure_ascii=False)))):  # sót ngày, giờ người dùng đã nói: nhờ viết lại một lần
        again, _raw, _ms, more = await _generate_json(
            provider, max_tokens=1300, schema=schema, system=system,
            user=f"{user}\n\nBẢN TRƯỚC: {json.dumps(parsed, ensure_ascii=False)}\nBản trước bỏ sót: {', '.join(lost_numbers)}. Viết lại cho đủ, không thêm ý mới.")
        tokens += more
        parsed = again if again and not set(lost_numbers) <= _digits(instruction) - _digits(json.dumps(again, ensure_ascii=False)) else parsed
    if keys == ["parts"]:
        parts = [p for p in (parsed or {}).get("parts") or [] if str(p.get("content") or "").strip()]
        sections = [{"id": f"sec_{i + 1}", "title": _clean_section_title(str(p.get("title") or "")) or "Nội dung", "guidance": ""} for i, p in enumerate(parts)]
        texts = [str(p["content"]) for p in parts]
    else:
        texts = [str((parsed or {}).get(k) or "") for k in keys]
    if not any(t.strip() for t in texts):
        raise ValueError("EMPTY_SECTION")
    out, previous, lost = [], "", []
    free = keys in (["parts"], ["body"])
    for text, x in zip(texts, sections):
        text = re.sub(r"\[[^\W\d][^\]\n]{2,40}\](?!\()", BLANK, re.sub(r"(?m)^#+\s+.*\n?", "", text)).strip()  # "[Tên khách hàng]" thành chỗ trống để điền
        text = personal.trim_to_said(drop_repeated_sentences(keep_em_pronoun(strip_letter_frame(text), instruction) if letter else text, previous), said)
        if template_id == "application" and not previous and (post := details.get("position", "").strip()) and not re.search(rf"(?i)(?:vị trí|position)[^.]{{0,12}}{re.escape(post)}", text):
            text = f"{personal.pronoun_of(instruction, '', '').capitalize()} viết thư này để ứng tuyển vị trí {post}. {text}" if lang == "vi" else f"I am writing to apply for the {post} position. {text}"
        done = as_user_only({"content": text, "evidence": await sentence_evidence(provider, text, [], said), "missing_info": [], "warnings": [],
                             "unsupported_numbers": [], "unsupported_articles": [], "evidence_chunks": 0})
        previous += f"\n{done['content']}"
        if done["content"] == BLANK and (letter or free):  # phần không còn câu nào đúng lời người dùng thì bỏ, không để giấy trống
            lost += done.get("removed") or []
            continue
        out.append({"section_id": x["id"], "title": x["title"], "guidance": x.get("guidance", ""), **assign_composer_agent(x["title"], x.get("guidance", "")), **done})
    if not out:  # bộ lọc bỏ hết: trả bản máy viết kèm cảnh báo còn hơn trả giấy trắng
        for text, x in zip(texts, sections):
            rows = await sentence_evidence(provider, text, [], said)
            out.append({"section_id": x["id"], "title": x["title"], "guidance": "", **assign_composer_agent(x["title"], ""), "content": text.strip(), "status": "PARTIAL", "evidence": rows,
                        "citations": [], "sources": [], "missing_info": [], "warnings": ["Có chi tiết bạn chưa nói tới. Hãy đọc kỹ và sửa các câu được đánh dấu."],
                        "unsupported_numbers": [], "unsupported_articles": [], "evidence_chunks": 0})
        lost = []
    if lost:
        out[-1]["removed"] = [*(out[-1].get("removed") or []), *lost]
    for s in out:
        s.update(latency_ms=round((time.perf_counter() - started) * 1000) // len(out), total_tokens=tokens // len(out))
    return out


async def write_then_translate(provider: Any, write: Any, *, instruction: str, details: dict[str, str], **rest: Any) -> list[dict[str, Any]]:
    """Nhờ bằng tiếng Việt, cần bản tiếng Anh, không có tài liệu: lọc câu tự thêm chỉ làm được khi hai bên cùng ngôn ngữ,
    nên viết và lọc bằng tiếng Việt trước rồi mới dịch. Viết thẳng tiếng Anh thì lọt cả tên trường bịa (15/12)."""
    request = re.sub(r"(?i)[\s,]*\b(?:(?:bằng|viết|bản|sang|dùng)\s+)*(?:tiếng anh|english)\b", " ", re.sub(r"(?i)cover letter", "thư xin việc", instruction)).strip()
    done = await write(provider, instruction=request, details=details, lang="vi", **rest)
    done = done[0] if isinstance(done, tuple) else done
    keys = [f"s{i + 1}" for i in range(len(done))]
    need, texts, ms, tokens = [k for k, s in zip(keys, done) if s["content"].strip() and s["content"] != BLANK], {}, 0, 0
    for _try in range(2):  # mô hình nhỏ đôi khi chép lại tiếng Việt: nhờ lại riêng các đoạn đó
        left = [k for k in need if k not in texts]
        if not left:
            break
        parsed, _raw, took, more = await _generate_json(
            provider, max_tokens=1500, schema={"type": "object", "properties": {k: {"type": "string"} for k in left}, "required": left, "additionalProperties": False},
            system="You are a Vietnamese-to-English translator. The output values must be in English. Translate sentence by sentence into natural business English. Add nothing, drop nothing. "
                   "Names of people, companies and places stay as written (Sông Hàn, not Han River). Keep every number, date and \"…………\" blank.",
            user="Translate each part into English:\n\n" + "\n\n".join(f"{k}:\n{s['content']}" for k, s in zip(keys, done) if k in left))
        ms, tokens = ms + took, tokens + more
        texts.update({k: t for k in left if (t := str((parsed or {}).get(k) or "").strip()) and no_vietnamese_words(t)})
    if len(texts) < len(need):
        raise ValueError("EMPTY_SECTION")
    for k, s in zip(keys, done):
        if k not in texts:
            continue
        text = texts[k]
        warn = [] if _digits(text) == _digits(s["content"]) else ["Con số trong bản dịch khác bản gốc. Hãy kiểm tra lại."]
        s.update(content=text, warnings=[*s.get("warnings", []), *warn], evidence=[{**e, "kind": "user"} for e in await sentence_evidence(provider, text, [], text)],
                 latency_ms=s["latency_ms"] + ms // len(done), total_tokens=s["total_tokens"] + tokens // len(done))
    return done


_MONTHS = "january february march april may june july august september october november december".split()


def _digits(text: str) -> set[str]:
    """Con số trong bài; "December 18" cũng là tháng 12."""
    return {n.lstrip("0") for n in re.findall(r"\d+", text)} | {str(i + 1) for i, m in enumerate(_MONTHS) if re.search(rf"\b{m.title()} \d|\d {m.title()}\b", text)}


def no_vietnamese_words(text: str) -> bool:
    """Tên người, địa danh có dấu vẫn được giữ; cả đoạn còn tiếng Việt thì là chưa dịch."""
    words = re.findall(r"\w+", text)
    return sum(not personal.no_vietnamese(w) for w in words) < .3 * max(1, len(words))


async def write_personal(provider: Any, *, template_id: str, tone_id: str, instruction: str, sections: list[dict[str, Any]], chunks: list[SourceChunk],
                         details: dict[str, str], match: list[dict[str, str]], length: str = "standard", lang: str = "vi",
                         before: str = "") -> tuple[list[dict[str, Any]], list[SourceChunk]]:
    """Viết cả lá thư trong MỘT lần gọi để các đoạn nối nhau, không lặp; rồi đối chiếu từng câu và chỉ sửa đoạn có câu không căn cứ."""
    started = time.perf_counter()
    roles = personal.source_roles(chunks)
    me, them = personal.role_text(chunks, roles, personal.PROFILE), personal.role_text(chunks, roles, personal.TARGET)
    pronoun = personal.pronoun_of(instruction, me, details.get("pronoun", ""))
    given = details_block(template_id, {k: v for k, v in details.items() if k != "pronoun"})
    said = f"{given}\n{instruction}"
    job = personal.is_job(template_id, instruction)
    room = evidence_budget_chars(provider, 1500) - len(given) - sum(len(m["need"]) + len(m["proof"]) for m in match)
    evidence = personal.fit_by_role(chunks, roles, max(1800, room), lambda cs: bm25_rank(f"{instruction} giới thiệu công ty mô tả công việc yêu cầu", cs))
    want = {"short": "Cả thư khoảng 130 đến 180 từ.", "long": "Cả thư khoảng 320 đến 420 từ."}.get(length, "Cả thư khoảng 200 đến 280 từ.")
    kind = "lá thư ứng tuyển" if template_id != "petition" else "lá đơn xin thực tập, xin việc" if job else "lá đơn hành chính"
    if not job:
        want = {"short": "Cả đơn khoảng 80 đến 120 từ.", "long": "Cả đơn khoảng 220 đến 300 từ."}.get(length, "Cả đơn khoảng 120 đến 180 từ.")
    me_word = "I" if lang == "en" else pronoun
    system = (
        f"Bạn viết thay người dùng một {kind}. Giọng: {get_tone(tone_id)['instruction']} Câu chữ tự nhiên như người thật viết, cụ thể, không sáo rỗng, không khoe chung chung. {want}\n"
        + (f"Xưng \"{me_word}\", gọi bên nhận là \"Quý công ty\" (hoặc Quý trường, Quý cơ quan nếu đúng hơn).\n" if job else
           f"Xưng \"{me_word}\", gọi bên nhận theo đúng tên người dùng nêu (Ban Giám đốc, nhà trường, phòng, thầy cô). Nói thẳng việc xin, lý do, thời gian; không quảng bá bản thân.\n")
        + ("" if chunks else NO_SOURCE_RULE) +
        "QUY TẮC BẮT BUỘC:\n"
        "1. Điều nói về người viết (kỹ năng, dự án, kinh nghiệm, điểm, thời gian) chỉ lấy từ HỒ SƠ CỦA NGƯỜI VIẾT, THÔNG TIN NGƯỜI DÙNG CUNG CẤP hoặc YÊU CẦU. Hồ sơ không có thì không viết.\n"
        "2. TÀI LIỆU CỦA BÊN NHẬN là việc họ cần và thông tin về họ. Không bao giờ biến yêu cầu của họ thành điều người viết đã làm.\n"
        "3. Không tự đặt số liệu, quy mô dự án, thời gian, tên người. Không hứa số ngày đi làm nếu người dùng không điền. Dự án trong hồ sơ chỉ có tên thì chỉ nêu tên, không tự kể thêm chức năng.\n"
        "4. Không viết lời kính gửi, không ký tên, không ghi ngày, không lặp tiêu đề mục, không dùng gạch đầu dòng, không chèn mã nguồn. Mỗi ý chỉ nói một lần trong cả thư.\n"
        "5. Không chê bản thân, không kể điều hồ sơ chưa có. Không viết \"theo hồ sơ\", \"trong CV\".\n"
        "6. Mỗi câu chỉ nêu một điểm của hồ sơ và viết sát chữ hồ sơ; việc làm ở nơi nào thì ghi đúng nơi đó, không gộp hai nơi. Câu nói về bên nhận viết riêng, không gộp với câu nói về mình.\n"
        "7. Năm học, trường, ngành chỉ ghi đúng như thông tin có; thiếu thì bỏ qua, không đoán.\n" + language_rule(lang)
    )
    plan = "\n".join(f"- s{i + 1} ({x['title']}): {x.get('guidance') or x['title']}" for i, x in enumerate(sections))
    user = (
        "\n\n".join(x for x in (f"YÊU CẦU: {instruction.strip() or get_template(template_id)['short_desc']}", given, personal.match_block(match),
                                personal.labelled_block(evidence, roles)) if x) + "\n\n"
    ) + (f"CÁC ĐOẠN ĐÃ VIẾT (không lặp lại):\n{before[:2500]}\n\n" if before.strip() else "") + f"Viết các đoạn sau, mỗi đoạn là văn xuôi liền mạch:\n{plan}"

    def schema(keys: list[str]) -> dict[str, Any]:
        return {"type": "object", "properties": {k: {"type": "string"} for k in keys}, "required": keys, "additionalProperties": False}

    async def check(text: str) -> tuple[dict[str, Any], list[str]]:
        return await personal_check(provider, text, evidence, chunks, roles, said, pronoun, lang)

    keys = [f"s{i + 1}" for i in range(len(sections))]
    parsed, _raw, _ms, tokens = await _generate_json(provider, system=system, user=user, schema=schema(keys), max_tokens=1500)
    texts = {k: str((parsed or {}).get(k) or "").strip() for k in keys}
    if not any(texts.values()):
        raise ValueError("EMPTY_SECTION")
    if lang == "vi" and not personal.no_vietnamese(signer := details.get("signer", "").strip()):  # hồ sơ tiếng Anh ghi tên không dấu: viết theo tên có dấu
        bare = "".join(ch for ch in unicodedata.normalize("NFD", signer.replace("Đ", "D").replace("đ", "d")) if not unicodedata.combining(ch))
        texts = {k: re.sub(rf"(?i)\b{re.escape(bare)}\b", signer, v) for k, v in texts.items()}
    intro = personal.intro_sentence(details, pronoun, lang) if not before and template_id == "application" else ""
    if intro and texts[keys[0]] and personal.fold(details.get("signer", "")) not in personal.fold(texts[keys[0]]):
        texts[keys[0]] = f"{intro} {texts[keys[0]]}"
    results: dict[str, dict[str, Any]] = {}
    previous = before
    for k in keys:
        body = drop_repeated_sentences(texts[k], previous) if texts[k] else ""
        if not body:
            results[k] = {}
            continue
        reviewed, bad = await check(body)
        if bad:
            fixed, _raw, _ms, more = await _generate_json(
                provider, system=system, schema=schema([k]), max_tokens=600,
                user=f"{user}\n\nĐOẠN {k} ĐÃ VIẾT:\n{reviewed['content']}\n\nCác câu sau KHÔNG có trong hồ sơ hay tài liệu:\n" + "\n".join(f"- {b}" for b in bad)
                + f"\nViết lại riêng đoạn {k}: bỏ hoặc sửa các câu đó cho đúng hồ sơ, giữ các câu còn lại, không thêm ý mới.")
            tokens += more
            again = drop_repeated_sentences(str((fixed or {}).get(k) or "").strip(), previous)
            if again:
                second, bad2 = await check(again)
                if len(bad2) < len(bad):
                    reviewed, bad = second, bad2
        # 15/12: câu khẳng định về bản thân mà không dò được căn cứ thì bỏ và báo cho người dùng, không để lọt vào hồ sơ gửi đi
        known = f"{me}\n{them}\n{said}"
        risky = bad if not chunks else [b for b in bad if personal.borrowed_terms(b, me, them, said) or personal.must_drop(b, known)]
        if risky:
            kept = personal.drop_sentences(reviewed["content"], risky)
            n = len(re.findall(r"\w+", kept))
            if n < 8 and job and not before:
                kept = (kept + " " if n >= 3 else "") + personal.fallback_paragraph(keys.index(k), len(keys), details, pronoun, lang, template_id == "petition")
            if intro and k == keys[0] and personal.fold(details.get("signer", "")) not in personal.fold(kept):
                kept = f"{intro} {kept}"
            if n < 3 and not job and not before and k == keys[0]:
                kept = personal.plain_request(instruction, pronoun)
            if not kept.strip():
                reviewed = {**reviewed, "content": "", "removed": risky}
            else:
                reviewed, _bad = await check(kept)
                reviewed["removed"] = risky
        results[k] = reviewed
        previous = f"{previous}\n{reviewed['content']}"
    last = results.get(keys[-1]) or {}
    if not before and len(sections) > 1 and last.get("content") and not re.search(r"(?i)cảm ơn|thank", last["content"]):
        last["content"] += " Thank you for your time and consideration." if lang == "en" else f" {pronoun[:1].upper()}{pronoun[1:]} xin chân thành cảm ơn."
    agent = agent_metadata("hr")
    spent = round((time.perf_counter() - started) * 1000)
    out = []
    for k, x in zip(keys, sections):
        if (not results[k] or not results[k]["content"]) and not job and len(sections) > 1 and any((r or {}).get("content") for r in results.values()):
            if out and (results[k] or {}).get("removed"):  # đơn hành chính không cần đủ mục: lý do thường đã nói ngay ở câu xin
                out[-1]["removed"] = [*(out[-1].get("removed") or []), *results[k]["removed"]]
            continue
        if not results[k] or not results[k]["content"]:
            removed = (results[k] or {}).get("removed") or []
            out.append({"section_id": x["id"], "title": x["title"], "guidance": x.get("guidance", ""), **agent, "content": "", "status": "FAILED",
                        "error": "Chưa viết được: hồ sơ chưa có thông tin cho đoạn này.", "citations": [], "sources": [], "evidence": [], "removed": removed,
                        "missing_info": [], "warnings": [], "unsupported_numbers": [], "unsupported_articles": [], "evidence_chunks": len(evidence), "latency_ms": 0, "total_tokens": 0})
            continue
        done = results[k] if chunks else as_user_only(results[k])
        out.append({"section_id": x["id"], "title": x["title"], "guidance": x.get("guidance", ""), **agent, **done,
                    "latency_ms": spent // len(sections), "total_tokens": tokens // len(sections)})
    return out, evidence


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
    template_id: str = "custom",
    instruction: str = "",
    details: dict[str, str] | None = None,
) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Viết lại riêng 1 mục (shorten / expand / table / custom) không làm ảnh hưởng các mục khác."""
    started = time.perf_counter()
    tone = get_tone(tone_id)
    agent = assign_composer_agent(section_title, current_content[:240], requested_agent=requested_agent, embed=embed)
    top_k = 8 if mode == "expand" else 6
    query = f"{section_title}. {custom_instruction}. {current_content[:300]}".strip()
    given = details_block(template_id, details)
    said = f"{given}\n{instruction}\n{custom_instruction}".strip()
    user_only = not all_chunks
    private = template_id in personal.PERSONAL_TEMPLATES
    roles = personal.source_roles(all_chunks) if private else {}
    room = evidence_budget_chars(provider, 1100) - min(len(current_content), 3000)
    evidence = [user_chunk(template_id, f"{instruction}\n{custom_instruction}\n{current_content}", details)] if user_only else (
        personal.fit_by_role(all_chunks, roles, max(1800, room - len(said)), lambda cs: bm25_rank(query, cs)) if private
        else whole_if_fits(all_chunks, room - len(given)) or _retrieve_section_evidence(
            pipeline,
            query=query,
            all_chunks=all_chunks,
            source_ids=source_ids,
            top_k=top_k,
        ))

    if mode == "custom" and re.search(r"(?i)ngắn (?:gọn|lại|hơn)|rút gọn|súc tích|shorter|concise", custom_instruction):
        mode = "shorten"
    mode_rule = _REWRITE_PROMPTS.get(mode, _REWRITE_PROMPTS["custom"])
    if mode == "shorten" and (words := len(current_content.split())) > 20:  # mô hình nhỏ theo con số tốt hơn theo "50%"
        mode_rule += f" Bản hiện tại {words} từ, bản mới không quá {round(words * .65)} từ: bỏ ý phụ, gộp câu."
    verified = "" if private else verified_changes_block(all_chunks, f"{section_title} {custom_instruction} {current_content[:300]}")
    lang = "en" if personal.language_of(f"{instruction} {custom_instruction}") == "en" or (len(current_content.split()) > 12 and current_content.isascii()) else "vi"
    if private and all_chunks:
        evidence_block = personal.labelled_block(evidence, roles)
    else:
        evidence_block, evidence = _fit_evidence(evidence, max(1500, room - len(verified) - len(given))) if evidence else ("(Không có đoạn nguồn bổ sung)", [])
    if verified:
        evidence_block = f"{verified}\n\n{evidence_block}"

    system = (
        f"Bạn là {agent['agent_name']} ({agent['agent_title_vi']}) thuộc đội 11 Agent của OrchestrIQ Studio.\n"
        f"Phong cách: {tone['instruction']}\n"
        f"Yêu cầu biên tập: {mode_rule}\n"
        + ("Đây là thư, đơn của chính người dùng: văn xuôi, không gạch đầu dòng, không viết lời kính gửi và chữ ký. Điều nói về người viết chỉ lấy từ HỒ SƠ CỦA NGƯỜI VIẾT; "
           "yêu cầu của bên nhận không phải kinh nghiệm của người viết.\n" if private else "")
        + (NO_SOURCE_RULE if user_only else "") +
        "TUYỆT ĐỐI KHÔNG tự thêm số liệu hay điều khoản không có trong tài liệu gốc. "
        "Liệt kê đầy đủ mã đoạn đã dùng trong `citations` và các thông tin còn thiếu trong `missing_info`." + language_rule(lang)
    )
    user = (
        f"Văn bản: {doc_title}\n{given}\n"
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
    if mode != "fix" and personal.fold(raw_content) == personal.fold(current_content):
        # mô hình nhỏ hay chép lại nguyên bản cũ: nhờ lại một lần, nói rõ là chưa đổi
        parsed, fallback_raw, _llm_ms, more = await _generate_json(
            provider, system=system, user=f"{user}\n\nBản vừa trả về giống hệt NỘI DUNG HIỆN TẠI. Hãy viết lại thật sự khác theo yêu cầu: {custom_instruction.strip() or mode_rule}",
            schema=_SECTION_SCHEMA, max_tokens=1100)
        tokens += more
        raw_content, raw_cites, missing_info = _extract_section_payload(parsed, fallback_raw)
    if not raw_content.strip():
        raise ValueError("EMPTY_SECTION")
    if private:
        me = personal.role_text(all_chunks, roles, personal.PROFILE)
        # câu người dùng đã giữ trong bản hiện tại thì không tự ý bỏ, chỉ báo chưa có căn cứ
        reviewed, _bad = await personal_check(provider, raw_content, evidence, all_chunks, roles, said, personal.pronoun_of(instruction, me, (details or {}).get("pronoun", "")), lang)
    else:
        reviewed = _review_section(
            section_title=section_title,
            content=raw_content,
            raw_citations=raw_cites,
            missing_info=missing_info,
            evidence=evidence,
            extra_text=f"{verified}\n{said}",
        )
        # chữ "Đủ căn cứ" chỉ hiện khi Reviewer đã đối chiếu, kể cả mục viết lại
        reviewed, extra_tokens = await _llm_review(provider, system, user, reviewed, raw_cites, section_title, evidence, f"{verified}\n{said}".strip())
        tokens += extra_tokens
        reviewed = apply_evidence(reviewed, await sentence_evidence(provider, reviewed["content"], evidence, said), evidence)
    if user_only:
        reviewed = as_user_only(reviewed)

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
                        details: dict[str, str] | None, all_chunks: list[SourceChunk], source_ids: list[str], instruction: str = "",
                        ) -> tuple[dict[str, Any], list[SourceChunk]]:
    """Kiểm chứng lại nội dung người dùng tự sửa. Không đổi một chữ nào; chỉ trả trạng thái, nguồn và cảnh báo."""
    given = details_block(template_id, details)
    said = f"{given}\n{instruction}".strip()
    room = evidence_budget_chars(provider, 500) - min(len(content), 4000)
    if not all_chunks:  # không có tài liệu nào để đối chiếu: nói thẳng, không chấm
        return {"status": "USER_INPUT", "citations": [], "sources": [], "evidence": [], "missing_info": [], "warnings": [],
                "unsupported_numbers": [], "unsupported_articles": [], "unsupported_identifiers": [], "evidence_chunks": 0}, []
    if template_id in personal.PERSONAL_TEMPLATES:
        roles = personal.source_roles(all_chunks)
        evidence = personal.fit_by_role(all_chunks, roles, max(1800, room), lambda cs: bm25_rank(content[:600], cs))
        reviewed, _bad = await personal_check(provider, content, evidence, all_chunks, roles, said, "", "", clean=False)
        reviewed.pop("content")
        return reviewed, evidence
    evidence = whole_if_fits(all_chunks, room) or _retrieve_section_evidence(
        pipeline, query=f"{section_title}. {content[:600]}", all_chunks=all_chunks, source_ids=source_ids, top_k=8)
    _block, evidence = _fit_evidence(evidence, room)
    reviewed = _review_section(content=content, raw_citations=[], missing_info=[], evidence=evidence, extra_text=said)
    if reviewed["status"] != "NO_EVIDENCE" and reviewer_enabled(complex_request=True):
        review = await review_answer(provider, content, "\n\n".join([said, *(c.text for c in evidence)]), RunMetrics())
        if review["status"] == "ok" and review["unsupported"]:
            reviewed["warnings"].append("Reviewer chưa thấy trong tài liệu: " + "; ".join(f"“{c}”" for c in review["unsupported"][:5]))
            reviewed["status"] = "PARTIAL"
        elif review["status"] not in ("ok", "skipped"):
            reviewed["warnings"].append("Reviewer chưa đối chiếu được mục này; hãy tự kiểm tra với nguồn.")
            reviewed["status"] = "PARTIAL"
    reviewed = apply_evidence(reviewed, await sentence_evidence(provider, content, evidence, said), evidence)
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
