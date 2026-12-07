# Build standalone portable Windows distribution (zero Python/deps required on target PC)
param(
    [switch]$SkipZip
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$PyInstallerExe = Join-Path $ProjectRoot ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $PyInstallerExe)) {
    Write-Host "[Packaging] Installing PyInstaller build extras into .venv..." -ForegroundColor Yellow
    if (Test-Path $VenvPython) {
        & $VenvPython -m pip install -e ".[packaging]"
    } else {
        Write-Error ".venv not found. Run scripts\bootstrap.ps1 first."
        exit 1
    }
}

Push-Location $ProjectRoot
try {
    Write-Host "[1/2] Building GL-Fuzzer v0.7.0 standalone executable bundle..." -ForegroundColor Cyan
    & $PyInstallerExe --noconfirm --clean packaging\gl_fuzzer.spec
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $DistApp = Join-Path $ProjectRoot "dist\GL-Fuzzer"
    Copy-Item -Path (Join-Path $ProjectRoot "README.md") -Destination $DistApp -Force
    if (Test-Path (Join-Path $ProjectRoot "CHANGELOG.md")) {
        Copy-Item -Path (Join-Path $ProjectRoot "CHANGELOG.md") -Destination $DistApp -Force
    }
    if (Test-Path (Join-Path $ProjectRoot "LICENSE")) {
        Copy-Item -Path (Join-Path $ProjectRoot "LICENSE") -Destination $DistApp -Force
    }

    if (-not $SkipZip) {
        $ZipOut = Join-Path $ProjectRoot "dist\GL-Fuzzer-v0.7.0-win64-portable.zip"
        if (Test-Path $ZipOut) { Remove-Item $ZipOut -Force }
        Write-Host "[2/2] Compressing portable archive -> $ZipOut" -ForegroundColor Cyan
        Compress-Archive -Path "$DistApp\*" -DestinationPath $ZipOut -CompressionLevel Optimal
    }
    Write-Host "[OK] Portable build ready under dist\GL-Fuzzer\" -ForegroundColor Green
} finally {
    Pop-Location
}
