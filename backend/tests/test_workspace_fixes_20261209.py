"""Đợt sửa 09/12/2026: các lỗi tìm ra khi chạy lại đánh giá hai chế độ (Hỏi nhanh / Điều phối) trên kho văn bản thật."""
from app.core.answer_checks import apply_calc, bracket_chunk_ids, inapplicable_rates, matching_table_rows, missing_years
from app.core.types import SourceChunk
from app.research.attribution import calc_match
from app.research.input_normalizer import normalize_user_input
from app.research.pipeline import corpus_languages, names_other_language_doc
from app.research.vanilla import is_calc_question
from app.research.worker import _pal_code, _pal_computes
from app.retrieval.multilingual import build_product_bilingual_query

D98 = ("Điều 98. Tiền lương làm thêm giờ, làm việc vào ban đêm\n"
       "1. Người lao động làm thêm giờ được trả lương tính theo đơn giá tiền lương hoặc tiền lương thực trả theo công việc đang làm như sau:\n"
       "a) Vào ngày thường, ít nhất bằng 150%;\nb) Vào ngày nghỉ hằng tuần, ít nhất bằng 200%;\n"
       "c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương, ít nhất bằng 300% chưa kể tiền lương ngày lễ, tết, ngày nghỉ có hưởng lương "
       "đối với người lao động hưởng lương ngày.\n"
       "2. Người lao động làm việc vào ban đêm thì được trả thêm ít nhất bằng 30% tiền lương tính theo đơn giá tiền lương "
       "hoặc tiền lương thực trả theo công việc của ngày làm việc bình thường.\n"
       "3. Người lao động làm thêm giờ vào ban đêm thì ngoài việc trả lương theo quy định tại khoản 1 và khoản 2 Điều này, "
       "người lao động còn được trả thêm 20% tiền lương tính theo đơn giá tiền lương.")
Q19 = ("Một người lao động hưởng lương 9.360.000 đồng/tháng, tháng có 26 ngày làm việc, mỗi ngày 8 giờ. Theo Bộ luật Lao động 2019, "
       "tiền lương giờ là bao nhiêu và nếu làm thêm 4 giờ vào ngày lễ thì được trả ít nhất bao nhiêu?")
TABLE = ("[src_a_c0003 | Tài liệu: C06_Nghi_dinh_293-2025.pdf] Điều 3. Mức lương tối thiểu\n"
         "Vùng Mức lương tối thiểu tháng(Đơn vị: đồng/tháng) Mức lương tối thiểu giờ\n"
         "Vùng I 5.310.000 25.500\nVùng II 4.730.000 22.700\nVùng III 4.140.000 20.000\n\n"
         "[src_b_c0003 | Tài liệu: C07_Nghi_dinh_399-2026.pdf] Điều 3.\nVùng I 5.700.000   27.400  \nVùng III 4.450.000   21.400  ")


def test_chuan_hoa_dau_vao_giu_so_la_ma():
    q = "Mức lương tối thiểu tháng vùng III năm 2027 tăng bao nhiêu?"
    assert "vùng III" in normalize_user_input(q).normalized
    assert "nhiều quá" in normalize_user_input("tài liệu nhiềuuuu quááá").normalized


def test_dong_bang_khop_dung_nhan_vung():
    rows = matching_table_rows("lương vùng III năm 2027 so với 2026", TABLE)
    assert rows == ["- C06_Nghi_dinh_293-2025.pdf: Vùng III 4.140.000 20.000", "- C07_Nghi_dinh_399-2026.pdf: Vùng III 4.450.000   21.400"]
    assert matching_table_rows("Điều 3 nói gì?", TABLE) == []  # "Điều 3" là tiêu đề, không phải dòng bảng


def test_he_so_ban_dem_trong_dong_tinh_viet_thuong():
    bad = "- Làm thêm 4 giờ ngày lễ: 300% (ngày lễ) + 20% (làm thêm giờ vào ban đêm) = 320% = 144.000 đồng"
    assert inapplicable_rates(bad, D98, Q19) == ["20% (chỉ áp dụng cho làm việc ban đêm)"]
    assert inapplicable_rates("- 45.000 × 4 × 300% = 540.000 đồng", D98, Q19) == []
    assert inapplicable_rates(bad, D98, Q19.replace("ngày lễ", "ban đêm ngày lễ")) == []


def test_nam_khong_co_trong_tai_lieu():
    assert missing_years("Mức lương tối thiểu vùng I năm 2028 là bao nhiêu?", TABLE + " năm 2026 năm 2027") == ["2028"]


def test_ma_doan_tran_trong_bang_thanh_the_nguon():
    assert bracket_chunk_ids("| 4.140.000 | src_5f5b_c0003 |") == "| 4.140.000 | [src_5f5b_c0003] |"
    assert bracket_chunk_ids("đã có [src_aa_c0001]") == "đã có [src_aa_c0001]"


def test_bieu_thuc_thieu_ngoac_dong_van_tinh():
    assert "865.384,62" in apply_calc("a [[= (10 * 150% * (12000000 / (26 * 8)) ]] đồng")


