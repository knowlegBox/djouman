@echo off
if exist "%~dp0venv\Scripts\pythonw.exe" (
	start "" "%~dp0venv\Scripts\pythonw.exe" main.py
) else (
	start "" pythonw main.py
)
