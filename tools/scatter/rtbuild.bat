@echo off
setlocal enabledelayedexpansion
REM Build the dxvk-remix runtime. Batch file rather than an inline chain, because the chained cmd
REM invocation gets mangled by the shell here and a mangled build once produced stale link output.
set "PM_PACKAGES_ROOT=C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\packman-repo"
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d "C:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\_Comp64Release"

REM Ninja has to be run more than once, and this is not a workaround for flakiness -- it is how this
REM build graph is shaped. "Generating src/dxvk/rtx_shaders with a custom command" produces files that
REM the rest of the graph depends on, so the first invocation reaches that step, regenerates the shader
REM set, and then exits *successfully* without relinking, because the work it just created was not in
REM the graph when it started. Exit code 0, log ending mid-shader-stage, d3d9.dll untouched.
REM
REM That cost several 220-second waits followed by a manual re-run before it was handled here. The loop
REM below runs until ninja reports nothing left to do, which is the only honest "finished" signal, and
REM stops early on a real compile or link error rather than burning passes on it.
REM
REM Each pass keeps its own log so a failure in pass 1 is still readable after pass 2 overwrites the
REM main one. %TEMP%\rtbuild.log is always the last pass, which is what the caller reads.
set "RTBUILD_RC=1"
for /L %%i in (1,1,5) do (
  echo PASS %%i ...
  ninja src/d3d9/d3d9.dll > "%TEMP%\rtbuild.log" 2>&1
  set "RTBUILD_RC=!ERRORLEVEL!"
  copy /y "%TEMP%\rtbuild.log" "%TEMP%\rtbuild.pass%%i.log" >nul 2>&1

  findstr /R /C:"FAILED:" /C:"error LNK" /C:"error C[0-9][0-9]" "%TEMP%\rtbuild.log" >nul 2>&1
  if !errorlevel! EQU 0 (
    echo PASS %%i: compile or link error -- stopping, read %%TEMP%%\rtbuild.log
    goto :done
  )

  REM "no work to do" is NOT the terminating signal here, and using it burned all five passes every
  REM time. `Generating version.h` and `Generating src/dxvk/rtx_shaders` are unconditional rules, so
  REM ninja always has those two to do and never reports itself idle. A settled pass is one that did no
  REM compiling and no linking -- log is nothing but those generator lines, about 170 bytes.
  findstr /R /C:"Linking" /C:"Building CXX" /C:"Compiling" "%TEMP%\rtbuild.log" >nul 2>&1
  if !errorlevel! NEQ 0 (
    echo PASS %%i: no compile or link work left -- done
    goto :done
  )

  echo PASS %%i: did real work, re-running to catch what it generated
)
echo Exhausted 5 passes without reaching a settled state; treat this as a failure.

:done
echo EXITCODE=!RTBUILD_RC!
REM The timestamp on _Comp64Release\src\d3d9\d3d9.dll is still the check that matters. If it did not
REM move, the build did not produce anything, whatever the exit code says.
exit /b !RTBUILD_RC!
