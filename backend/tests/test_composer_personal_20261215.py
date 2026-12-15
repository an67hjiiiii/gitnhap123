"""15/12: thư, đơn viết từ hồ sơ hoặc chỉ từ lời người dùng: căn cứ từng câu, không bịa, chọn đúng tài liệu."""
from __future__ import annotations

import asyncio
import io
import json
import zipfile
from types import SimpleNamespace

import pytest

from app.analysis import composer, reading
from app.analysis import composer_personal as personal
from app.core.types import SourceChunk


def chunk(sid: str, name: str, text: str, index: int = 0) -> SourceChunk:
    return SourceChunk(f"{sid}_c{index}", sid, name, text, index)


CV = chunk("cv", "CV_Nguyen_An.pdf", "Nguyễn Văn An\nEmail: an@x.vn\nĐiện thoại: 0901 234 567\nHỌC VẤN\nĐại học Duy Tân, Công nghệ Phần mềm, GPA 3.2\nKỸ NĂNG\nReact, Spring Boot, MySQL, RESTful API\nDỰ ÁN\nTravel Planner, Kho Online")
JD = chunk("jd", "Tuyen_dung_TTS.docx", "Công ty TNHH Sông Hàn tuyển dụng thực tập sinh lập trình web.\nYêu cầu ứng viên: biết React, Docker.\nHạn nộp hồ sơ: 10/01/2027. Gửi về tuyendung@x.vn")
LEAVE = chunk("leave", "quy_dinh.txt", "Quy định nghỉ phép năm. Nhân viên được nghỉ 14 ngày phép. Phép chưa dùng được chuyển sang quý I, quá ngày 31/03 thì hết giá trị.")


class Scripted:
    """Mô hình giả: trả lần lượt các câu trả lời đã soạn."""

    def __init__(self, *answers: dict) -> None:
        self.answers, self.calls = list(answers), []

    async def generate_structured(self, *, system: str, user: str, response_schema: dict, max_output_tokens: int = 800):
        self.calls.append(user)
        return SimpleNamespace(text=json.dumps(self.answers.pop(0), ensure_ascii=False), usage=SimpleNamespace(total_tokens=1))


SAID = "email xin lỗi khách hàng vì giao hàng trễ 2 ngày, hẹn giao lại ngày 18/12"


@pytest.mark.parametrize("sentence, ok", [
    ("Chúng tôi xin lỗi Quý khách hàng vì giao hàng trễ 2 ngày.", True),
    ("Đơn hàng sẽ được giao lại vào ngày 18/12.", True),
    ("Mong Quý khách hàng thông cảm.", True),
    ("Nguyên nhân là do sự cố trong quy trình vận chuyển.", False),
    ("Vui lòng phản hồi trước 17h.", False),
    ("Chúng tôi tặng Quý khách phiếu giảm giá 10%.", False),
    ("Tôi là Nguyễn Văn A, gửi lời xin lỗi khách hàng.", False),
])
def test_without_documents_only_what_the_user_said_is_kept(sentence: str, ok: bool) -> None:
    assert (personal.said_kind(sentence, SAID) != "none") is ok


def test_added_tail_or_head_is_cut_and_the_true_part_stays() -> None:
    assert "đảm bảo" not in personal.trim_to_said("Chúng tôi sẽ giao lại vào ngày 18/12 để đảm bảo mọi nhu cầu sản xuất kinh doanh của đối tác.", SAID)
    assert "18/12" in personal.trim_to_said("Chúng tôi sẽ giao lại vào ngày 18/12 để đảm bảo mọi nhu cầu sản xuất kinh doanh của đối tác.", SAID)
    assert personal.trim_to_said("Giao lại ngày 18/12/2019.", SAID) == "Giao lại ngày 18/12."


def test_plain_document_drops_invented_sentence_and_asks_again_for_missing_dates() -> None:
    ai = Scripted({"body": "Chúng tôi xin lỗi khách hàng vì giao hàng trễ 2 ngày."},
                  {"body": "Chúng tôi xin lỗi khách hàng vì giao hàng trễ 2 ngày. Nguyên nhân là do bão lớn tại cảng. Chúng tôi hẹn giao lại ngày 18/12."})
    out = asyncio.run(composer.write_plain(ai, template_id="email", tone_id="formal", instruction=SAID, sections=[], details={}))
    assert len(ai.calls) == 2 and "18" in ai.calls[1]
    assert "18/12" in out[0]["content"] and "bão" not in out[0]["content"]
    assert any("bão" in x for x in out[0]["removed"]) and out[0]["status"] == "USER_INPUT"


