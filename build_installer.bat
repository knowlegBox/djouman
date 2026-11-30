@echo off
setlocal
cd /d "%~dp0"
call "%~dp0build.bat"
if errorlevel 1 exit /b 1
set "ISCC="
if exist "%~dp0build\tooling\InnoSetup\ISCC.exe" set "ISCC=%~dp0build\tooling\InnoSetup\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    echo Inno Setup 6 est requis pour creer l'installeur.
    exit /b 1
)
"%ISCC%" "%~dp0installer.iss"
if errorlevel 1 exit /b 1
echo Installeur cree dans "%~dp0installer_output"
