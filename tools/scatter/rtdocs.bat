@echo off
REM Regenerate RtxOptions.md, the golden file the test_documentation unit test compares against.
REM
REM Needed because the fog port added new options, and that test fails whenever a declared option is missing
REM from the checked-in markdown. Runs locally: the test links the built d3d9.dll and calls its markdown
REM writer, so nothing has to be launched and no game is involved.
REM
REM Batch file for the same reason as rtbuild.bat -- the chained cmd invocation gets mangled by the shell.

set "PM_PACKAGES_ROOT=C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\packman-repo"
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d "C:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\_Comp64Release"
meson test test_documentation --print-errorlogs > "%TEMP%\rtdocs.log" 2>&1
echo EXITCODE=%ERRORLEVEL%
