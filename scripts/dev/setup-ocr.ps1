# Cài VietOCR và tải trọng số đã kiểm SHA; Tesseract/LibreOffice cài riêng.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$py = Join-Path $root 'backend/.venv/Scripts/python.exe'
if (-not (Test-Path $py)) { throw 'Chạy scripts/dev/setup.ps1 trước.' }
$env:PYTHONUTF8 = '1'
& $py -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE -ne 0) { throw 'Cài PyTorch CPU cho OCR thất bại.' }
& $py -m pip install -r (Join-Path $root 'backend/requirements-ocr-vietocr.txt')
if ($LASTEXITCODE -ne 0) { throw 'Cài VietOCR thất bại.' }
& $py (Join-Path $root 'scripts/setup_ocr_models.py')
if ($LASTEXITCODE -ne 0) { throw 'Tải hoặc xác minh trọng số OCR thất bại.' }
Write-Host 'VietOCR đã sẵn sàng. OCR mặc định là Tesseract; đặt OCR_ENGINE=vietocr nếu muốn chọn VietOCR.'
