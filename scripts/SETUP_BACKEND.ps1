$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root/backend"
if (-not (Test-Path .venv/Scripts/python.exe)) {
  python -m venv .venv
  if ($LASTEXITCODE -ne 0) { Pop-Location; throw 'Không tạo được môi trường Python.' }
}
& .venv/Scripts/python.exe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { Pop-Location; throw 'Cài thư viện backend thất bại.' }
Pop-Location