def test_cau_tinh_toan_duoc_gan_nguon():
    c = [SourceChunk("x_c1", "x", "C01_Bo_luat_2019.pdf", D98, 1)]
    s = "Theo Điều 98 Bộ luật Lao động 2019, tiền lương giờ là 9.360.000 ÷ (26 × 8) = 45.000 đồng/giờ."
    assert calc_match(s, c, {"9.360.000", "26", "8", "2019", "4", "45000"}) == "x_c1"
    assert calc_match("Mức phạt là 50.000.000 đồng theo Điều 98.", c, {"9.360.000"}) is None


def test_cau_hoi_chenh_lech_can_tinh():
    assert is_calc_question("Mức lương vùng III năm 2027 theo Nghị định 399/2026/NĐ-CP tăng bao nhiêu đồng so với năm 2026?")
    assert not is_calc_question("Mức lương tối thiểu vùng I năm 2028 là bao nhiêu?")
    assert is_calc_question(Q19)


def test_khuon_pal_inputs_results():
    good = '{"inputs": ["a = 2", "b = 3"], "results": ["c = a * b"]}'
    assert _pal_code(good) == "a = 2\nb = 3\nc = a * b" and _pal_computes(good)
    assert not _pal_computes('{"inputs": ["a = 2"], "results": ["b = 3"]}')
    assert _pal_code('{"code": "x = 1"}') == "x = 1"


def _chunks(source_id: str, name: str, text: str, n: int = 2) -> list[SourceChunk]:
    return [SourceChunk(f"{source_id}_c{i}", source_id, name, text, i) for i in range(n)]


def test_kho_tron_ngon_ngu_nhan_ra_tai_lieu_tieng_anh():
    en = _chunks("src_en", "C10_Lewis_2020_Retrieval-Augmented_Generation.pdf", "We combine a pre-trained retriever with a seq2seq generator.")
    vi = _chunks("src_vi", "C01_Bo_luat_Lao_dong_2019.pdf", "Người lao động được trả lương làm thêm giờ ít nhất bằng 150% vào ngày thường.")
    assert corpus_languages(en + vi) == {"en", "vi"}  # thứ tự đoạn không quan trọng
    assert names_other_language_doc("Trong bài báo RAG của Lewis (2020), bộ truy xuất là gì?", en + vi, "vi")
    assert not names_other_language_doc("Lương làm thêm giờ ngày thường?", en + vi, "vi")
    assert "retriever" in build_product_bilingual_query("bộ truy xuất và bộ sinh văn bản là mô hình nào?", target_lang="en")


def test_clean_bo_cau_dem_va_khuon_mau_sot():
    from app.core.answer_checks import clean
    assert clean("Thử việc tối đa **60 ngày** [src_ec16_c0033]. Điều này được quy định rõ trong văn bản:.") == "Thử việc tối đa **60 ngày** [src_ec16_c0033]."
    assert clean("- Nữ: 60 tuổi [src_ec16_c0210]\n\n[chunk_id] =\n\nNguồn: [src_ec16_c0210]") == "- Nữ: 60 tuổi [src_ec16_c0210]\n\nNguồn: [src_ec16_c0210]"
    assert clean("Modular RAG [src_486e_c0087]. This categorization is explicitly detailed in their conclusion section (Source:.") == "Modular RAG [src_486e_c0087]."
    assert clean("Điều này được quy định tại Điều 25 khoản 2.") == "Điều này được quy định tại Điều 25 khoản 2."


def test_dong_chi_liet_ke_nguon_bi_bo_khi_ghi_nguon():
    from app.research.attribution import rebuild, split_answer
    body = ("Mức lương là 4.450.000 đồng [src_22cd_c0003].\n\n"
            "**Lưu ý**: Số liệu được cập nhật từ các nguồn chính thức: [src_22cd_c0003], [src_5f5b_c0003]")
    rows = split_answer(body)
    assert not any(p.check for p in rows[-1])  # không đem đi đối chiếu, không thành "Chưa thấy nguồn"
    assert "chính thức" not in rebuild(rows)


def test_dong_nguon_in_nghieng_va_dong_chi_con_dau_phay():
    from app.core.answer_checks import clean
    from app.research.attribution import _REF_LIST_TAIL
    assert _REF_LIST_TAIL.search("*Chú thích: Số liệu được xác thực từ các nguồn: [src_ec16_c0050], [src_ec16_c0063]*")
    assert clean("Báo trước 45 ngày [src_ec16_c0050].\n\n*Chú thích: Số liệu được xác thực từ các nguồn:,,,*\n\nNguồn: [src_ec16_c0050]") \
        == "Báo trước 45 ngày [src_ec16_c0050].\n\n\nNguồn: [src_ec16_c0050]"


