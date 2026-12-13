# Kiểm tra bản chia sẻ 13/12/2026

- Build TypeScript/Vite đạt; còn cảnh báo chunk lớn và import tĩnh/động.
- Frontend: 102/102 ca đạt. Backend chọn lọc: 399 ca đạt, 1 ca thất bại trong 33 suite chạy process riêng. Ca `test_cong_thuc_khong_co_dau_bang_van_duoc_ghep_nguon` tại `backend/tests/test_workspace_fixes_20261209.py` chưa ghép được nguồn cho câu công thức trợ cấp; chưa sửa logic nghiên cứu trong đợt đóng gói.
- API health/readiness của cụm đang chạy trả 200; kiểm trình duyệt chỉ đọc tại trang chủ/đăng nhập desktop/mobile không có lỗi JavaScript hoặc tràn ngang ở điểm đo. Không thay cho kiểm toàn bộ chức năng đăng nhập, tải tệp, OCR và LLM trên máy nhận.
- `docker build --check` đạt. Chưa build lại toàn bộ image hoặc cài mới toàn stack trên máy trắng sau thay đổi bộ cài. Không cam kết mọi phụ thuộc tải được trên mọi mạng.
- Dữ liệu riêng và kết quả thực nghiệm không đi kèm; trang đối chứng hiện Chưa đo. Xem [hướng dẫn máy mới](CAI_DAT_MAY_MOI.md).
