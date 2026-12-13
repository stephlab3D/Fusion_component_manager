@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Environnement Python absent. Voir README.md, rubrique Installation.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" main.py
