@echo off
setlocal
rem ---------------------------------------------------------------------------
rem Launches OpenMW through its own openmw-launcher.exe with the Remix
rem integration active.
rem
rem This works because the launcher starts the game with
rem QProcess::startDetached(program, arguments) -- the static overload, which
rem takes no environment block, so the child inherits this script's environment
rem wholesale. Every OPENMW_REMIX_* and DXVK_* variable set below therefore
rem reaches openmw.exe without the launcher knowing anything about them.
rem
rem The working directory is set to the build output because openmw.cfg carries
rem a relative "resources=./resources". The config *chain* does not depend on
rem the working directory -- Files::WindowsPath::getLocalPath returns the
rem executable's own directory -- so this is only about resolving that one
rem relative path.
rem
rem Usage:  run-launcher.cmd [RelWithDebInfo|Release]      (default RelWithDebInfo)
rem ---------------------------------------------------------------------------

set "ROOT=%~dp0.."
set "CONFIG=%~1"
if "%CONFIG%"=="" set "CONFIG=RelWithDebInfo"

set "BINDIR=%ROOT%\openmw\MSVC2022_64_Ninja\%CONFIG%"
set "LAUNCHER=%BINDIR%\openmw-launcher.exe"
set "OPENMW_REMIX_DLL=%ROOT%\remixplusclean_numos3\dxvk-remix\_output\d3d9.dll"

if not exist "%LAUNCHER%" echo Error: %LAUNCHER% not found -- build the %CONFIG% configuration first & exit /b 1
if not exist "%OPENMW_REMIX_DLL%" echo Error: Remix runtime not found -- run build-remix.cmd release _Comp64Release & exit /b 1

rem Same variables run.cmd sets, so a launcher session and a run.cmd session
rem are the same session in every respect that matters.
set "OPENMW_REMIX=1"
set "DXVK_LOG_NO_DOUBLE_PRINT_STDERR=1"
set "DXVK_LOG_LEVEL=info"
set "DXVK_RTX_CONFIG_FILE=%~dp0rtx.conf"
if "%OPENMW_REMIX_READBACK%"=="" set "OPENMW_REMIX_READBACK=1"
if "%OPENMW_REMIX_GAMMA%"=="" set "OPENMW_REMIX_GAMMA=1"
if "%OPENMW_REMIX_UI%"=="" set "OPENMW_REMIX_UI=0"

echo Remix path tracing, launched via openmw-launcher
echo   configuration : %CONFIG%
echo   launcher      : %LAUNCHER%
echo   runtime       : %OPENMW_REMIX_DLL%
echo   settings      : %~dp0rtx.conf and user.conf
echo   load order    : edit in the launcher, or in "%%USERPROFILE%%\Documents\My Games\OpenMW\openmw.cfg"
echo.
echo Remix options are environment variables and so are not visible in the
echo launcher's Settings tab. Change them at the top of this script.
echo.

cd /d "%BINDIR%"
start "" "%LAUNCHER%"

endlocal