def test_pal_du_kien_trong_cau_hoi_khong_duoc_bo_quen():
    from app.research.worker import _pal_unused_inputs
    q = "Người lao động có lương giờ 40.000 đồng làm việc 3 giờ vào ban đêm theo Bộ luật Lao động 2019 thì được trả thêm bao nhiêu?"
    assert _pal_unused_inputs("hourly = 40000\nnight_hours = 3\npay = hourly * 0.3", q) == ["night_hours"]
    assert _pal_unused_inputs("hourly = 40000\nnight_hours = 3\npay = hourly * night_hours * 0.3", q) == []
    assert _pal_unused_inputs("year = 2019\nrate = 0.3\nx = rate * 2", q) == []


def test_hoi_ngay_hieu_luc_khong_di_cong_cu_liet_ke_thay_doi():
    from app.research.version_answer import is_version_compare_question
    assert not is_version_compare_question("So sánh Luật Giao dịch điện tử 2005 và 2023 về ngày có hiệu lực thi hành, và cho biết luật 2023 thay thế luật nào.")
    assert is_version_compare_question("Luật Giao dịch điện tử 2023 thay đổi gì so với luật 2005?")


def test_bo_doan_mo_dau_chep_lai_cau_hoi():
    from app.core.answer_checks import strip_question_echo
    q = "Một người lao động đã làm việc thường xuyên 6 năm, lương bình quân 10.000.000 đồng. Trợ cấp thôi việc là bao nhiêu?"
    assert strip_question_echo(q + "\n\n### Trợ cấp\n- 30.000.000 đồng", q) == "### Trợ cấp\n- 30.000.000 đồng"
    assert strip_question_echo("Trợ cấp là 30.000.000 đồng.\n\nChi tiết", q).startswith("Trợ cấp là")


def test_ten_tac_gia_et_al_chon_dung_tai_lieu():
    from app.retrieval.source_focus import focus_sources
    ch = [SourceChunk("a_c0", "a", "C10_Lewis_2020_Retrieval-Augmented_Generation.pdf", "Retrieval-Augmented Generation for NLP", 0),
          SourceChunk("b_c0", "b", "E01_Gao_2023_RAG_Survey.pdf", "Retrieval-Augmented Generation for LLMs: A Survey", 0),
          SourceChunk("c_c0", "c", "C09_NIST_AI_100-1.pdf", "AI Risk Management Framework", 0)]
    assert focus_sources("What are the two RAG model variants proposed by Lewis et al. (2020)?", ch, None, allow_multi_part=True) == ["a"]


def test_pal_bat_ket_qua_tinh_viet_chu_thuong():
    from app.core.answer_checks import pal_conflicts
    pal = {"12000000", "57692.307692", "865384.62", "692307.69", "115384.62"}
    a = ("- Ngày thường: 12.000.000 ÷ 26 ÷ 8 = 57.692,31 đồng/giờ → 57.692,31 × 10 giờ = 576.923,10 đồng\n"
         "- Ngày nghỉ: 57.692,31 × 2 = 115.384,62 đồng/giờ → 115.384,62 × 6 giờ = 692.307,73 đồng")
    assert pal_conflicts(a, pal) == ["576.923,1"]
    assert pal_conflicts("Tổng = 865.384,62 đồng", pal) == []


def test_mot_nua_la_0_5_va_vo_dam_rong():
    from app.core.answer_checks import clean, numbers
    assert "0.5" in numbers("mỗi năm làm việc được trợ cấp một nửa tháng tiền lương")
    assert clean("- Vùng I là 5.700.000 VND (theo ****).") == "- Vùng I là 5.700.000 VND."


def test_mot_du_kien_kem_don_vi_la_cau_can_tinh():
    assert is_calc_question("Người lao động đã làm việc 12 năm cho cùng một người sử dụng lao động thì được nghỉ hằng năm bao nhiêu ngày?")
    assert not is_calc_question("Theo Bộ luật Lao động 2019, số giờ làm thêm tối đa trong 01 tháng là bao nhiêu?")


def test_tu_noi_bo_evidence_trong_cau_tra_loi_tieng_anh():
    from app.core.answer_checks import clean
    assert clean("As noted in the evidence, tradeoffs exist. The evidence provided does not say.") \
        == "As noted in the documents, tradeoffs exist. The documents provided do not say."


def test_cong_thuc_latex_va_he_so_thap_phan():
    from app.core.answer_checks import clean
    from app.research.attribution import _numbers
    assert clean(r"$ 12.000.000 \div 26 \div 8 \times 10 \times 1.5 = 865.384,62 $ đồng") == "12.000.000 ÷ 26 ÷ 8 × 10 × 1.5 = 865.384,62 đồng"
    assert clean(r"$$ \frac{390.000}{5.310.000} \times 100 = 7,34\% $$") == "(390.000) ÷ (5.310.000) × 100 = 7,34%"
    assert clean("Giá $5 và $10.") == "Giá $5 và $10."
    assert {"1.5", "2"} <= _numbers("ít nhất bằng 150%; ít nhất bằng 200%", True) and "2" in _numbers("2.0x")


