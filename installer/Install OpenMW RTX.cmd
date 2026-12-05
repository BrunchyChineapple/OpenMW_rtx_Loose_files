@echo off
setlocal
rem Let Windows PowerShell build its own module path when launched from PowerShell 7.
set "PSModulePath="
if not "%~1"=="" goto cli
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0Install-OpenMW-RTX.ps1" -OfferGrass -OfferDesktopShortcut -OfferOpenPBR
set "SETUP_EXIT=%ERRORLEVEL%"
pause
exit /b %SETUP_EXIT%
:cli
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-OpenMW-RTX.ps1" %*
exit /b %ERRORLEVEL%
