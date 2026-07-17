@echo off
title AstroMerge GitHub Push Helper
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "push_to_github.ps1"
echo.
echo Islem tamamlandi. Pencereyi kapatmak icin bir tusa basin...
pause > nul