def test_hoi_nhanh_tach_hai_y_noi_bang_dau_hoi():
    from app.research.pipeline import _extract_quick_aspects
    q = ("Theo Bộ luật Lao động 2019, người lao động muốn đơn phương nghỉ việc phải báo trước ít nhất bao nhiêu ngày? "
         "Nếu đã làm việc đủ 6 năm thì được trợ cấp thôi việc bao nhiêu tháng tiền lương?")
    assert len(_extract_quick_aspects(q)) == 3
    assert _extract_quick_aspects("Thử việc tối đa bao nhiêu ngày?") == ["Thử việc tối đa bao nhiêu ngày?"]


def test_ghi_nguon_hieu_mot_nua_la_0_5():
    from app.research.attribution import _numbers
    assert "0.5" in _numbers("mỗi năm làm việc được trợ cấp một nửa tháng tiền lương")


def test_dieu_cham_khoan_viet_lai_theo_van_ban():
    from app.core.answer_checks import clean
    assert clean("Có hiệu lực từ 01/7/2024 (Điều 52.1).") == "Có hiệu lực từ 01/7/2024 (Điều 52 khoản 1)."


def test_ty_le_phan_tram_trong_cau_tra_loi_khong_doi_he_so():
    from app.research.attribution import _numbers
    assert "0.073446" not in _numbers("tăng 7,3446%")


def test_nhan_100_de_ra_phan_tram_khong_bi_gan_co():
    from app.core.answer_checks import unsupported_numbers
    assert unsupported_numbers("Tăng 7,3446% (tính từ (390.000 / 5.310.000) * 100)", "5.310.000 5.700.000", {"390000", "7.3446"}) == []


def test_cau_dem_tu_khang_dinh_da_kiem_chung():
    from app.core.answer_checks import clean
    assert clean("*Chú thích: Các thông tin trên được xác nhận từ văn bản pháp lý và nguồn tham khảo đã kiểm tra. Không có dữ liệu về X.*") \
        == "*Chú thích: Không có dữ liệu về X.*"
    assert clean("Số liệu được xác nhận từ Điều 3 là 5.310.000 đồng.") == "Số liệu được xác nhận từ Điều 3 là 5.310.000 đồng."


def test_vo_trich_dan_cut_va_cho_giu_cho():
    from app.core.answer_checks import clean
    assert clean("Mức A [src_a_c0001]. [Trích dẫn từ") == "Mức A [src_a_c0001]."
    assert clean("- Quản trị: [Mô tả chi tiết từ Tài liệu]") == "- Quản trị:"


def test_cong_thuc_khong_co_dau_bang_van_duoc_ghep_nguon():
    ch = [SourceChunk("src_ec16_c0063", "src_ec16", "C01.pdf", "Điều 46. mỗi năm làm việc được trợ cấp một nửa tháng tiền lương", 63)]
    assert calc_match("Số tháng trợ cấp: 3 tháng tiền lương (tính theo công thức: 6 năm × 0.5 tháng tiền lương/năm)", ch, {"2019"}) == "src_ec16_c0063"
    assert calc_match("Lương tối thiểu là 5.310.000 đồng", ch, set()) is None


def test_ghim_dong_bang_cua_van_ban_dung_nam_hoi():
    from app.research.pipeline import _pin_year_table_rows
    t26 = SourceChunk("b_c3", "b", "C06_Nghi_dinh_293-2025_Luong_toi_thieu_vung_2026.pdf", "Vùng I 5.310.000 25.500\nVùng II 4.730.000 22.700", 3)
    t24 = SourceChunk("a_c4", "a", "C05_Nghi_dinh_74-2024_Luong_toi_thieu_vung.pdf", "Vùng I 4.960.000 23.800", 4)
    other = SourceChunk("c_c1", "c", "C01_Bo_luat_Lao_dong_2019.pdf", "Điều 98. Tiền lương làm thêm giờ", 1)
    tr: dict = {}
    out = _pin_year_table_rows("Lương 12 triệu có thấp hơn lương tối thiểu vùng I năm 2026 không?", [other], [other, t24, t26], tr)
    assert [c.chunk_id for c in out] == ["c_c1", "b_c3"] and tr["source_coverage_pinned"] == ["b_c3"]
    assert _pin_year_table_rows("Lương tối thiểu vùng I?", [other], [other, t24, t26], {}) == [other]


def test_tong_hai_ket_qua_may_tinh_khong_bi_gan_co():
    from app.core.answer_checks import pal_conflicts
    pal = {"57692.307692", "865384.62", "692307.69"}
    assert pal_conflicts("Tổng là 865.384,62 + 692.307,69 = 1.557.692,31 đồng.", pal) == []


def test_bo_dong_luu_y_tu_khang_dinh_da_xac_thuc():
    from app.core.answer_checks import clean
    a = "Lương tối thiểu vùng I là 5.310.000 đồng.\n\n**Lưu ý**: Các con số và thông tin được trích dẫn từ tài liệu đã được xác thực. Các câu hỏi khác không được đưa vào.\n"
    out = clean(a)
    assert "5.310.000" in out and "Lưu ý" not in out
    assert "Lưu ý: mức này áp dụng từ 01/01/2026" in clean("Lưu ý: mức này áp dụng từ 01/01/2026.")


