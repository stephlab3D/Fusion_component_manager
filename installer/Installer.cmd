@echo off
if not exist "%~dp0Programme\_internal" goto zip
start "" "%~dp0Programme\FusionComponentManager.exe" --installer
exit /b 0
:zip
echo.
echo   Le ZIP n'est pas extrait.
echo   Clic droit sur le ZIP, "Extraire tout...", puis relance Installer.cmd dans le dossier obtenu.
echo.
pause
exit /b 1
