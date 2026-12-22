@echo off
setlocal
cd /d "%~dp0"

for %%F in ("dist\*.exe") do (
  if exist "%%~fF" (
    start "" "%%~fF"
    exit /b 0
  )
)

where pythonw >nul 2>nul
if not errorlevel 1 (
  start "" pythonw "archive_extractor.pyw"
  exit /b 0
)

python "archive_extractor.pyw"