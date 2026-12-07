@echo off
setlocal enabledelayedexpansion
title Synthetic General Ledger Fuzzer v0.7.0
color 0B

:: Ensure working directory is the script's root directory
cd /d "%~dp0"
set "PYTHONPATH=%~dp0;%PYTHONPATH%"

:: If standalone portable executable is present right here, support zero-setup run
if exist "%~dp0dist\GL-Fuzzer\GL-Fuzzer.exe" if not exist "%~dp0.venv\Scripts\python.exe" (
    set "STANDALONE_EXE=%~dp0dist\GL-Fuzzer\GL-Fuzzer.exe"
)

:: Verify local .venv interpreter and core packages (rejecting WindowsApps stub)
set "PYTHON_CMD="
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3,10); import tkinter, numpy, pyarrow, polars, pydantic, scipy, rich, typer" >nul 2>nul
    if not errorlevel 1 (
        set "PYTHON_CMD=%~dp0.venv\Scripts\python.exe"
    )
)

:: Automatically bootstrap Python 3.12 + dependencies on fresh Windows if missing
if not defined PYTHON_CMD (
    if not defined STANDALONE_EXE (
        echo.
        echo [GL-Fuzzer v0.7.0] First-run or incomplete runtime detected. Bootstrapping dependencies automatically...
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap.ps1"
        if errorlevel 1 (
            echo.
            echo [ERROR] Automatic runtime bootstrap failed. Ensure internet access or bundled wheelhouse\ exists.
            pause
            exit /b 1
        )
        if exist "%~dp0.venv\Scripts\python.exe" (
            set "PYTHON_CMD=%~dp0.venv\Scripts\python.exe"
        )
    )
)

if not defined PYTHON_CMD if not defined STANDALONE_EXE (
    echo [ERROR] Could not initialize GL-Fuzzer runtime environment.
    pause
    exit /b 1
)

:: Interactive vs CLI mode dispatch
set "INTERACTIVE_MODE=1"
if not "%~1"=="" (
    set "INTERACTIVE_MODE=0"
    if /i "%~1"=="1" goto run_web
    if /i "%~1"=="web" goto run_web
    if /i "%~1"=="--web" goto run_web
    if /i "%~1"=="-w" goto run_web
    if /i "%~1"=="2" goto run_desktop
    if /i "%~1"=="desktop" goto run_desktop
    if /i "%~1"=="--desktop" goto run_desktop
    if /i "%~1"=="-d" goto run_desktop
    if /i "%~1"=="3" goto run_generate
    if /i "%~1"=="generate" goto run_generate
    if /i "%~1"=="--generate" goto run_generate
    if /i "%~1"=="-g" goto run_generate
    if /i "%~1"=="4" goto run_audit
    if /i "%~1"=="audit" goto run_audit
    if /i "%~1"=="--audit" goto run_audit
    if /i "%~1"=="-a" goto run_audit
    if /i "%~1"=="5" goto run_tests
    if /i "%~1"=="test" goto run_tests
    if /i "%~1"=="--test" goto run_tests
    if /i "%~1"=="-t" goto run_tests
    if /i "%~1"=="6" goto end
    if /i "%~1"=="exit" goto end
    if /i "%~1"=="quit" goto end
)

