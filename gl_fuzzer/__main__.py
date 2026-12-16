"""Unified package entrypoint for `python -m gl_fuzzer` and frozen Windows binaries."""

from __future__ import annotations

import multiprocessing
import sys


def _frozen_menu() -> None:
    """Interactive menu usable inside standalone PyInstaller binaries."""
    print(r"""
===============================================================================
          SYNTHETIC GENERAL LEDGER (GL) FUZZER v0.7.0
       Double-Entry Accounting Synthesis & Calibrated Anomaly Studio
            Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash
===============================================================================
""")
    print("Select an option to launch:")
    print("  [1] Modern Web GUI (Offline Browser Dashboard - Recommended)")
    print("  [2] Native Windows Desktop GUI (9-Tab Offline Window)")
    print("  [3] Generate 1,000 Sample Ledger Entries")
    print("  [4] Exit")
    try:
        choice = input("Enter choice (1-4) [default: 1]: ").strip()
    except (KeyboardInterrupt, EOFError):
        return

    if not choice or choice == "1":
        from gl_fuzzer.web_gui import start_web_gui

        start_web_gui(port=8080, open_browser=True)
    elif choice == "2":
        from gl_fuzzer.desktop_gui import start_desktop_gui

        start_desktop_gui()
    elif choice == "3":
        from gl_fuzzer.cli import app

        app(["generate", "--count", "1000", "--anomaly-rate", "0.05", "--acdoca"])


def main() -> None:
    """Dispatch CLI subcommands or interactive / GUI mode safely on Windows."""
    multiprocessing.freeze_support()

    args = sys.argv[1:]
    if not args:
        if sys.stdin is None or not getattr(sys.stdin, "isatty", lambda: False)():
            from gl_fuzzer.web_gui import start_web_gui

            start_web_gui(port=8080, open_browser=True)
            return
        if getattr(sys, "frozen", False):
            _frozen_menu()
            return
        try:
            import run as launcher

            launcher.main()
            return
        except Exception:
            _frozen_menu()
            return

    flag = args[0].lower()
    if flag in ("--web", "-w"):
        from gl_fuzzer.web_gui import start_web_gui

        start_web_gui(port=8080, open_browser=True)
        return
    if flag in ("--desktop", "-d"):
        from gl_fuzzer.desktop_gui import start_desktop_gui

        start_desktop_gui()
        return

    from gl_fuzzer.cli import app

    app()


if __name__ == "__main__":
    main()
