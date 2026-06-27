@echo off
REM ═══════════════════════════════════════════════════════════════════════════
REM  Hardware Diagnostic System — Windows Build Script
REM
REM  Requisitos previos (ejecutar UNA sola vez):
REM    pip install pyinstaller pyinstaller-hooks-contrib
REM    pip install -r requirements.txt
REM
REM  Uso:
REM    build.bat            → Build normal
REM    build.bat --clean    → Limpia dist/ y build/ antes de compilar
REM    build.bat --installer → Build + genera installer con Inno Setup
REM ═══════════════════════════════════════════════════════════════════════════

setlocal EnableDelayedExpansion

cd /d "%~dp0.."
set "ROOT=%CD%"
set "BUILD_DIR=%ROOT%\build"
set "DIST_DIR=%ROOT%\dist"
set "SPEC=%BUILD_DIR%\hardware_diagnostic.spec"
set "APP_NAME=HardwareDiagnostic"
set "VERSION=1.0.0"

echo.
echo  ╔══════════════════════════════════════════════╗
echo  ║    Hardware Diagnostic System — Builder      ║
echo  ║    v%VERSION%                                      ║
echo  ╚══════════════════════════════════════════════╝
echo.

REM ── Verificar Python ────────────────────────────────────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python no encontrado. Instala Python 3.11+ y agrega al PATH.
    pause & exit /b 1
)

REM ── Verificar PyInstaller ───────────────────────────────────────────────
python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Instalando PyInstaller...
    pip install pyinstaller pyinstaller-hooks-contrib
)

REM ── Limpiar si se pide ──────────────────────────────────────────────────
if "%1"=="--clean" (
    echo [INFO] Limpiando dist\ y build\...
    if exist "%DIST_DIR%\%APP_NAME%" rmdir /s /q "%DIST_DIR%\%APP_NAME%"
    if exist "%ROOT%\__pycache__"    rmdir /s /q "%ROOT%\__pycache__"
)

REM ── Crear directorio de assets si no existe ─────────────────────────────
if not exist "%BUILD_DIR%\assets" mkdir "%BUILD_DIR%\assets"

REM ── Generar icono placeholder si no existe ──────────────────────────────
if not exist "%BUILD_DIR%\assets\icon.ico" (
    echo [INFO] Icono no encontrado en build\assets\icon.ico
    echo        Puedes reemplazarlo con tu propio .ico (256x256).
    REM Copiar icono genérico de Python si está disponible
    for %%F in ("%LOCALAPPDATA%\Programs\Python\Python3*\DLLs\py.ico") do (
        copy "%%F" "%BUILD_DIR%\assets\icon.ico" >nul 2>&1
    )
)

REM ── Instalar dependencias ────────────────────────────────────────────────
echo [INFO] Instalando dependencias de Python...
pip install -r "%ROOT%\requirements.txt" --quiet
if errorlevel 1 (
    echo [WARN] Algunas dependencias no se instalaron correctamente.
    echo        El build continuará; puede que falten features opcionales.
)

REM ── Compilar con PyInstaller ─────────────────────────────────────────────
echo [INFO] Compilando con PyInstaller...
echo        Esto puede tardar 2-5 minutos...
echo.

pyinstaller ^
    --noconfirm ^
    --log-level WARN ^
    "%SPEC%"

if errorlevel 1 (
    echo.
    echo [ERROR] La compilación falló. Revisa los mensajes anteriores.
    pause & exit /b 1
)

REM ── Copiar archivos adicionales al dist ──────────────────────────────────
echo [INFO] Copiando archivos adicionales...
set "OUT=%DIST_DIR%\%APP_NAME%"

REM Crear carpeta data/ para las bases de datos (vacías inicialmente)
if not exist "%OUT%\data" mkdir "%OUT%\data"

REM Copiar seed_data.json al raíz del dist también (doble ubicación)
copy "%ROOT%\backend\database\seed_data.json" "%OUT%\data\" >nul 2>&1

REM Copiar README
copy "%ROOT%\README.md" "%OUT%\" >nul 2>&1

REM ── Crear ZIP portable ───────────────────────────────────────────────────
echo [INFO] Creando ZIP portable...
set "ZIP_NAME=%APP_NAME%_v%VERSION%_Windows_x64.zip"

powershell -NoProfile -Command ^
    "Compress-Archive -Path '%OUT%\*' -DestinationPath '%DIST_DIR%\%ZIP_NAME%' -Force"

if exist "%DIST_DIR%\%ZIP_NAME%" (
    echo [OK] ZIP portable creado: dist\%ZIP_NAME%
) else (
    echo [WARN] No se pudo crear el ZIP (PowerShell requerido).
)

REM ── Build del installer con Inno Setup (opcional) ────────────────────────
if "%1"=="--installer" goto :build_installer
if "%2"=="--installer" goto :build_installer
goto :done

:build_installer
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not exist "%ISCC%" (
    echo [WARN] Inno Setup 6 no encontrado. Descárgalo de https://jrsoftware.org/isinfo.php
    goto :done
)

echo [INFO] Compilando installer con Inno Setup...
"%ISCC%" "%BUILD_DIR%\installer.iss"
if errorlevel 1 (
    echo [ERROR] El installer falló.
) else (
    echo [OK] Installer creado en dist\
)

:done
echo.
echo ════════════════════════════════════════════════
echo  BUILD COMPLETADO
echo ════════════════════════════════════════════════
echo.
echo  Ejecutable:  dist\%APP_NAME%\%APP_NAME%.exe
if exist "%DIST_DIR%\%ZIP_NAME%" (
    echo  ZIP:         dist\%ZIP_NAME%
)
echo.
echo  Para probar: dist\%APP_NAME%\%APP_NAME%.exe
echo.

if "%1"=="" pause
