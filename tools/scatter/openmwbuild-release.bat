@echo off
REM Build openmw's Release configuration, for a feel of what an end user gets.
REM
REM A sibling of openmwbuild.bat rather than a switch on it, for the same reason that file exists: the chained
REM cmd invocation gets mangled when passed inline through the shell, and a mangled build command once produced
REM stale "link complete" output that nearly shipped the previous binary.
REM
REM Release against RelWithDebInfo is /Ob2 against /Ob1 with the same /O2, so this is a frame-time experiment,
REM not a different build of the game. The cost is symbols: a crash or stall in this configuration gives
REM addresses rather than function names, which is why RelWithDebInfo is run.cmd's default.
REM
REM Builds the DEFAULT target, deliberately NOT `openmw`. This file named the single target until
REM 2026-08-17 and so carried the launcher defect openmwbuild.bat already documents: a key added to
REM files/settings-default.cfg regenerates defaults.bin, and Settings::Manager::load then throws
REM "Default setting [...] is not initialized" in every binary built before that key. openmw-launcher
REM aborts at maindialog.cpp:443, which is exactly how a Release run appears broken while openmw.exe
REM itself is fine. The Release tree's binaries were four days older than its openmw.exe when this was found.
REM
REM Read the log rather than trusting the code alone, and check that Release\openmw.exe actually moved.
cd /d "C:\rtxgames\Vibe-Reverse-Engineering\openmw\MSVC2022_64_Ninja"
call ActivateMSVC.bat >nul 2>&1
ninja -f build-Release.ninja > "%TEMP%\openmwbuild-release.log" 2>&1
REM Captured before anything else can clobber it. The trailing %% was missing here as well, so this echoed
REM the literal token and exited with echo's own status instead of ninja's -- a failed build reported 0.
set "RELBUILD_RC=%ERRORLEVEL%"
echo EXITCODE=%RELBUILD_RC%
exit /b %RELBUILD_RC%