def test_english_without_documents_is_filtered_in_vietnamese_then_translated() -> None:
    ai = Scripted({"body": "Chúng tôi xin lỗi khách hàng vì giao hàng trễ 2 ngày. Nguyên nhân là do bão lớn tại cảng. Chúng tôi hẹn giao lại ngày 18/12."},
                  {"s1": "We apologise for the 2-day delay. We will deliver again on December 18."})
    out = asyncio.run(composer.write_then_translate(ai, composer.write_plain, template_id="email", tone_id="formal",
                                                    instruction="viết email tiếng Anh " + SAID[6:], sections=[], details={}))
    assert "bão" not in ai.calls[-1] and out[0]["content"].startswith("We apologise") and out[0]["warnings"] == []


def test_only_the_related_documents_are_picked() -> None:
    chunks = [CV, JD, LEAVE]
    assert composer.pick_sources(chunks, "email nhắc nhân viên dùng hết phép năm theo quy định nghỉ phép") == ["leave"]
    assert set(composer.pick_sources(chunks, "soạn giấy xin thực tập dựa trên CV của tôi và tin tuyển dụng này")) == {"cv", "jd"}
    assert composer.pick_sources(chunks, "thông báo lịch nghỉ Tết") == []
    assert composer.pick_sources([*chunks, chunk("cv2", "CV_Nguyen_An.pdf", CV.text)], "xem lại CV") == ["cv"]  # tải hai lần


def test_claims_gathered_from_several_cv_lines_count_as_grounded() -> None:
    assert personal.terms_covered("I have built Travel Planner with React and Spring Boot.", [CV]) == "cv_c0"
    assert personal.terms_covered("I have built Travel Planner with React and Docker.", [CV]) is None
    assert personal.terms_covered("I led 12 people on Travel Planner with React and MySQL.", [CV]) is None


def test_name_takes_the_spelling_with_accents() -> None:
    assert personal.with_accents("Nguyen Van An", CV.text) == "Nguyễn Văn An"
    assert personal.with_accents("John Smith", CV.text) == "John Smith"


def test_year_added_to_a_date_is_removed() -> None:
    assert composer.strip_added_year("trước ngày 31/03/2026", LEAVE.text) == "trước ngày 31/03"
    assert composer.strip_added_year("trước ngày 10/01/2027", JD.text) == "trước ngày 10/01/2027"


def test_unmatched_sentence_still_points_to_the_nearest_passage() -> None:
    ai = SimpleNamespace()  # không có mô hình đối chiếu
    rows = asyncio.run(composer.sentence_evidence(ai, "Phép chưa dùng được chuyển sang quý I cho mọi cộng tác viên thời vụ nước ngoài.", [LEAVE, JD]))
    assert rows[0]["kind"] == "none" and rows[0]["source_id"] == "leave" and "chuyển sang quý I" in rows[0]["quote"]


def test_sentence_with_made_up_date_leaves_the_paper_but_is_listed() -> None:
    rows = [{"text": "Phép còn 5 ngày.", "kind": "source"}, {"text": "Hãy trả lời trước ngày 15/12/2026.", "kind": "none"}]
    reviewed = {"content": "Phép còn 5 ngày. Hãy trả lời trước ngày 15/12/2026.", "unsupported_identifiers": ["15/12/2026"]}
    out, left = composer.drop_made_up(reviewed, rows, lambda t: {"content": t})
    assert out == {"content": "Phép còn 5 ngày.", "removed": ["Hãy trả lời trước ngày 15/12/2026."]} and len(left) == 1


def _docx_text(**template) -> str:
    data = reading.markdown_to_docx("Tôi xin nghỉ phép ngày 20/12.", template)
    return zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()


def test_exported_petition_and_email_are_ready_to_send() -> None:
    details = {"signer": "Nguyễn Văn An", "place": "Đà Nẵng", "recipient": "Ban Giám đốc"}
    petition = _docx_text(mode="petition", title="Đơn xin nghỉ phép", details=details)
    for part in ("Độc lập - Tự do - Hạnh phúc", "ĐƠN XIN NGHỈ PHÉP", "Kính gửi: Ban Giám đốc", "Tôi tên là: Nguyễn Văn An", "Đà Nẵng, ngày", "NGƯỜI LÀM ĐƠN"):
        assert part in petition
    assert "Đà Nẵng" not in _docx_text(mode="letter", title="Nhắc lịch", details={**details, "no_date": "1"})


def test_original_page_opens_when_the_pdf_has_bytes_before_its_header(monkeypatch) -> None:
    from app.ingestion import ocr_review, page_render
    seen = []
    monkeypatch.setattr(page_render, "_run", lambda *a, **k: seen.append(a) or (_ for _ in ()).throw(RuntimeError("đã vào nhánh PDF")))
    with pytest.raises(RuntimeError, match="nhánh PDF"):
        ocr_review.page_png(b"\n%PDF-1.4 ...", 1)
    assert seen
