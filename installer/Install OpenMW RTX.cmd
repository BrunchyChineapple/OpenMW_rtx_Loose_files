@echo off
if not "%~1"=="" goto cli
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0Install-OpenMW-RTX.ps1" -OfferGrass -OfferDesktopShortcut
set "SETUP_EXIT=%ERRORLEVEL%"
pause
exit /b %SETUP_EXIT%
:cli
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-OpenMW-RTX.ps1" %*
exit /b %ERRORLEVEL%
