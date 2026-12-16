"""Backwards-compatibility shim for gl_fuzzer.desktop."""

from gl_fuzzer.desktop.app import DesktopGUI, start_desktop_gui

__all__ = ["DesktopGUI", "start_desktop_gui"]
