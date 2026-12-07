# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building standalone zero-dependency Windows GL-Fuzzer v0.7.0."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
ASSETS_DIR = ROOT / "gl_fuzzer" / "assets"

hidden_imports = (
    collect_submodules("gl_fuzzer")
    + [
        "tkinter",
        "tkinter.ttk",
        "tkinter.filedialog",
        "tkinter.messagebox",
        "sqlite3",
        "pyarrow",
        "pyarrow.parquet",
        "polars",
        "numpy",
        "scipy",
        "scipy.stats",
        "pydantic",
        "rich",
        "typer",
    ]
)

datas = [
    (str(ASSETS_DIR), "gl_fuzzer/assets"),
]

block_cipher = None

a = Analysis(
    [str(ROOT / "gl_fuzzer" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "IPython", "notebook", "jupyter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GL-Fuzzer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="GL-Fuzzer",
)
