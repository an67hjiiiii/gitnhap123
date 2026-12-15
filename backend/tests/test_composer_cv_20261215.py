"""15/12: CV thật + tin tuyển dụng → đơn, thư xin thực tập. Các lỗi tái hiện được ở docs/verification/soan-thao-2026-12-15."""
from __future__ import annotations

from app.ingestion.ocr import add_new_lines, broken_accents


def test_pdf_with_split_accents_is_detected_but_normal_vietnamese_is_not() -> None:
    assert broken_accents("Ki ề u Đ ứ c Chung Th ự c t ậ p sinh L ậ p trình viên")
    assert not broken_accents("Ở đây có ý kiến: em ở Đà Nẵng, ý của em là à ừ thì ở lại. Ở ý ở ý ở ý ở ý")
    assert not broken_accents("Software Engineer Intern at FPT")


def test_scanned_copy_of_the_same_line_is_not_added_twice() -> None:
    native = "Sinh viên năm cuối ngành Công nghệ Phần mềm\nDự án học tập & cá nhân\n0796 832 711"
    scanned = "Sinh viên năm cuối ngành Công nghệ Phần mềm\nDự ớn học tập & có nhân\n079683271U\nBẰNG KHEN CẤP THÀNH PHỐ"
    assert add_new_lines(native, scanned) == native + "\n\nBẰNG KHEN CẤP THÀNH PHỐ"
