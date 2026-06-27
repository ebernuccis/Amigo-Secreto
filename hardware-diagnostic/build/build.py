"""
Cross-platform build script — Python alternative to build.bat.
Works on Windows, Linux and macOS.

Usage:
    python build/build.py                  # build for current OS
    python build/build.py --clean          # clean before build
    python build/build.py --onefile        # single .exe instead of folder
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT    = Path(__file__).parent.parent
BUILD   = ROOT / "build"
DIST    = ROOT / "dist"
SPEC    = BUILD / "hardware_diagnostic.spec"
APP_NAME = "HardwareDiagnostic"
VERSION  = "1.0.0"


def run(cmd: list[str], **kwargs) -> int:
    print(f"  $ {' '.join(str(c) for c in cmd)}")
    result = subprocess.run(cmd, **kwargs)
    return result.returncode


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[INFO] Instalando PyInstaller...")
        run([sys.executable, "-m", "pip", "install",
             "pyinstaller", "pyinstaller-hooks-contrib"])


def clean() -> None:
    for path in [DIST / APP_NAME, ROOT / "__pycache__",
                 ROOT / "backend" / "__pycache__"]:
        if path.exists():
            shutil.rmtree(path)
            print(f"[CLEAN] {path}")


def install_deps() -> None:
    req = ROOT / "requirements.txt"
    if req.exists():
        run([sys.executable, "-m", "pip", "install", "-r", str(req), "--quiet"])


def build(onefile: bool = False) -> Path:
    ensure_pyinstaller()
    install_deps()

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--log-level", "WARN",
    ]

    if onefile:
        # Single .exe — slower startup but easier to distribute
        cmd += [
            "--onefile",
            "--name", APP_NAME,
            "--windowed",
            "--add-data", f"{ROOT / 'frontend'}{os.sep}frontend",
            "--add-data", f"{ROOT / 'backend' / 'database' / 'seed_data.json'}{os.sep}backend/database",
            str(ROOT / "backend" / "main.py"),
        ]
    else:
        cmd.append(str(SPEC))

    rc = run(cmd)
    if rc != 0:
        print("\n[ERROR] Build falló. Revisa los errores de PyInstaller.")
        sys.exit(rc)

    out = DIST / APP_NAME
    return out


def post_process(out: Path) -> None:
    # Crear carpeta data/
    (out / "data").mkdir(exist_ok=True)
    # Copiar seed data al data/
    seed = ROOT / "backend" / "database" / "seed_data.json"
    if seed.exists():
        shutil.copy(seed, out / "data" / "seed_data.json")
    # Copiar README
    readme = ROOT / "README.md"
    if readme.exists():
        shutil.copy(readme, out / "README.txt")


def make_zip(out: Path) -> Path:
    os_tag = {"Windows": "Windows", "Linux": "Linux", "Darwin": "macOS"}.get(
        platform.system(), platform.system()
    )
    arch = "x64" if platform.machine() in ("AMD64", "x86_64") else platform.machine()
    zip_name = DIST / f"{APP_NAME}_v{VERSION}_{os_tag}_{arch}.zip"

    with zipfile.ZipFile(zip_name, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in out.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(out.parent))

    return zip_name


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Hardware Diagnostic .exe")
    parser.add_argument("--clean",   action="store_true", help="Limpiar antes de compilar")
    parser.add_argument("--onefile", action="store_true", help="Generar un solo .exe")
    parser.add_argument("--no-zip",  action="store_true", help="No generar ZIP")
    args = parser.parse_args()

    print("\n╔══════════════════════════════════════════╗")
    print("║  Hardware Diagnostic System — Builder   ║")
    print(f"║  v{VERSION}  |  {platform.system()} {platform.machine()}".ljust(43) + "║")
    print("╚══════════════════════════════════════════╝\n")

    if args.clean:
        clean()

    out = build(onefile=args.onefile)
    post_process(out)

    zip_path = None
    if not args.no_zip:
        zip_path = make_zip(out)

    print("\n════════════════════════════════════════════")
    print("  BUILD COMPLETADO")
    print("════════════════════════════════════════════")
    print(f"  Ejecutable:  {out / (APP_NAME + ('.exe' if platform.system() == 'Windows' else ''))}")
    if zip_path:
        print(f"  ZIP:         {zip_path}")
    print()


import os

if __name__ == "__main__":
    main()