def test_bo_sung_noi_dung_khoan_duoc_dan_chieu():
    from app.core.answer_checks import expand_cross_refs
    ch = SourceChunk("s_c136", "s", "C01.pdf", "Điều 107. Làm thêm giờ\n2. b) không quá 40 giờ trong 01 tháng;\nc) không quá 200 giờ trong 01 năm, trừ trường hợp quy định tại khoản\n3 Điều này.\n3. Người sử dụng lao động được sử dụng người lao động làm thêm không quá 300 giờ trong 01 năm trong một số\nngành, nghề sau đây:\na) Sản xuất", 136)
    a = "- Trong một năm: không quá 200 giờ (trừ trường hợp quy định tại khoản 3 Điều 107) [s_c136].\n- Khác."
    out = expand_cross_refs(a, [ch])
    assert "300 giờ" in out and "[s_c136]" in out.split("\n")[1] and out.endswith("- Khác.")
    assert expand_cross_refs(out, [ch]).count("300 giờ") == 1


def test_nhan_dien_doan_tieng_viet():
    from app.research.attribution import _is_vi
    assert _is_vi("Người sử dụng lao động được sử dụng người lao động làm thêm không quá 300 giờ")
    assert not _is_vi("The AI RMF Core is composed of four functions: GOVERN, MAP, MEASURE, and MANAGE.")


def test_bo_sung_khoan_ngoai_le_khi_cau_tra_loi_bo_dan_chieu():
    from app.core.answer_checks import expand_cross_refs
    ch = SourceChunk("s_c136", "s", "C01.pdf", "Điều 107. Làm thêm giờ\n2. b) không quá 40 giờ trong 01 tháng;\nc) không quá 200 giờ trong 01 năm, trừ trường hợp quy định tại khoản\n3 Điều này.\n3. Người sử dụng lao động được sử dụng người lao động làm thêm không quá 300 giờ trong 01 năm trong một số\nngành, nghề sau đây:\na) Sản xuất", 136)
    out = expand_cross_refs("- Trong 1 tháng: không quá 40 giờ\n- Trong 1 năm: không quá 200 giờ [s_c136]\n\nKết.", [ch])
    lines = out.split("\n")
    assert "300 giờ" in lines[2] and lines[1].endswith("200 giờ [s_c136]") and out.count("Khoản 3") == 1


def test_nhiem_vu_tieng_anh_co_ten_van_ban_viet_van_them_cau_hoi_goc():
    from types import SimpleNamespace
    from app.research.pipeline import _task_subqueries
    q = "Theo Thông tư 08/2021/TT-BGDĐT, sinh viên năm thứ hai có điểm trung bình tích lũy 1,3 có bị cảnh báo học tập không?"
    t = SimpleNamespace(task_id="t1", goal="Determine whether second-year students with GPA 1.3 under Thông tư 08/2021/TT-BGDĐT are subject to academic warning",
                        evidence_needs=["Thông tư 08/2021/TT-BGDĐT academic warning thresholds"])
    assert _task_subqueries(t, q, 1)[0] == q


def test_bo_nhan_chunk_id_giua_cau():
    from app.core.answer_checks import clean
    for a in ("Theo Điều 25 Bộ luật Lao động 2019 (chunk_id: [src_ec161f4bf42c8627_c0033]), thời gian là 06 ngày.",
              "Theo Điều 25 Bộ luật Lao động 2019 (chunk_id: ), thời gian là 06 ngày."):
        assert clean(a) == "Theo Điều 25 Bộ luật Lao động 2019, thời gian là 06 ngày."


def test_so_sanh_so_bang_may():
    from app.core.answer_checks import comparison_hint
    h = comparison_hint("Sinh viên năm thứ hai có điểm 1,3 theo Thông tư 08/2021/TT-BGDĐT có bị cảnh báo không?", "dưới 1,2 năm thứ nhất, dưới 1,4 năm thứ hai")
    assert "1,3 NHỎ HƠN 1,4 → THỎA điều kiện «dưới 1,4»" in h and "1,3 LỚN HƠN 1,2 → KHÔNG THỎA" in h and "2021" not in h
    assert comparison_hint("Điều 107 quy định gì?", "không quá 40 giờ") == ""
    assert "12.000.000 LỚN HƠN 5.310.000" in comparison_hint("Lương 12.000.000 đồng có thấp hơn mức tối thiểu?", "không thấp hơn 5.310.000 đồng")


def test_tra_lai_don_vi_ngay_lam_viec():
    from app.core.answer_checks import restore_units
    ch = [SourceChunk("s_c33", "s", "C01.pdf", "c) Không quá 30 ngày đối với chức danh...\nd) Không quá 06 ngày làm việc đối với công việc khác.", 33)]
    assert restore_units("Công việc khác: **06 ngày** [s_c33]; trung cấp: 30 ngày.", ch) == "Công việc khác: **06 ngày làm việc** [s_c33]; trung cấp: 30 ngày."


