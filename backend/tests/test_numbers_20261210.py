"""10/12 (Đợt 4): số liệu và tính toán có nguồn."""
from app.core.answer_checks import _scale_equivalents, mislabeled_numbers
from app.research.vanilla import is_calc_question
from app.research.worker import _needs_pal_verification, pal_input_sources, pal_results

EV = ("[src_a_c1 | Tài liệu: BCTN.pdf | tr. 169] Bảng: KQKD | Đơn vị: triệu đồng | Cột: 2025, 2024\n"
      "Doanh thu bán hàng và cung cấp dịch vụ (mã 01) | 2025: 72.010.500 | 2024: 62.848.880\n"
      "Doanh thu thuần về bán hàng và cung cấp dịch vụ (mã 10) | 2025: 71.892.300 | 2024: 62.727.930\n"
      "Giá vốn hàng bán (mã 11) | 2025: 45.100.700 | 2024: 39.567.640")


def test_derived_metric_question_triggers_code_calculation_without_numbers():
    assert is_calc_question("Biên lợi nhuận gộp năm 2025 của FPT là bao nhiêu?")
    assert _needs_pal_verification("Tính ROE năm 2025", None)
    assert not is_calc_question("Tốc độ tăng trưởng GDP 6 tháng đầu năm 2025 là bao nhiêu?")  # tra số đã ghi sẵn


def test_pal_inputs_must_come_from_documents():
    code = "rev = 71892300\ncogs = 45100700\nmargin = (rev - cogs) / rev"
    unsourced, origin = pal_input_sources(code, "Biên lợi nhuận gộp 2025?", EV)
    assert unsourced == [] and "Giá vốn" in origin["cogs"]
    unsourced, _ = pal_input_sources("rev = 80000000\nm = rev * 2", "Doanh thu?", EV)
    assert unsourced == ["rev = 80000000"]
    assert pal_results("[KẾT QUẢ TÍNH BẰNG MÁY — CHƯA XÁC THỰC: ...]\n- m = rev * 2 = 160.000.000 (raw: 160000000)") == []


def test_number_from_wrong_row_or_year_is_flagged():
    assert mislabeled_numbers("Doanh thu thuần năm 2025 đạt 45.100.700 triệu đồng.", EV)
    assert mislabeled_numbers("Doanh thu thuần năm 2025 đạt 62.727.930 triệu đồng.", EV)
    assert not mislabeled_numbers("Doanh thu thuần năm 2025 đạt 71.892.300 triệu đồng.", EV)
    assert not mislabeled_numbers("Giá vốn hàng bán 2025 là 45.100.700, doanh thu thuần là 71.892.300.", EV)
    assert not mislabeled_numbers("Năm 2025 là 71.892.300, năm 2024 là 62.727.930 (doanh thu thuần).", EV)


def test_million_and_dong_units_are_equivalent():
    eq = _scale_equivalents("Lương 12 triệu đồng; phí 1.500.000.000 đồng")
    assert {"12000000", "1.5"} <= eq
    assert "72010.5" in _scale_equivalents("Đơn vị: triệu đồng\nDoanh thu | 2025: 72.010.500")


def test_false_premise_against_table_row():
    from app.core.answer_checks import premise_hint
    assert "KHÔNG đúng" in premise_hint("Doanh thu thuần năm 2025 là 80.000 tỷ đúng không?", EV)
    assert premise_hint("Doanh thu thuần năm 2025 là 71.892,3 tỷ đúng không?", EV) == ""
    assert premise_hint("Doanh thu thuần năm 2025 là bao nhiêu?", EV) == ""
