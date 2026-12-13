# Cài đầy đủ OrchestrIQ Studio trên máy mới

Nhánh: `codex/ban-chay-day-du-2026-12-13`. Hướng dẫn Windows, cập nhật 13/12/2026. Không cần sao chép `.venv`, `node_modules`, `.runtime`, dữ liệu hay cấu hình Codex từ máy tác giả.

## 1. Phần mềm tiên quyết

| Thành phần | Chuẩn bị |
|---|---|
| Git | Git for Windows |
| Python | 3.12, máy tác giả dùng 3.12.10; bật Add to PATH |
| Node.js | 22, máy tác giả dùng 22.23.5; có npm, cần cho cả bộ test |
| Docker Desktop | WSL2, Linux containers; đợi engine sẵn sàng |
| Ollama | Cài trên máy, dịch vụ tại `127.0.0.1:11434` |
| Tesseract OCR | Bản Windows, cài dữ liệu ngôn ngữ `vie` và `eng` |
| LibreOffice | Vị trí cài mặc định; dùng xem Word/Excel dạng trang |
| VS Code | Tùy chọn, dùng task Ctrl+Shift+B |

Nguồn cài: [Git](https://git-scm.com/downloads/win), [Python](https://www.python.org/downloads/), [Node.js](https://nodejs.org/), [Docker](https://www.docker.com/products/docker-desktop/), [Ollama](https://ollama.com/download), [Tesseract Windows](https://github.com/UB-Mannheim/tesseract/wiki), [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/).

Mở lại terminal sau khi cài. Kiểm tra `python --version`, `node --version`, `docker version`, `ollama --version`. Python phải là 3.12. Khuyến nghị RAM từ 16 GB và GPU tương thích cho LLM; tốc độ phụ thuộc phần cứng, số người dùng và tài liệu. Chừa dung lượng cho Docker, PyTorch và các mô hình.

## 2. Lấy mã và cài thư viện

```powershell
git clone --branch codex/ban-chay-day-du-2026-12-13 --single-branch https://github.com/an67hjiiiii/gitnhap123.git
cd gitnhap123
powershell -ExecutionPolicy Bypass -File scripts/dev/setup.ps1
powershell -ExecutionPolicy Bypass -File scripts/dev/setup-ocr.ps1
```

Lệnh đầu tạo Python venv, cài backend/frontend, mở PostgreSQL, chạy Alembic và tải `qwen3:4b`, `nomic-embed-text`. Lệnh thứ hai cài PyTorch CPU/VietOCR và tải trọng số có kiểm SHA-256. GPU cho Ollama do Ollama quản lý, không phụ thuộc PyTorch CPU này.

Dùng bộ cài `scripts/dev/`; bản nhánh khởi tạo CSDL mới bằng migration, không khôi phục dữ liệu demo.

## 3. Kiểm tra OCR và xem tài liệu

```powershell
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --list-langs
Test-Path 'C:\Program Files\LibreOffice\program\soffice.exe'
backend/.venv/Scripts/python.exe -c "import cv2, torch, vietocr; print('Thư viện OCR sẵn sàng')"
```

Danh sách Tesseract phải có `vie` và `eng`. Nếu cài ngoài vị trí mặc định, đặt biến `TESSERACT_CMD` thành đường dẫn đầy đủ trước khi chạy backend. Với LibreOffice ngoài vị trí mặc định, thêm thư mục có `soffice.exe` vào PATH.

OCR mặc định là Tesseract, giống Dockerfile. Muốn chọn VietOCR, đặt biến môi trường `OCR_ENGINE=vietocr` khi chạy backend. Model được tải ở bước cài, không tải lại trong từng yêu cầu. Văn bản quét chất lượng thấp vẫn cần người dùng kiểm tra lại.

## 4. Chạy và tạo tài khoản

Mở thư mục bằng VS Code, nhấn **Ctrl+Shift+B**, chờ backend báo `Application startup complete`, mở **http://127.0.0.1:5173**. Hoặc mở ba terminal tại thư mục gốc, mỗi terminal chạy một lệnh:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev/start-ollama.ps1
powershell -ExecutionPolicy Bypass -File scripts/dev/start-backend.ps1
powershell -ExecutionPolicy Bypass -File scripts/dev/start-frontend.ps1
```

Cách mở bản build: nhấp `MO_ORCHESTRIQ.cmd`, truy cập http://127.0.0.1:4173/studio. Tắt bằng `TAT_ORCHESTRIQ.cmd`.

Đăng ký tài khoản trên giao diện. Nếu cần quản trị, chạy tại máy sở hữu CSDL rồi đăng xuất/đăng nhập lại:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev/make-admin.ps1 email-cua-ban@example.com
```

Máy mới không có tài khoản, mật khẩu, kho tài liệu hoặc lịch sử máy tác giả. Tự tải tài liệu được phép sử dụng lên kho và thử hỏi có dẫn nguồn. Trang đối chứng **Chưa đo** là đúng khi không mang dữ liệu thực nghiệm.

## 5. Kiểm tra sau cài

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev/smoke-test.ps1
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:11434/api/tags
cd frontend
npm test
npm run build
```

Thử đăng ký/đăng nhập, tải TXT/PDF, hỏi có dẫn nguồn, tải ảnh/PDF scan tiếng Việt và xem Word/Excel. Những bước này mới xác nhận chức năng trên máy nhận; build xanh không thay cho OCR/LLM thật.

Nếu Docker chưa sẵn sàng, mở Docker Desktop rồi thử lại. Script tự tìm cổng PostgreSQL khi 55435 bị Windows giữ chỗ. Không chạy hai backend dùng chung Qdrant. Không dùng `docker compose down -v` vì sẽ xóa dữ liệu volume.

## 6. Chạy toàn bộ bằng Docker

Dockerfile cài LibreOffice, Tesseract tiếng Việt, PyTorch CPU/VietOCR và tải model lúc build; không cần cache `.ocr-wheels` hay model máy tác giả. Cần mạng và đủ dung lượng cho lần build đầu.

Sao chép `docker/server.env.example` thành `docker/.env`, tự đặt `POSTGRES_PASSWORD` bằng chuỗi chữ/số ngẫu nhiên tối thiểu 16 ký tự. Không chia sẻ hoặc commit tệp này. Bật Ollama trên máy và tải đủ hai model trước. Từ thư mục `docker`:

```powershell
docker compose -f docker-compose.server.yml up -d --build
```

Mở http://localhost:8080. Compose gọi Ollama qua `host.docker.internal:11434`. Nếu container không truy cập được, cấu hình Ollama lắng nghe địa chỉ Docker truy cập được và chỉ cho mạng tin cậy truy cập cổng này. Cấu hình tên miền/Tunnel của máy tác giả không được mang sang.

## 7. Giới hạn tái lập

Cài cùng mã, phiên bản Python/Node, mô hình và dịch vụ giúp dựng cùng kiến trúc, không có nghĩa tốc độ/đầu ra giống tuyệt đối. Frontend có `package-lock.json`; một số phụ thuộc Python vẫn theo khoảng phiên bản. Tag Ollama có thể đổi; lưu `ollama list` và digest nếu cần đối chiếu thực nghiệm. Đây chưa phải môi trường nghiên cứu khóa toàn bộ phiên bản.

Nhánh giữ lịch sử Git của nhóm; tài liệu/dữ liệu đã loại khỏi cây tệp hiện hành có thể vẫn tồn tại trong commit cũ. Không dùng lịch sử này làm kênh trao đổi bí mật.
