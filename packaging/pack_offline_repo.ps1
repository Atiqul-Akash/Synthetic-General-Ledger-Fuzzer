# Pre-pack a 100% airgapped offline bundle containing uv, Python 3.12 (+tkinter), and all wheels
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$RuntimeDir = Join-Path $ProjectRoot ".runtime"
$WheelhouseDir = Join-Path $ProjectRoot "wheelhouse"
$DistDir = Join-Path $ProjectRoot "dist"

# 1. Ensure .runtime/uv & .runtime/python exist via bootstrap.ps1
& (Join-Path $ProjectRoot "scripts\bootstrap.ps1")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
New-Item -ItemType Directory -Force -Path $WheelhouseDir | Out-Null
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null

# 2. Download all wheels cleanly into wheelhouse/
Write-Host "[Offline Pack] Downloading binary wheels into wheelhouse\..." -ForegroundColor Yellow
Push-Location $ProjectRoot
try {
    & $VenvPy -m pip download -d $WheelhouseDir ".[dev]"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $OfflineZip = Join-Path $DistDir "GL-Fuzzer-v0.7.0-offline-source-win64.zip"
    if (Test-Path $OfflineZip) { Remove-Item $OfflineZip -Force }

    Write-Host "[Offline Pack] Archiving offline source + runtime + wheelhouse..." -ForegroundColor Cyan
    $IncludeItems = @(
        "gl_fuzzer",
        "scripts",
        "packaging",
        "tests",
        "docker",
        "wheelhouse",
        ".runtime",
        "pyproject.toml",
        "README.md",
        "run.py",
        "run.bat",
        "bootstrap.py",
        "docker-compose.yml"
    )
    if (Test-Path "LICENSE") { $IncludeItems += "LICENSE" }
    Compress-Archive -Path $IncludeItems -DestinationPath $OfflineZip -CompressionLevel Optimal
    Write-Host "[OK] Offline turnkey bundle created: $OfflineZip" -ForegroundColor Green
} finally {
    Pop-Location
}
