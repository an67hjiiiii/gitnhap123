# OrchestrIQ Studio — CAP1 / C1SE.27

Hệ thống hỏi đáp có truy xuất tài liệu và điều phối tác tử: React, FastAPI, PostgreSQL 16, Qdrant nhúng và Ollama (`qwen3:4b`, `nomic-embed-text`). AI chạy trên máy tự chủ.

**Bắt đầu tại [Hướng dẫn cài đặt đầy đủ](docs/CAI_DAT_MAY_MOI.md).** Hướng dẫn gồm môi trường Python/Node, OCR tiếng Việt, xem Word/Excel, tạo tài khoản và kiểm tra dịch vụ.

```powershell
git clone --branch codex/ban-chay-day-du-2026-12-13 --single-branch https://github.com/an67hjiiiii/gitnhap123.git
cd gitnhap123
powershell -ExecutionPolicy Bypass -File scripts/dev/setup.ps1
powershell -ExecutionPolicy Bypass -File scripts/dev/setup-ocr.ps1
```

Sau khi cài các phần mềm tiên quyết trong hướng dẫn, nhấn **Ctrl+Shift+B** trong VS Code hoặc chạy `MO_ORCHESTRIQ.cmd`.

Bản mã không kèm tài khoản, tài liệu người dùng, CSDL, chỉ mục vector, mô hình, bí mật, tài liệu demo hoặc bộ cấu hình trợ lý lập trình. Mô hình tải từ nguồn chính thức khi cài. Máy mới khởi tạo dữ liệu riêng; trang đối chứng hiện **Chưa đo** khi chưa có kết quả thực nghiệm.

Mã ứng dụng và migration ở `backend/`, giao diện ở `frontend/`, bộ chạy ở `scripts/dev/`, cấu hình container ở `docker/`. Giữ các tệp giấy phép bên thứ ba cùng mã nguồn.
