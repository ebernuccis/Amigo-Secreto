# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec — Hardware Diagnostic System
#
# Build with:
#   pyinstaller build/hardware_diagnostic.spec
#
# Output: dist/HardwareDiagnostic/HardwareDiagnostic.exe
#

import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent          # hardware-diagnostic/
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DATABASE = BACKEND / "database"

# ── Hidden imports ──────────────────────────────────────────────────────────
# Packages that PyInstaller's static analysis misses (loaded dynamically).

HIDDEN_IMPORTS = [
    # FastAPI / Starlette internals
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.loops.uvloop",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.protocols.websockets.wsproto_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.off",
    "uvicorn.lifespan.on",
    "starlette.routing",
    "starlette.middleware",
    "starlette.staticfiles",
    "starlette.responses",
    "anyio",
    "anyio._backends._asyncio",
    "anyio._backends._trio",
    # Hardware libs
    "psutil",
    "psutil._pswindows",
    "psutil._common",
    "cpuinfo",
    "GPUtil",
    # Windows only (safe to include on all platforms; will no-op elsewhere)
    "wmi",
    "pythoncom",
    "pywintypes",
    "win32api",
    "win32con",
    # Optional NVIDIA
    "pynvml",
    # ReportLab
    "reportlab",
    "reportlab.pdfgen",
    "reportlab.lib",
    "reportlab.platypus",
    # stdlib
    "sqlite3",
    "email.mime",
    "email.mime.text",
    "html.parser",
]

# ── Data files (non-Python assets bundled into the exe) ────────────────────
DATAS = [
    # Frontend SPA
    (str(FRONTEND / "index.html"),           "frontend"),
    (str(FRONTEND / "css"),                  "frontend/css"),
    (str(FRONTEND / "js"),                   "frontend/js"),
    # Seed database JSON (auto-seeded on first run)
    (str(DATABASE / "seed_data.json"),       "backend/database"),
]

# ── Analysis ────────────────────────────────────────────────────────────────
a = Analysis(
    [str(BACKEND / "main.py")],
    pathex=[str(ROOT), str(BACKEND)],
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[str(ROOT / "build" / "hooks")],
    hooksconfig={},
    runtime_hooks=[str(ROOT / "build" / "runtime_hook.py")],
    excludes=[
        "tkinter", "matplotlib", "numpy", "pandas",
        "scipy", "PIL", "cv2", "torch", "tensorflow",
        "IPython", "jupyter",
    ],
    noarchive=False,
    optimize=2,
)

# ── PYZ archive ─────────────────────────────────────────────────────────────
pyz = PYZ(a.pure)

# ── EXE ─────────────────────────────────────────────────────────────────────
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HardwareDiagnostic",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,                           # Compress with UPX if available
    console=False,                      # No console window (GUI app)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "build" / "assets" / "icon.ico"),   # See build/assets/
    version=str(ROOT / "build" / "version_info.txt"),
)

# ── COLLECT (one-folder mode, then we zip it) ───────────────────────────────
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="HardwareDiagnostic",
)
