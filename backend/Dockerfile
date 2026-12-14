# Backend OrchestrIQ Studio cho máy chủ (dùng cùng docker/docker-compose.server.yml).
# Cùng phiên bản Python với máy phát triển (3.12) để kết quả kiểm thử còn đúng.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Word, Excel xem dạng trang (ingestion/office_pdf.py): LibreOffice không giao diện, kèm phông có dấu tiếng Việt và cỡ chữ khớp Calibri, Cambria, Arial.
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer-nogui libreoffice-calc-nogui fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-noto-core && rm -rf /var/lib/apt/lists/*

# OCR ảnh và PDF scan (ingestion/ocr.py gọi chương trình tesseract): kèm gói tiếng Việt. Đợt 10, 20/11.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-vie && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-ocr-vietocr.txt ./
RUN pip install -r requirements.txt \
    && pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install 'https://github.com/pbcquoc/vietocr/archive/ebd1a86d1d26ca65306e97b72779563e76e00dd8.zip'

# Tải khi build để clone sạch không phụ thuộc mô hình/cache trên máy tác giả.
ADD https://github.com/pbcquoc/vietocr/releases/download/v0.3.2/vgg-seq2seq.pth /opt/ocr/vgg_seq2seq.pth
ADD https://raw.githubusercontent.com/pbcquoc/vietocr/ebd1a86d1d26ca65306e97b72779563e76e00dd8/config/base.yml /opt/ocr/base.yml
ADD https://raw.githubusercontent.com/pbcquoc/vietocr/ebd1a86d1d26ca65306e97b72779563e76e00dd8/config/vgg-seq2seq.yml /opt/ocr/vgg-seq2seq.yml
RUN chmod 644 /opt/ocr/*
RUN python -c "import hashlib,pathlib; p=pathlib.Path('/opt/ocr'); assert hashlib.sha256((p/'vgg_seq2seq.pth').read_bytes()).hexdigest()=='0921503a41375a0584268e23ef3d414ea478a8fe8777865c7745d38f2d0bc5db', 'Sai SHA model VietOCR'; assert all((p/n).is_file() for n in ['base.yml','vgg-seq2seq.yml']), 'Thieu cau hinh VietOCR'"
ENV VIETOCR_WEIGHTS=/opt/ocr/vgg_seq2seq.pth OCR_CPU_THREADS=2 OCR_ENGINE=tesseract

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# Mặc định giống scripts/dev/start-backend.ps1; compose ghi đè DATABASE_URL, OLLAMA_BASE_URL, COOKIE_SECURE.
ENV APP_STORAGE_BACKEND=postgres APP_ENV=production PROVIDER=ollama LOCAL_LLM_MODEL=qwen3:4b IMPLEMENTATION_PROFILE=m2 \
    PRODUCT_CONDITION=C MAX_OUTPUT_TOKENS=700 TASK_PLAN_MAX_OUTPUT_TOKENS=1400 VECTOR_BACKEND=qdrant VECTOR_INDEX_BACKEND=qdrant \
    VECTOR_INDEX_PATH=/data/qdrant CONTEXT_POLICY=adaptive_qwen EMBEDDING_BACKEND=ollama VECTOR_COLLECTION=domain_nomic

ARG GIT_SHA=
ENV GIT_SHA=$GIT_SHA

# chạy bằng người dùng thường, không phải root
RUN useradd --create-home --uid 10001 app && mkdir -p /data/qdrant && chown -R app /data /app
USER app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# cập nhật bảng trước rồi mới nhận yêu cầu; một tiến trình vì Qdrant nhúng chỉ cho một tiến trình mở thư mục chỉ mục
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 8 --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}\""]
