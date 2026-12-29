@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0.."

echo [1/6] Installing build dependencies...
python -m pip install -r requirements-build.txt
if errorlevel 1 exit /b 1

echo [2/6] Restoring desktop icons and stopping running app...
python scripts\prepare_build.py
if errorlevel 1 exit /b 1

echo [3/6] Cleaning old build output...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [4/6] Building one-file windowed executable...
python scripts\build_pyinstaller.py
if errorlevel 1 exit /b 1

echo [5/6] Validating packaged binary dependencies...
python scripts\verify_packaged_dependencies.py --artifact dist\DesktopCleaner.exe
if errorlevel 1 exit /b 1

echo [6/6] Smoke testing executable and cleaning its process tree...
python scripts\smoke_exe.py --artifact dist\DesktopCleaner.exe
if errorlevel 1 exit /b 1

echo.
echo Done. Output: dist\DesktopCleaner.exe
endlocal