def test_nhiem_vu_tieng_anh_co_chu_theo_van_la_tieng_anh():
    from types import SimpleNamespace
    from app.research.pipeline import _task_subqueries
    q = "Theo Thông tư 08/2021/TT-BGDĐT, sinh viên năm thứ hai có điểm trung bình tích lũy 1,3 có bị cảnh báo học tập không?"
    t = SimpleNamespace(task_id="T1", goal="Determine if Theo Thông tư 08/2021/TT-BGDĐT requires academic warning for second-year students with grade 1.3; Nghĩa vụ: x",
                        evidence_needs=["Thông tư 08/2021/TT-BGDĐT academic warning thresholds"])
    assert _task_subqueries(t, q, 1)[0] == q


def test_pal_bo_phieu_lay_da_so():
    import asyncio
    from unittest.mock import patch
    from app.research import worker
    blk = lambda v: (f"[KẾT QUẢ]\n- total = a * b = {v} (raw: {v})\n- rate = 2 (raw: 2.0)", {str(v)})
    for seq, want in (([30000000.0, 30000000.0], 30000000.0), ([30000000.0, 833333.33, 30000000.0], 30000000.0),
                      ([833333.33, 30000000.0, 30000000.0], 30000000.0), ([1.0, 2.0, 3.0], 1.0)):
        it = iter(seq)
        async def fake(*a, **k):
            return blk(next(it))
        with patch.object(worker, "_run_pal_verification", fake):
            got = asyncio.run(worker.run_pal_voted(None, "g", "q", "e", None))
        assert worker._pal_final(got) == want


def test_phat_hien_ket_luan_mau_thuan_dieu_kien():
    from app.core.answer_checks import condition_conflicts
    q = "Sinh viên năm thứ hai có điểm trung bình tích lũy 1,3 có bị cảnh báo học tập không?"
    ev = "c) dưới 1,2 đối với năm thứ nhất, dưới 1,4 đối với năm thứ hai"
    assert condition_conflicts("Vì 1,3 < 1,4 nên sinh viên không bị cảnh báo.", q, ev) == ["1,3 THỎA điều kiện «dưới 1,4»"]
    assert condition_conflicts("Vì 1,3 dưới 1,4 nên sinh viên bị cảnh báo học tập.", q, ev) == []


def test_khong_chia_luong_binh_quan_cho_so_thang():
    from app.research.worker import _fix_avg_division
    q = "làm việc 6 năm, tiền lương bình quân 6 tháng liền kề trước khi thôi việc là 10.000.000 đồng"
    code = "work_years = 6\navg_salary_6_months = 10000000\nmonthly_avg = avg_salary_6_months / 6\npay = work_years * monthly_avg * 0.5"
    assert "avg_salary_6_months / 6" not in _fix_avg_division(code, q) and "work_years = 6" in _fix_avg_division(code, q)
    assert _fix_avg_division("hourly = salary / 26 / 8", "lương 12.000.000 đồng/tháng") == "hourly = salary / 26 / 8"


def test_dong_ket_qua_chinh_cua_pal():
    from app.research.worker import pal_main_line
    blk = ("- salary = 12.000.000 (raw: 12000000.0)\n- hourly = salary / 26 / 8 = 57.692,31 (raw: 57692.307692)\n"
           "- total = hourly * 10 * 1.5 + hourly * 6 * 2 = 1.557.692,31 (raw: 1557692.307692)\n- weekend_ot_rate = 2 (raw: 2.0)")
    v, line = pal_main_line(blk, "lương 12.000.000 đồng, 10 giờ ngày thường, 6 giờ ngày nghỉ")
    assert v == 1557692.31 and line.startswith("total = ")


def test_ghim_bang_bo_nam_trong_so_hieu():
    from app.research.pipeline import _pin_year_table_rows
    t27 = SourceChunk("c_c3", "c", "C07_Nghi_dinh_399-2026-ND-CP_Luong_toi_thieu_vung_2027.pdf", "Vùng I 5.700.000 27.400", 3)
    t26 = SourceChunk("b_c3", "b", "C06_Nghi_dinh_293-2025-ND-CP_Luong_toi_thieu_vung_2026.pdf", "Vùng I 5.310.000 25.500", 3)
    other = SourceChunk("x_c1", "x", "C01.pdf", "Điều 98", 1)
    out = _pin_year_table_rows("lương tối thiểu vùng I năm 2026", [other], [other, t27, t26], {})
    assert [c.chunk_id for c in out] == ["x_c1", "b_c3"]


def test_sua_nam_cua_so_hieu_van_ban():
    from app.core.answer_checks import fix_doc_numbers
    src = "C06_Nghi_dinh_293-2025-ND-CP_Luong_toi_thieu_vung_2026.pdf\nNghị định số 293/2025/NĐ-CP; thay thế Nghị định 74/2024/NĐ-CP"
    assert fix_doc_numbers("theo Điều 3 của Nghị định 293/2023.", src) == "theo Điều 3 của Nghị định 293/2025."
    assert fix_doc_numbers("Nghị định 74/2024 và 293/2025", src) == "Nghị định 74/2024 và 293/2025"
    assert fix_doc_numbers("tỷ lệ 12/2023", src) == "tỷ lệ 12/2023"


