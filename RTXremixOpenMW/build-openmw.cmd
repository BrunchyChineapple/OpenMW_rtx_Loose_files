@echo off
REM Builds OpenMW from the Ninja multi-config tree produced by setup-deps.cmd.
REM
REM Config defaults to RelWithDebInfo: Release enables LTO, which roughly doubles link time
REM for no benefit during development, and Debug is too slow to play-test.
REM
REM Usage: build-openmw.cmd                  (RelWithDebInfo, all targets)
REM        build-openmw.cmd Release          (pick a config)
REM        build-openmw.cmd RelWithDebInfo openmw   (pick config + single target)

setlocal
set "CONFIG=%~1"
if "%CONFIG%"=="" set "CONFIG=RelWithDebInfo"
set "TARGET=%~2"

set "BUILDDIR=%~dp0..\openmw\MSVC2022_64_Ninja"
if not exist "%BUILDDIR%\build-%CONFIG%.ninja" (
    echo Error: no build-%CONFIG%.ninja in %BUILDDIR%
    echo Run setup-deps.cmd first, or pass a valid config ^(Debug/Release/RelWithDebInfo^).
    exit /b 1
)

cd /d "%BUILDDIR%" || exit /b 1

REM ActivateMSVC.bat needs vswhere, which lives with the VS Installer and is not on PATH.
set "PATH=C:\Program Files (x86)\Microsoft Visual Studio\Installer;%PATH%"
call ActivateMSVC.bat || exit /b 1

echo Building OpenMW config=%CONFIG% target=%TARGET%
ninja -f build-%CONFIG%.ninja %TARGET%
set RC=%ERRORLEVEL%
echo.
echo ninja exit code: %RC%
exit /b %RC%
