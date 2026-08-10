@echo off
rem ---------------------------------------------------------------------------
rem Runs the Release build with Remix presenting to the screen itself.
rem
rem This is the combination an end user gets: Release for the frame time, and
rem Remix's own present because that is the only arrangement in which DLSS
rem Frame Generation reaches the screen. See run-present.cmd for why that is
rem structural -- interpolated frames exist only inside Remix's swapchain, so a
rem host that displays the path tracer's target instead never shows them.
rem
rem Was a byte-identical copy of run-present.cmd, which set no build config and
rem therefore quietly ran RelWithDebInfo despite the name. Now a wrapper, so the
rem two behaviours live in one place each: run-present.cmd owns presentation,
rem run.cmd owns everything else, and this file only chooses the configuration.
rem
rem Forwards every argument, so run-release-present.cmd newgame works.
rem
rem The two configurations differ only in inline expansion -- Release is /O2
rem /Ob2, RelWithDebInfo is /Zi /O2 /Ob1 -- so the only figure this can move is
rem the CPU-side "scene submit". Present and readback are GPU waits. The cost is
rem symbols: a crash here gives addresses rather than function names.
rem ---------------------------------------------------------------------------
setlocal
set "OPENMW_BUILD_CONFIG=Release"
call "%~dp0run-present.cmd" %*
endlocal
