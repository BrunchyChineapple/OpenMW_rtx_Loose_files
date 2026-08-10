@echo off
REM Run a script against the toolkit's own USD build.
REM
REM   usdpy.cmd capstage.py <stage.usd>
REM
REM The toolkit ships USD as a Kit extension rather than as an installed Python package, so
REM kit\python.bat alone cannot import pxr: the package lives under the extension directory and its
REM native libraries live in that extension's bin\. Both have to be on the path, and the interpreter
REM has to be the cp312 one the extension was built against -- the system Python here is 3.14, which
REM will not load these .pyd files at all.
REM
REM Reading the stage matters because a Remix capture stage is binary USDC. Every earlier attempt to
REM learn what a capture contains by scanning it as text found nothing, which is not the same as
REM there being nothing there.

setlocal
set "KITROOT=D:\backups\cleankit"
set "USDEXT=%KITROOT%\extscache\omni.usd.libs-1.0.3+6312fa25.wx64.r.cp312"

if not exist "%USDEXT%\pxr" echo Error: USD extension not found at "%USDEXT%" & exit /b 1
if not exist "%KITROOT%\kit\python\python.exe" echo Error: Kit python not found & exit /b 1

set "PYTHONPATH=%USDEXT%;%PYTHONPATH%"
set "PATH=%USDEXT%\bin;%KITROOT%\kit;%PATH%"
REM USD resolves its plugin registry (the codecs that read .usdc) relative to this.
set "PXR_PLUGINPATH_NAME=%USDEXT%\pxr\pluginfo"

"%KITROOT%\kit\python\python.exe" %*
endlocal