def test_bo_dong_nhan_chi_co_ma_doan():
    from app.core.answer_checks import clean
    out = clean("Thử việc tối đa **06 ngày làm việc**.\n\n[Chứng minh: src_ec161f4bf42c8627_c0033]\n")
    assert "src_" not in out and "06 ngày làm việc" in out


def test_bo_nhan_chunk_id_tu_danh_so():
    from app.core.answer_checks import clean
    out = clean("- Mức lương tối thiểu: 5.310.000 VND/tháng (theo bảng giá [chunk_id: 0])\n")
    assert "chunk_id" not in out and "5.310.000" in out


def test_pal_khong_chay_cho_bang_tra_nhieu_nghi_dinh():
    from app.research.worker import _needs_pal_verification
    q = "Lập bảng so sánh mức lương tối thiểu tháng của vùng I và vùng IV theo ba Nghị định 74/2024/NĐ-CP, 293/2025/NĐ-CP và 399/2026/NĐ-CP."
    assert not _needs_pal_verification(q, q)
    q2 = "Mức lương tối thiểu tháng vùng I theo Nghị định 399/2026/NĐ-CP tăng bao nhiêu đồng so với Nghị định 293/2025/NĐ-CP?"
    assert _needs_pal_verification(q2, q2)
    q3 = "Lương 12.000.000 đồng, làm thêm 10 giờ ngày thường thì tiền lương làm thêm là bao nhiêu?"
    assert _needs_pal_verification(q3, q3)


def test_phat_hien_cau_tra_loi_bo_qua_ket_qua_pal():
    from app.research.vanilla import _pal_missing
    blk = "- years = 6 (raw: 6.0)\n- notice_days = 45 (raw: 45.0)\n- benefit = years * 0.5 = 3 (raw: 3.0)"
    q = "đủ 6 năm thì được trợ cấp thôi việc bao nhiêu tháng tiền lương?"
    assert _pal_missing("báo trước 45 ngày; không được trợ cấp thôi việc", blk, q).startswith("benefit")
    assert _pal_missing("báo trước 45 ngày; trợ cấp 3 tháng tiền lương", blk, q) == ""
    assert _pal_missing("bất kỳ", "", q) == ""


def test_goi_y_muc_theo_truong_hop():
    from app.core.answer_checks import case_value_hint
    ev = ("1. Không quá 180 ngày đối với công việc của người quản lý doanh nghiệp;\n3. Không quá 30 ngày đối với công việc có chức danh "
          "nghề nghiệp cần trình độ trung cấp;\n4. Không quá 06 ngày làm việc đối với công việc \nkhác.")
    q = "thời gian thử việc tối đa đối với người quản lý doanh nghiệp, đối với công việc cần trình độ cao đẳng trở lên và đối với công việc khác là bao lâu?"
    h = case_value_hint(q, ev)
    assert "«công việc khác» → Không quá 06 ngày làm việc" in h and "30 ngày" not in h


def test_ket_qua_cuoi_tung_y_cua_pal():
    from app.research.worker import pal_final_results
    from app.research.vanilla import _pal_missing
    blk = ("- notice = min_days = 45 (raw: 45.0)\n- hourly = salary / 26 / 8 = 57.692,31 (raw: 57692.31)\n"
           "- total = hourly * 10 * 1.5 = 865.384,62 (raw: 865384.62)\n- benefit = years * 0.5 = 3 (raw: 3.0)")
    assert [v for v, _ in pal_final_results(blk, "đủ 6 năm")] == [45.0, 865384.62, 3.0]
    assert _pal_missing("báo trước 45 ngày, làm thêm 865.384,62 đồng; không được trợ cấp", blk, "đủ 6 năm").startswith("benefit")


def test_bo_phieu_pal_chon_lan_tinh_du_y(monkeypatch):
    import asyncio
    import app.research.worker as w
    blocks = iter([("- notice = d = 45 (raw: 45.0)", {"45"}), ("- notice = d = 45 (raw: 45.0)\n- benefit = y * 0.5 = 3 (raw: 3.0)", {"45", "3"})])
    async def fake(*a, **k):
        return next(blocks)
    monkeypatch.setattr(w, "_run_pal_verification", fake)
    out = asyncio.run(w.run_pal_voted(object(), "q", "đủ 6 năm", "ev", None))
    assert "benefit" in out[0]


def test_thay_so_lech_lam_tron_bang_so_may_tinh():
    from app.core.answer_checks import snap_to_computed
    assert snap_to_computed("Tổng: **1.557.692,32** VND", {"1557692.31", "6"}) == "Tổng: **1.557.692,31** VND"
    assert snap_to_computed("Tổng: 1.557.700,00 VND", {"1557692.31"}) == "Tổng: 1.557.700,00 VND"


def test_pal_tinh_them_khi_thieu_y(monkeypatch):
    import asyncio
    import app.research.worker as w
    one = ("- notice = d = 45 (raw: 45.0)", {"45"})
    both = ("- notice = d = 45 (raw: 45.0)\n- benefit = y * 0.5 = 3 (raw: 3.0)", {"45", "3"})
    blocks = iter([one, one, both])
    async def fake(*a, **k):
        return next(blocks)
    monkeypatch.setattr(w, "_run_pal_verification", fake)
    out = asyncio.run(w.run_pal_voted(object(), "q", "báo trước bao nhiêu ngày? đủ 6 năm được bao nhiêu tháng?", "ev", None))
    assert "benefit" in out[0]


