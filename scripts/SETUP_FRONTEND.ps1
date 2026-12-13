$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root/frontend"
npm.cmd ci
if ($LASTEXITCODE -ne 0) { Pop-Location; throw 'Cài thư viện frontend thất bại.' }
Pop-Location