:menu
cls
echo ===============================================================================
echo            SYNTHETIC GENERAL LEDGER (GL) FUZZER v0.7.0
echo       Double-Entry Accounting Synthesis ^& Calibrated Anomaly Studio
echo            Made with ^<3 by Atiqul-Akash ^| GitHub: Atiqul-Akash
echo ===============================================================================
echo.
echo Please select how you want to run the application:
echo.
echo   [1] Modern Web GUI (Recommended - 100%% Offline Browser Dashboard)
echo       Interactive dashboard with live Canvas charts, presets, and frontiers
echo.
echo   [2] Native Windows Desktop GUI
echo       Offline desktop window (Tkinter) with 9 tabbed workspaces
echo.
echo   [3] Generate Synthetic Dataset (CLI)
echo       Synthesizes 1,000 entries (Parquet, CSV, SAP BSEG, ACDOCA) with 5%% anomalies
echo.
echo   [4] Run SOX-404 Forensic Audit on Generated Dataset
echo       Runs all 9 automated SOX-404 forensic checks + precision/recall scoring
echo.
echo   [5] Run Complete Automated Test Suite (pytest)
echo       Verifies full unit and integration test suite
echo.
echo   [6] Exit
echo.
echo ===============================================================================
set "CHOICE="
set /p CHOICE="Enter your choice (1-6) [default: 1]: "
if not defined CHOICE set "CHOICE=1"
set "CHOICE=%CHOICE:"=%"
set "CHOICE=%CHOICE: =%"

if "%CHOICE%"=="1" goto run_web
if "%CHOICE%"=="2" goto run_desktop
if "%CHOICE%"=="3" goto run_generate
if "%CHOICE%"=="4" goto run_audit
if "%CHOICE%"=="5" goto run_tests
if "%CHOICE%"=="6" goto end

echo.
echo [!] Invalid choice "%CHOICE%". Please enter a number between 1 and 6.
timeout /t 2 >nul
goto menu

:run_web
echo.
echo Starting Modern Web GUI at http://localhost:8080...
if defined PYTHON_CMD (
    "%PYTHON_CMD%" -m gl_fuzzer.cli gui
) else (
    "%STANDALONE_EXE%" gui
)
goto pause_menu

:run_desktop
echo.
echo Starting Native Windows Desktop GUI...
if defined PYTHON_CMD (
    "%PYTHON_CMD%" -m gl_fuzzer.cli gui --mode desktop
) else (
    "%STANDALONE_EXE%" gui --mode desktop
)
goto pause_menu

:run_generate
echo.
echo Synthesizing 1,000 journal entries with 5%% anomaly rate into ./output...
if defined PYTHON_CMD (
    "%PYTHON_CMD%" -m gl_fuzzer.cli generate --count 1000 --anomaly-rate 0.05 --acdoca --out-dir ./output --export-formats parquet,csv,sap
) else (
    "%STANDALONE_EXE%" generate --count 1000 --anomaly-rate 0.05 --acdoca --out-dir ./output --export-formats parquet,csv,sap
)
goto pause_menu

:run_audit
echo.
if not exist "output\gl_feed.parquet" (
    echo [NOTICE] Dataset not found in ./output. Generating fresh dataset first...
    if defined PYTHON_CMD (
        "%PYTHON_CMD%" -m gl_fuzzer.cli generate --count 1000 --anomaly-rate 0.05 --out-dir ./output --export-formats parquet,csv,sap
    ) else (
        "%STANDALONE_EXE%" generate --count 1000 --anomaly-rate 0.05 --out-dir ./output --export-formats parquet,csv,sap
    )
)
echo Running SOX-404 forensic audit screening...
if defined PYTHON_CMD (
    "%PYTHON_CMD%" -m gl_fuzzer.cli audit-report --dataset ./output/gl_feed.parquet --manifest ./output/ground_truth_manifest.json
) else (
    "%STANDALONE_EXE%" audit-report --dataset ./output/gl_feed.parquet --manifest ./output/ground_truth_manifest.json
)
goto pause_menu

:run_tests
echo.
if not defined PYTHON_CMD (
    echo [NOTICE] pytest requires source Python environment. Running bootstrap...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap.ps1"
    set "PYTHON_CMD=%~dp0.venv\Scripts\python.exe"
)
echo Executing full pytest verification suite...
"%PYTHON_CMD%" -m pytest -v
goto pause_menu

:pause_menu
if "!INTERACTIVE_MODE!"=="0" goto end
echo.
echo ===============================================================================
echo Execution finished. Press any key to return to the main menu...
pause >nul
goto menu

:end
echo.
echo Exiting Synthetic General Ledger Fuzzer v0.7.0. Goodbye!
endlocal