def test_cau_tra_loi_chi_co_so_bi_coi_la_hong():
    import re
    q = "Một giảng viên hợp đồng ở vùng I có lương 12.000.000 đồng/tháng, tháng này có 26 ngày làm việc, 8 giờ/ngày, làm thêm 10 giờ ngày thường. Tiền lương làm thêm giờ là bao nhiêu?"
    a = "1.557.692,31 [src_ab_c0001]"
    assert len(re.findall(r"[^\W\d_]{2,}", re.sub(r"src_[0-9a-f]+_c\d+", "", a))) < 5 and len(q.split()) >= 20


def test_tong_hop_khong_lam_roi_so_tien_tu_tai_lieu():
    from app.research.synthesizer import _dropped_verified_numbers
    from app.core.types import TaskResult
    r1 = TaskResult(task_id="T1", domain="hr", status="COMPLETE", answer="Lương tối thiểu vùng I là 12.000.000.", evidence_ids=[], citations=[])
    r2 = TaskResult(task_id="T2", domain="hr", status="COMPLETE", answer="Không thấp hơn lương tối thiểu vùng I (5.310.000 VND).", evidence_ids=[], citations=[])
    out = _dropped_verified_numbers("Lương tối thiểu vùng I năm 2026 là 12.000.000 VND/tháng.", [r1, r2], "Vùng I 5.310.000 25.500")
    assert out == ["5310000"]


def test_sua_so_hieu_luat_lech_nam():
    from app.core.answer_checks import fix_law_numbers
    src = "Luật Giao dịch điện tử số 20/2023/QH15 ... thay thế Luật Giao dịch điện tử số 51/2005/QH11"
    a = "Luật Giao dịch điện tử 2023 (số 51/2005/QH15) có hiệu lực từ ngày 01 tháng 7 năm 2024."
    assert fix_law_numbers(a, src) == "Luật Giao dịch điện tử 2023 (số 20/2023/QH15) có hiệu lực từ ngày 01 tháng 7 năm 2024."
    ok = "Luật Giao dịch điện tử 2005 (số 51/2005/QH11)"
    assert fix_law_numbers(ok, src) == ok


def test_bo_ma_doan_rut_gon():
    from app.core.answer_checks import clean
    out = clean("Tài liệu chỉ nêu trách nhiệm của người sử dụng lao động (đoạn c0209), nhưng không quy định mức phạt.")
    assert "c0209" not in out and "người sử dụng lao động, nhưng" in out


def test_sua_so_hieu_nghi_dinh_theo_so_tien():
    from app.core.answer_checks import fix_doc_by_value
    ch = [SourceChunk("b_c3", "b", "C06_Nghi_dinh_293-2025-ND-CP_Luong_toi_thieu_vung_2026.pdf", "thay thế Nghị định 74/2024/NĐ-CP. Vùng I 5.310.000 25.500", 3),
          SourceChunk("a_c3", "a", "C05_Nghi_dinh_74-2024-ND-CP_Luong_toi_thieu_vung.pdf", "Vùng I 4.960.000 23.800", 3)]
    a = "Tổng: 1.557.692,31 VND\n\nMức lương tối thiểu vùng I theo Nghị định 74/2024/NĐ-CP là 5.310.000 VND/tháng. Do đó thỏa."
    assert fix_doc_by_value(a, ch) == a.replace("74/2024", "293/2025")
    ok = "Theo Nghị định 74/2024/NĐ-CP, vùng I là 4.960.000 đồng."
    assert fix_doc_by_value(ok, ch) == ok


def test_bo_dong_nhan_nguon_rong():
    from app.core.answer_checks import clean
    out = clean("Kết quả 5.310.000.\n\n**Các nguồn tham khảo**:,,\n**Citation IDs**:,\n")
    assert "tham khảo" not in out and "Citation" not in out and "5.310.000" in out


def test_bo_latex_tran():
    from app.core.answer_checks import clean
    out = clean(r"- Đơn giá: \frac{12.000.000}{26 ngày} × 1.5 = 86.538,46\n**Tổng**: $865.384,62 + 692.307,69 = 1.557.692,31$ VND")
    assert r"\frac" not in out and "$" not in out and "(12.000.000) ÷ (26 ngày)" in out and "1.557.692,31 VND" in out


def test_ket_qua_tu_don_gia_may_tinh_khong_bi_coi_la_lech():
    from app.core.answer_checks import pal_conflicts
    known = {"86538.46", "115384.62", "1557692.31"}
    assert pal_conflicts("- Tổng tiền: 86.538,46 × 10 = 865.384,60 VND", known) == []
    assert pal_conflicts("- Tổng tiền: 12.000.000 × 10 = 120.000.000 VND", known) == ["120.000.000"]
