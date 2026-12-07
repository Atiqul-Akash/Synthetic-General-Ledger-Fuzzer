"""Zero-prerequisite cross-platform runtime bootstrapper for GL-Fuzzer v0.7.0.

Detects broken Windows Store Python stubs, prioritizes bundled offline `.runtime/`
and `wheelhouse/` packages, and automatically downloads missing `uv`, Python 3.12
(with `tkinter`), and dependencies when running on a fresh machine.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Dict, List, Optional
import urllib.request
import zipfile


REQUIRED_IMPORT_MODULES = (
    "numpy",
    "scipy",
    "pyarrow",
    "polars",
    "pydantic",
    "rich",
    "typer",
)

UV_WIN64_ZIP_URL = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"


def is_windows_store_stub(exe_path: str | Path) -> bool:
    """Return True if path points to WindowsApps Microsoft Store execution alias."""
    norm = str(exe_path).replace("/", "\\").lower()
    return "\\microsoft\\windowsapps\\" in norm or norm.endswith("\\windowsapps\\python.exe") or norm.endswith("\\windowsapps\\python3.exe")


def probe_python_capabilities(exe_path: str | Path, timeout_sec: float = 10.0) -> Dict[str, object]:
    """Execute a subprocess check to verify real Python >= 3.10, tkinter, and core deps."""
    path_str = str(exe_path)
    if is_windows_store_stub(path_str):
        return {"ok": False, "reason": "windows_store_stub", "path": path_str}

    probe_code = (
        "import json, sys; "
        "ver = list(sys.version_info[:2]); "
        "has_tk = True\n"
        "try:\n import tkinter\nexcept Exception:\n has_tk = False\n"
        "missing = []\n"
        f"for m in {REQUIRED_IMPORT_MODULES!r}:\n"
        " try:\n  __import__(m)\n"
        " except Exception:\n  missing.append(m)\n"
        "print(json.dumps({'version': ver, 'tkinter': has_tk, 'missing': missing, 'exe': sys.executable}))"
    )
    try:
        proc = subprocess.run(
            [path_str, "-c", probe_code],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"ok": False, "reason": proc.stderr.strip() or f"exit_{proc.returncode}", "path": path_str}
        import json
        info = json.loads(proc.stdout.strip().splitlines()[-1])
        ver = tuple(info.get("version", [0, 0]))
        ok_ver = ver >= (3, 10)
        return {
            "ok": ok_ver,
            "version": ver,
            "tkinter": bool(info.get("tkinter", False)),
            "missing": list(info.get("missing", [])),
            "ready": ok_ver and not info.get("missing"),
            "path": info.get("exe", path_str),
        }
    except Exception as exc:
        return {"ok": False, "reason": str(exc), "path": path_str}


def find_candidate_pythons(project_root: Path) -> List[Path]:
    """Enumerate candidate Python interpreters from local venv, bundled runtime, and PATH."""
    candidates: List[Path] = []
    if os.name == "nt":
        rel_candidates = [
            project_root / ".venv" / "Scripts" / "python.exe",
            project_root / "venv" / "Scripts" / "python.exe",
            project_root / ".runtime" / "python" / "python.exe",
        ]
    else:
        rel_candidates = [
            project_root / ".venv" / "bin" / "python",
            project_root / "venv" / "bin" / "python",
            project_root / ".runtime" / "python" / "bin" / "python3",
        ]

    for c in rel_candidates:
        if c.exists():
            candidates.append(c)

    # Search embedded standalone Python installs under .runtime/python/*
    runtime_py_dir = project_root / ".runtime" / "python"
    if runtime_py_dir.exists():
        pattern = "python.exe" if os.name == "nt" else "python3"
        for found in runtime_py_dir.rglob(pattern):
            if found not in candidates:
                candidates.append(found)

    for cmd in ("python", "python3", "python3.12"):
        resolved = shutil.which(cmd)
        if resolved:
            p = Path(resolved)
            if not is_windows_store_stub(p) and p not in candidates:
                candidates.append(p)

    return candidates


def find_working_python(project_root: Path, require_deps: bool = False) -> Optional[Path]:
    """Return the first real interpreter (>=3.10) meeting requirements."""
    for cand in find_candidate_pythons(project_root):
        info = probe_python_capabilities(cand)
        if not info.get("ok"):
            continue
        if require_deps and not info.get("ready"):
            continue
        return Path(str(info["path"]))
    return None


def find_or_download_uv(project_root: Path, allow_download: bool = True) -> Optional[Path]:
    """Locate `uv` in `.runtime/uv`, PATH, or download official standalone uv binary."""
    exe_name = "uv.exe" if os.name == "nt" else "uv"
    local_uv = project_root / ".runtime" / "uv" / exe_name
    if local_uv.exists():
        return local_uv

    path_uv = shutil.which("uv")
    if path_uv:
        return Path(path_uv)

    if not allow_download or os.name != "nt":
        return None

    local_uv.parent.mkdir(parents=True, exist_ok=True)
    zip_dest = local_uv.parent / "uv.zip"
    urllib.request.urlretrieve(UV_WIN64_ZIP_URL, zip_dest)
    with zipfile.ZipFile(zip_dest, "r") as zf:
        for member in zf.namelist():
            if member.endswith("uv.exe") or member.endswith("/uv.exe"):
                with zf.open(member) as src, open(local_uv, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                break
    zip_dest.unlink(missing_ok=True)
    return local_uv if local_uv.exists() else None


def bootstrap_environment(project_root: Path, include_dev: bool = True, offline_only: bool = False) -> Path:
    """Ensure `.venv` exists with Python 3.12 (+tkinter) and all GL-Fuzzer packages."""
    project_root = Path(project_root).resolve()
    venv_py = (
        project_root / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else project_root / ".venv" / "bin" / "python"
    )
    if venv_py.exists():
        info = probe_python_capabilities(venv_py)
        if info.get("ready"):
            return venv_py

    wheelhouse = project_root / "wheelhouse"
    has_wheelhouse = wheelhouse.exists() and any(wheelhouse.glob("*.whl"))

    uv_bin = find_or_download_uv(project_root, allow_download=not offline_only)
    if uv_bin is not None:
        env = os.environ.copy()
        env["UV_PYTHON_INSTALL_DIR"] = str(project_root / ".runtime" / "python")
        py_cmd = find_working_python(project_root, require_deps=False)
        if not py_cmd:
            if offline_only:
                raise RuntimeError("No Python >= 3.10 runtime found for offline bootstrap.")
            subprocess.run([str(uv_bin), "python", "install", "3.12"], check=True, env=env)
            py_spec = "3.12"
        else:
            py_spec = str(py_cmd)

        if not venv_py.exists():
            subprocess.run(
                [str(uv_bin), "venv", str(project_root / ".venv"), "--python", py_spec],
                check=True,
                env=env,
            )

        extras = ".[dev]" if include_dev else "."
        install_cmd = [str(uv_bin), "pip", "install", "--python", str(venv_py)]
        if has_wheelhouse:
            install_cmd.extend(["--find-links", str(wheelhouse)])
            if offline_only:
                install_cmd.append("--no-index")
        install_cmd.extend(["-e", extras])
        subprocess.run(install_cmd, check=True, env=env, cwd=str(project_root))
        return venv_py

    # Fallback using an existing Python + pip
    base_py = find_working_python(project_root, require_deps=False)
    if not base_py:
        raise RuntimeError(
            "Unable to locate Python >= 3.10 or download uv. Run scripts/bootstrap.ps1 or connect to the internet."
        )
    if not venv_py.exists():
        subprocess.run([str(base_py), "-m", "venv", str(project_root / ".venv")], check=True)

    extras = ".[dev]" if include_dev else "."
    pip_cmd = [str(venv_py), "-m", "pip", "install"]
    if has_wheelhouse:
        pip_cmd.extend(["--find-links", str(wheelhouse)])
        if offline_only:
            pip_cmd.append("--no-index")
    pip_cmd.extend(["-e", extras])
    subprocess.run(pip_cmd, check=True, cwd=str(project_root))
    return venv_py


def main() -> None:
    root = Path(__file__).resolve().parent
    offline = "--offline" in sys.argv
    no_dev = "--no-dev" in sys.argv
    py_exe = bootstrap_environment(root, include_dev=not no_dev, offline_only=offline)
    print(f"[GL-Fuzzer Bootstrap v0.7.0] Ready: {py_exe}")


if __name__ == "__main__":
    main()
