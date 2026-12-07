# Synthetic General Ledger Fuzzer v0.7.0 — Zero-Prerequisite Windows Bootstrapper
# Automatically installs isolated uv + Python 3.12 (+tkinter) + dependencies without admin rights.
param(
    [switch]$OfflineOnly,
    [switch]$NoDev
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$RuntimeDir = Join-Path $ProjectRoot ".runtime"
$UvDir = Join-Path $RuntimeDir "uv"
$UvExe = Join-Path $UvDir "uv.exe"
$PyInstallDir = Join-Path $RuntimeDir "python"
$VenvDir = Join-Path $ProjectRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$WheelhouseDir = Join-Path $ProjectRoot "wheelhouse"

function Test-HealthyPython {
    param([string]$ExePath)
    if (-not (Test-Path $ExePath)) { return $false }
    if ($ExePath.ToLower().Contains("\microsoft\windowsapps\")) { return $false }
    try {
        & $ExePath -c "import sys; assert sys.version_info >= (3,10); import tkinter, numpy, pyarrow, polars, pydantic, scipy, rich, typer" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

if (Test-HealthyPython $VenvPython) {
    Write-Host "[Bootstrap] Existing virtual environment is healthy." -ForegroundColor Green
    exit 0
}

Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "  GL-Fuzzer v0.7.0 — Automatic Zero-Prerequisite Windows Setup" -ForegroundColor Cyan
Write-Host "===============================================================================" -ForegroundColor Cyan

# Step 1: Acquire portable uv binary (reuse PATH / .runtime / download)
$UvCmd = $null
if (Test-Path $UvExe) {
    $UvCmd = $UvExe
} else {
    $PathUv = Get-Command uv -ErrorAction SilentlyContinue
    if ($PathUv) {
        $UvCmd = $PathUv.Source
    } elseif (-not $OfflineOnly) {
        Write-Host "[1/3] Downloading standalone 'uv' package manager..." -ForegroundColor Yellow
        New-Item -ItemType Directory -Force -Path $UvDir | Out-Null
        $ZipPath = Join-Path $UvDir "uv.zip"
        $UvUrl = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
        Invoke-WebRequest -Uri $UvUrl -OutFile $ZipPath -UseBasicParsing
        Expand-Archive -Path $ZipPath -DestinationPath $UvDir -Force
        Remove-Item -Path $ZipPath -Force -ErrorAction SilentlyContinue
        $FoundUv = Get-ChildItem -Path $UvDir -Filter "uv.exe" -Recurse | Select-Object -First 1
        if ($FoundUv -and ($FoundUv.FullName -ne $UvExe)) {
            Move-Item -Path $FoundUv.FullName -Destination $UvExe -Force
        }
        if (Test-Path $UvExe) { $UvCmd = $UvExe }
    }
}

if (-not $UvCmd) {
    # Fallback: try real non-WindowsApps Python
    $RealPy = $null
    $Cand = Get-Command python -ErrorAction SilentlyContinue
    if ($Cand -and (-not $Cand.Source.ToLower().Contains("\microsoft\windowsapps\"))) {
        $RealPy = $Cand.Source
    }
    if (-not $RealPy) {
        Write-Error "Could not locate or download uv, and no valid Python >= 3.10 was found."
        exit 1
    }
    Write-Host "[1/3] Using existing Python: $RealPy" -ForegroundColor Yellow
    if (-not (Test-Path $VenvPython)) {
        & $RealPy -m venv $VenvDir
    }
    $TargetSpec = if ($NoDev) { "." } else { ".[dev]" }
    if ((Test-Path $WheelhouseDir) -and (Get-ChildItem $WheelhouseDir -Filter "*.whl" | Select-Object -First 1)) {
        & $VenvPython -m pip install --find-links $WheelhouseDir -e $TargetSpec
    } else {
        & $VenvPython -m pip install -e $TargetSpec
    }
    exit $LASTEXITCODE
}

# Step 2: Ensure isolated Python 3.12 with Tcl/Tk (bundled .runtime or download via uv)
$env:UV_PYTHON_INSTALL_DIR = $PyInstallDir
New-Item -ItemType Directory -Force -Path $PyInstallDir | Out-Null

$PythonSpec = "3.12"
$BundledPy = Get-ChildItem -Path $PyInstallDir -Filter "python.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if ($BundledPy) {
    $PythonSpec = $BundledPy.FullName
    Write-Host "[2/3] Using local standalone Python runtime: $PythonSpec" -ForegroundColor Green
} else {
    Write-Host "[2/3] Installing isolated Python 3.12 (with Tkinter GUI support)..." -ForegroundColor Yellow
    & $UvCmd python install 3.12
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if (-not (Test-Path $VenvPython)) {
    & $UvCmd venv $VenvDir --python $PythonSpec
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# Step 3: Install GL-Fuzzer & requirements (offline wheelhouse first if present)
Write-Host "[3/3] Installing GL-Fuzzer v0.7.0 and dependencies..." -ForegroundColor Yellow
$TargetSpec = if ($NoDev) { "." } else { ".[dev]" }
$HasWheels = (Test-Path $WheelhouseDir) -and ($null -ne (Get-ChildItem $WheelhouseDir -Filter "*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1))

Push-Location $ProjectRoot
try {
    if ($HasWheels -and $OfflineOnly) {
        & $UvCmd pip install --python $VenvPython --find-links $WheelhouseDir --no-index -e $TargetSpec
    } elseif ($HasWheels) {
        & $UvCmd pip install --python $VenvPython --find-links $WheelhouseDir -e $TargetSpec
    } else {
        & $UvCmd pip install --python $VenvPython -e $TargetSpec
    }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host "[OK] Setup complete. Launching GL-Fuzzer v0.7.0..." -ForegroundColor Green
exit 0
