# Bật PostgreSQL (Docker), cập nhật bảng (Alembic) rồi chạy backend FastAPI ở 127.0.0.1:8000.
# Biến môi trường đặt sẵn ở đây chỉ là mặc định; đặt trước khi chạy (hoặc trong backend/.env) thì giá trị của bạn được dùng.
$ErrorActionPreference = 'Continue'  # lỗi thật được bắt qua $LASTEXITCODE và throw
. "$PSScriptRoot/_common.ps1"
$root = $script:Root
$defaults = [ordered]@{
  APP_STORAGE_BACKEND = 'postgres'; APP_ENV = 'development'
  PROVIDER = 'ollama'; LOCAL_LLM_MODEL = 'qwen3:4b'; IMPLEMENTATION_PROFILE = 'm2'; PRODUCT_CONDITION = 'C'
  MAX_OUTPUT_TOKENS = '700'; TASK_PLAN_MAX_OUTPUT_TOKENS = '1400'
  VECTOR_BACKEND = 'qdrant'; VECTOR_INDEX_BACKEND = 'qdrant'; VECTOR_INDEX_PATH = (Join-Path $root 'data/qdrant/v2')
  SOURCE_FILES_DIR = (Join-Path $root 'data/files')  # tệp gốc để xem trang; không có dòng này thì máy chủ suy ra data/qdrant/files từ chỉ mục v2 và không thấy tệp cũ
  CONTEXT_POLICY = 'adaptive_qwen'; EMBEDDING_BACKEND = 'ollama'; VECTOR_COLLECTION = 'domain_nomic_v2'; EMBEDDING_NOMIC_PREFIX = '1'
  RUN_WALL_TIMEOUT_S = '420'  # laptop nóng bị hạ xung, lượt Điều phối có thể quá 240 giây
}
foreach ($k in $defaults.Keys) { if (-not [Environment]::GetEnvironmentVariable($k)) { Set-Item "env:$k" $defaults[$k] } }

$py = Join-Path $root 'backend/.venv/Scripts/python.exe'
if (-not (Test-Path $py)) { throw 'Chưa cài backend. Chạy task "Cài đặt lần đầu" (hoặc scripts/dev/setup.ps1) trước.' }

$pgPort = Start-ProjectPostgres
if (-not $env:DATABASE_URL) { $env:DATABASE_URL = Get-DefaultDatabaseUrl $pgPort }

if (-not $env:GIT_SHA) { try { $env:GIT_SHA = (& git -C $root rev-parse --short HEAD 2>$null) } catch { } }
Push-Location (Join-Path $root 'backend')
try {
  & $py -m alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Cập nhật bảng (alembic upgrade head) thất bại.' }
  # 14/12: chỉ mục mới (có tiền tố nomic, giống bản tên miền) tìm đúng tài liệu hơn. Máy đã có chỉ mục cũ thì lập lại một lần; bộ cũ ở data/qdrant giữ nguyên.
  $done = Join-Path $root 'data/qdrant/v2/da-lap-chi-muc.txt'
  if ((Test-Path (Join-Path $root 'data/qdrant/meta.json')) -and -not (Test-Path $done) -and $env:VECTOR_INDEX_PATH -eq $defaults.VECTOR_INDEX_PATH) {
    Write-Host 'Lập lại chỉ mục tìm kiếm cho tài liệu đã có, chỉ một lần, có thể mất vài phút...'
    & $py -X utf8 (Join-Path $root 'scripts/dev/reindex_vectors.py')
    if ($LASTEXITCODE -eq 0) { Set-Content -LiteralPath $done -Value (Get-Date -Format s) } else { Write-Warning 'Chưa lập xong chỉ mục (Ollama đã chạy chưa?). Lần bật sau sẽ làm lại.' }
  }
  & $py -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 8
} finally { Pop-Location }
