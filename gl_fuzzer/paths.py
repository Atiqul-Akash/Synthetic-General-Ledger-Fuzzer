"""Cross-platform path and bundled-asset resolution helpers (dev & PyInstaller frozen modes)."""

from __future__ import annotations

import os
from pathlib import Path
import sys


def is_frozen() -> bool:
    """Return True when executing inside a PyInstaller frozen bundle."""
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def get_bundle_root() -> Path:
    """Return root directory containing bundled package data."""
    if is_frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_asset_path(filename: str) -> Path:
    """Resolve an offline static web/GUI asset safely without path traversal."""
    safe_name = Path(filename).name
    if is_frozen():
        candidate = Path(sys._MEIPASS) / "gl_fuzzer" / "assets" / safe_name  # type: ignore[attr-defined]
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent / "assets" / safe_name


def _is_writable_dir(target: Path) -> bool:
    """Check if target (or its nearest existing parent) can be written to by current user."""
    try:
        # Never treat system installation folders on Windows as user-writable data roots
        resolved_lower = str(target.resolve()).lower()
        if os.name == "nt" and (
            "\\program files" in resolved_lower or "\\windows\\" in resolved_lower
        ):
            return False
        probe_dir = target
        while not probe_dir.exists() and probe_dir.parent != probe_dir:
            probe_dir = probe_dir.parent
        probe_dir.mkdir(parents=True, exist_ok=True)
        probe_file = target / ".write_probe" if target.exists() else probe_dir / ".write_probe"
        with open(probe_file, "wb") as fh:
            fh.write(b"1")
        probe_file.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def get_app_data_dir(subfolder: str = "") -> Path:
    """Return a guaranteed-writable output/workspace directory for GUI & CLI runs."""
    cwd_candidate = Path.cwd() / subfolder if subfolder else Path.cwd()
    if not is_frozen() and _is_writable_dir(cwd_candidate):
        cwd_candidate.mkdir(parents=True, exist_ok=True)
        return cwd_candidate

    # In frozen mode, check if executable's own directory is writable (portable USB/folder mode)
    if is_frozen():
        exe_parent = Path(sys.executable).resolve().parent
        portable_candidate = exe_parent / subfolder if subfolder else exe_parent
        if _is_writable_dir(portable_candidate):
            portable_candidate.mkdir(parents=True, exist_ok=True)
            return portable_candidate

    if os.name == "nt":
        local_base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        local_base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))

    app_dir = local_base / "GL-Fuzzer"
    target = app_dir / subfolder if subfolder else app_dir
    target.mkdir(parents=True, exist_ok=True)
    return target
