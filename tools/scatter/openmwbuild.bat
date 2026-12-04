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
REM Builds the DEFAULT target, deliberately NOT `openmw`.
REM
REM Naming the openmw target builds one binary and leaves the other ten alone. Harmless until a key is added
REM to files/settings-default.cfg: that regenerates defaults.bin, and Settings::Manager::load ends by throwing
REM "Default setting [...] is not initialized" for any key it finds there which the binary does not declare.
REM Every binary that calls that loader and was built before the key then aborts at startup --
REM openmw-launcher among them, at maindialog.cpp:443. That is the real cause of the launcher failing to open
REM on 2026-08-14, and building only openmw is what hid it. The tools that never load settings (esmtool,
REM niftest, bsatool) are unaffected either way, so the only cost of the default target is link time.
ninja -f build-RelWithDebInfo.ninja > "%TEMP%\openmwbuild.log" 2>&1
REM The trailing %% was missing here, so this echoed the literal token and the batch file exited with
REM echo's own code instead of ninja's -- a successful build reported exit 1 and a failed one would have
REM reported 0. Same defect rtbuild.bat had. Capture the code before anything else can clobber it.
set "OPENMWBUILD_RC=%ERRORLEVEL%"
echo EXITCODE=%OPENMWBUILD_RC%
REM Still read %TEMP%\openmwbuild.log rather than trusting this: check for FAILED, and check that
REM RelWithDebInfo\openmw.exe actually moved.
exit /b %OPENMWBUILD_RC%%
