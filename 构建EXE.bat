@echo off
setlocal
cd /d "%~dp0"
python build_exe.py
if errorlevel 1 (
  echo.
  echo Build failed. Make sure Python 3.12+ with PyInstaller is installed.
  pause
  exit /b 1
)
echo.
echo Build complete: dist\*.exe
pause
