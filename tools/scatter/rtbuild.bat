@echo off
REM Build the dxvk-remix runtime. Batch file rather than an inline chain, because the chained cmd
REM invocation gets mangled by the shell here and a mangled build once produced stale link output.

set "PM_PACKAGES_ROOT=C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\packman-repo"
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d "C:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\_Comp64Release"
ninja src/d3d9/d3d9.dll > "%TEMP%\rtbuild.log" 2>&1
echo EXITCODE=%ERRORLEVEL%
