@echo off
REM Fetches OpenMW's prebuilt Windows dependency bundle (vcpkg 2026-02-24) and Qt 6.6.3,
REM then runs CMake configure for a Ninja multi-config build.
REM
REM 7-Zip and Git's bash are installed on this machine but not on PATH, so prepend them.
REM The upstream script refuses to run from a path containing spaces; the workspace path is clean.
REM
REM Usage: setup-deps.cmd            (full run)
REM        setup-deps.cmd -d -e      (skip download check + extraction, re-configure only)

REM vswhere.exe ships with the VS Installer, not the VS toolchain, and is not on PATH either.
REM The script's MSVC activation step (CI/ActivateMSVC.ps1) requires it.

setlocal
set "PATH=C:\Program Files\7-Zip;C:\Program Files\Git\bin;C:\Program Files (x86)\Microsoft Visual Studio\Installer;%PATH%"
cd /d "%~dp0..\openmw" || exit /b 1

echo Running OpenMW dependency setup (VS2022, Win64, Ninja multi-config, Release)...
bash CI/before_script.msvc.sh -v 2022 -p Win64 -N -c Release -V %*
set RC=%ERRORLEVEL%
echo.
echo before_script.msvc.sh exit code: %RC%
exit /b %RC%
