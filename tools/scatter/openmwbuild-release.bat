@echo off
REM Build openmw's Release configuration, for a feel of what an end user gets.
REM
REM A sibling of openmwbuild.bat rather than a switch on it, for the same reason that file exists: the chained
REM cmd invocation gets mangled when passed inline through the shell, and a mangled build command once produced
REM stale "link complete" output that nearly shipped the previous binary. Leaving the working script untouched
REM is worth a few duplicated lines.
REM
REM Release against RelWithDebInfo is /Ob2 against /Ob1 with the same /O2, so this is a frame-time experiment,
REM not a different build of the game. The cost is symbols: a crash or stall in this configuration gives
REM addresses rather than function names, which is why RelWithDebInfo is run.cmd's default.
REM
REM Read the log, not the exit code -- this prints EXITCODE=0 even when the build failed.

cd /d "C:\rtxgames\Vibe-Reverse-Engineering\openmw\MSVC2022_64_Ninja"
call ActivateMSVC.bat >nul 2>&1
ninja -f build-Release.ninja openmw > "%TEMP%\openmwbuild-release.log" 2>&1
echo EXITCODE=%ERRORLEVEL%
