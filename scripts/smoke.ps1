# CI용: Windows PowerShell에서 전체 흐름을 실제로 실행한다. 임시 작업공간만 쓴다.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $root ".venv\Scripts\python.exe"
$ws = Join-Path $env:TEMP "episteme 스모크 작업공간"
if (Test-Path $ws) { Remove-Item -Recurse -Force $ws }
function Run { & $py -m episteme @args; if ($LASTEXITCODE) { throw "실패: $args" } }
Set-Location $root
Run init --path $ws --no-remember
$env:EPISTEME_WORKSPACE = $ws
Get-ChildItem "$root\tests\fixtures\*.json" | Sort-Object Name | ForEach-Object { Run import $_.FullName --yes }
Run validate
Run context "인덱스"
Run review
Run export textbook --domain data-systems
if (-not (Get-ChildItem "$ws\exports\*.pdf")) { throw "PDF가 만들어지지 않음" }
Run backup
Run publish --dry-run
$p = Start-Process powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$root\start.ps1`"", '-Port', '8791', '-NoBrowser' -PassThru -WindowStyle Hidden
try {
    $ok = $false
    foreach ($i in 1..30) { Start-Sleep -Milliseconds 700; try { $r = Invoke-WebRequest "http://127.0.0.1:8791/" -UseBasicParsing; if ($r.StatusCode -eq 200 -and $r.Content -match "EPISTEME") { $ok = $true; break } } catch { } }
    if (-not $ok) { throw "관리 화면이 열리지 않음" }
} finally { taskkill /PID $p.Id /T /F | Out-Null }
Write-Host "Windows 확인 완료"
