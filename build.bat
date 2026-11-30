@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON=%~dp0.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PYTHON=%~dp0venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)
"%PYTHON%" -m PyInstaller --noconfirm --clean packaging\Djouman.spec
if errorlevel 1 exit /b 1
echo Executable cree : "%~dp0dist\Djouman.exe"
