@echo off
REM Attempts a local build of the Remix runtime (d3d9.dll, x64 only).
REM
REM Context: the sister project (RTXremixMW) treats d3d9.dll as CI-only because local builds
REM caused capture issues there. Captures matter far less for the OpenMW work, and a local
REM runtime tightens the iteration loop a lot, so this is an explicit experiment.
REM
REM Requires MSVC on PATH -- meson needs cl.exe. vswhere lives with the VS Installer.

setlocal
set "REMIX=%~dp0..\remixplusclean_numos3\dxvk-remix"
if not exist "%REMIX%\meson.build" (
    echo Error: no meson.build at %REMIX%
    exit /b 1
)

REM Redirect NVIDIA packman's cache away from the default C:\packman-repo.
REM
REM The default root is unusable on this machine: C:\packman-repo\chk\rtx-remix-fonts\2 has an ACL
REM that denies the interactive user even READ_CONTROL, so packman cannot write its .packman.redirect
REM there and falls back to collision copies (2+c1 .. 2+c57 had accumulated). Repairing that ACL needs
REM an elevated token, which a normal shell does not have under UAC even for an admin account.
REM
REM packmanconf.py honours PM_PACKAGES_ROOT, so a project-local root sidesteps the problem entirely
REM with no elevation and no change to shared machine state. Do not "fix" this by reverting to the
REM default root.
set "PM_PACKAGES_ROOT=%~dp0packman-repo"
if not exist "%PM_PACKAGES_ROOT%" mkdir "%PM_PACKAGES_ROOT%"

set "PATH=C:\Program Files (x86)\Microsoft Visual Studio\Installer;%PATH%"
for /f "usebackq tokens=*" %%i in (`vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSPATH=%%i"
if not defined VSPATH (
    echo Error: could not locate a VS installation with the C++ toolchain.
    exit /b 1
)
call "%VSPATH%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1

cd /d "%REMIX%" || exit /b 1

REM PerformBuild has four mandatory params (Backend, BuildFlavour, BuildSubDir, EnableTracy).
REM Omitting any of them makes PowerShell prompt interactively and hang, so always pass all four.
REM Values mirror build_dxvk_all_ninja.ps1. -NonInteractive turns a missed param into an error
REM rather than a hang.
set "FLAVOUR=%~1"
if "%FLAVOUR%"=="" set "FLAVOUR=release"
set "SUBDIR=%~2"
if "%SUBDIR%"=="" set "SUBDIR=_Comp64Release"

echo Configuring and building Remix runtime (x64) flavour=%FLAVOUR% subdir=%SUBDIR%
powershell -NonInteractive -ExecutionPolicy Bypass -Command ". .\build_dxvk.ps1 -Backend ninja -BuildFlavour %FLAVOUR% -BuildSubDir %SUBDIR% -EnableTracy false"
set RC=%ERRORLEVEL%
echo.
echo build_dxvk.ps1 exit code: %RC%
exit /b %RC%
