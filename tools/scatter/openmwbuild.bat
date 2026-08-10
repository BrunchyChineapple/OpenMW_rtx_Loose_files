@echo off
REM Build openmw after merging upstream master.
REM
REM Written as a batch file because the chained cmd invocation gets mangled when passed inline through
REM the shell here, and a mangled build command once produced stale "link complete" output that nearly
REM shipped the previous binary.
REM
REM 95 upstream commits came in, including a move of the fog component from nifosg to sceneutil, so this
REM is expected to recompile a large portion of the tree rather than being incremental.

cd /d "C:\rtxgames\Vibe-Reverse-Engineering\openmw\MSVC2022_64_Ninja"
call ActivateMSVC.bat >nul 2>&1
ninja -f build-RelWithDebInfo.ninja openmw > "%TEMP%\openmwbuild.log" 2>&1
echo EXITCODE=%ERRORLEVEL%
