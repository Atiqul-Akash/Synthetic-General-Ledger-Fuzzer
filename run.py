"""User-friendly interactive launcher for the Synthetic General Ledger Fuzzer v0.7.0."""

from __future__ import annotations

import multiprocessing
from pathlib import Path
import subprocess
import sys


def ensure_runtime_ready() -> None:
    """Auto-bootstrap virtual environment if missing dependencies when invoked from source."""
    if getattr(sys, "frozen", False):
        return
    try:
        import numpy  # noqa: F401
        import pyarrow  # noqa: F401
        import polars  # noqa: F401
        import pydantic  # noqa: F401
        import scipy  # noqa: F401
        import rich  # noqa: F401
        import typer  # noqa: F401
        return
    except ImportError:
        pass

    root = Path(__file__).resolve().parent
    from bootstrap import bootstrap_environment

    print("[GL-Fuzzer] Missing runtime dependencies detected. Running automatic setup...")
    py_exe = bootstrap_environment(root, include_dev=True)
    if Path(py_exe).resolve() != Path(sys.executable).resolve():
        res = subprocess.run([str(py_exe), str(Path(__file__).resolve()), *sys.argv[1:]])
        sys.exit(res.returncode)


def print_banner() -> None:
    print(r"""
===============================================================================
          SYNTHETIC GENERAL LEDGER (GL) FUZZER v0.7.0
       Double-Entry Accounting Synthesis & Calibrated Anomaly Studio
            Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash
===============================================================================
""")


def main() -> None:
    multiprocessing.freeze_support()
    ensure_runtime_ready()

    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in ("--web", "-w", "web"):
            from gl_fuzzer.web_gui import start_web_gui
            start_web_gui()
            return
        elif arg in ("--desktop", "-d", "desktop"):
            from gl_fuzzer.desktop_gui import start_desktop_gui
            start_desktop_gui()
            return
        elif arg in ("--test", "-t", "test"):
            subprocess.run([sys.executable, "-m", "pytest", "-v"])
            return

    print_banner()
    print("Select an option to launch:")
    print("  [1] Modern Web GUI (Interactive Offline Studio - Recommended)")
    print("  [2] Native Windows Desktop GUI (9-Tab Tkinter Workspace)")
    print("  [3] Generate 1,000 Sample Ledger Entries (Parquet, CSV, SAP BSEG, ACDOCA)")
    print("  [4] Run SOX-404 Forensic Audit on Generated Dataset")
    print("  [5] Run Complete Automated Test Suite (pytest)")
    print("  [6] Exit")
    print()

    try:
        choice = input("Enter choice (1-6) [default: 1]: ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        return

    if not choice or choice == "1":
        print("\nLaunching Modern Web GUI at http://localhost:8080...")
        from gl_fuzzer.web_gui import start_web_gui
        start_web_gui()
    elif choice == "2":
        print("\nLaunching Native Windows Desktop GUI...")
        from gl_fuzzer.desktop_gui import start_desktop_gui
        start_desktop_gui()
    elif choice == "3":
        print("\nGenerating dataset...")
        subprocess.run([
            sys.executable, "-m", "gl_fuzzer.cli", "generate",
            "--count", "1000", "--anomaly-rate", "0.05", "--acdoca",
            "--out-dir", "./output", "--export-formats", "parquet,csv,sap"
        ])
    elif choice == "4":
        p_path = Path("./output/gl_feed.parquet")
        if not p_path.exists():
            print("\nDataset not found in ./output. Synthesizing fresh dataset first...")
            subprocess.run([
                sys.executable, "-m", "gl_fuzzer.cli", "generate",
                "--count", "1000", "--anomaly-rate", "0.05", "--acdoca",
                "--out-dir", "./output", "--export-formats", "parquet,csv,sap"
            ])
        print("\nRunning SOX-404 forensic audit...")
        subprocess.run([
            sys.executable, "-m", "gl_fuzzer.cli", "audit-report",
            "--dataset", "./output/gl_feed.parquet",
            "--manifest", "./output/ground_truth_manifest.json"
        ])
    elif choice == "5":
        print("\nRunning automated pytest verification suite...")
        subprocess.run([sys.executable, "-m", "pytest", "-v"])
    elif choice == "6":
        print("Goodbye!")
        return
    else:
        print("Invalid selection. Defaulting to Modern Web GUI...")
        from gl_fuzzer.web_gui import start_web_gui
        start_web_gui()


if __name__ == "__main__":
    main()
