# EPISTEME 설치: 이 폴더 안의 .venv 에만 설치합니다. 관리자 권한과 시스템 설정 변경이 필요 없습니다.
param([switch]$NoPrompt)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Set-Location -LiteralPath $PSScriptRoot

function Test-Python([string]$Exe, [string[]]$Pre) {
    try {
        $v = & $Exe @Pre -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v -and ([version]$v -ge [version]"3.11")) { return $v }
    } catch { }
    return $null
}

$py = $null; $pre = @()
foreach ($c in @(@("py", "-3"), @("python"), @("python3"))) {
    $rest = @($c | Select-Object -Skip 1)
    if (Test-Python $c[0] $rest) { $py = $c[0]; $pre = $rest; break }
}
if (-not $py) {
    Write-Host "Python 3.11 이상이 필요합니다." -ForegroundColor Red
    Write-Host "https://www.python.org/downloads/ 에서 설치하고, 설치 첫 화면의 'Add python.exe to PATH'를 켠 뒤 다시 실행하세요."
    exit 1
}
Write-Host "Python $(Test-Python $py $pre) 을(를) 사용합니다."
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $py @pre -m venv .venv; if ($LASTEXITCODE) { Write-Host "가상환경을 만들지 못했습니다." -ForegroundColor Red; exit 1 } }
$venv = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Write-Host "필요한 패키지를 설치합니다. 몇 분 걸릴 수 있습니다."
& $venv -m pip install --disable-pip-version-check -q --require-hashes -r requirements.lock
if ($LASTEXITCODE) { Write-Host "패키지를 설치하지 못했습니다. 인터넷 연결이나 회사 보안 프로그램의 차단 여부를 확인하세요." -ForegroundColor Red; exit 1 }
& $venv -m pip install --disable-pip-version-check -q --no-deps -e .
if ($LASTEXITCODE) { Write-Host "EPISTEME를 설치하지 못했습니다." -ForegroundColor Red; exit 1 }
& $venv -m episteme --version
if (-not $NoPrompt -and -not (Test-Path ".local\workspace.json")) {
    Write-Host ""
    & $venv -m episteme init
    if ($LASTEXITCODE) { Write-Host "작업공간은 나중에 .venv\Scripts\python -m episteme init 으로 만들 수 있습니다."; exit 1 }
}
Write-Host "설치를 마쳤습니다. start.cmd 를 실행하면 관리 화면이 열립니다." -ForegroundColor Green
exit 0
