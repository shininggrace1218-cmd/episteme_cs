# EPISTEME 관리 화면 실행
param([int]$Port = 8765, [switch]$NoBrowser)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Set-Location -LiteralPath $PSScriptRoot
$venv = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venv)) { Write-Host "먼저 setup.cmd 를 실행하세요." -ForegroundColor Red; exit 1 }
$opt = @("--port", "$Port"); if ($NoBrowser) { $opt += "--no-browser" }
& $venv -m episteme admin @opt
exit $LASTEXITCODE
