@echo off
rem ---------------------------------------------------------------------------
rem Runs the Release build instead of RelWithDebInfo. Forwards every argument, so
rem run-release.cmd newgame, run-release.cmd geohash and so on all work.
rem
rem The two configurations differ only in inline expansion -- Release is
rem /O2 /Ob2, RelWithDebInfo is /Zi /O2 /Ob1 -- so this is a frame-time
rem comparison, not a different game. The cost of running it is that a crash
rem gives no usable stack, which is why RelWithDebInfo stays the default.
rem
rem Compare at a fixed camera: the CPU-side "scene submit" figure is the only
rem part inlining can move. Present and readback are GPU waits and will not
rem change.
rem ---------------------------------------------------------------------------
set "OPENMW_REMIX_PRESENT=1"

set "VK_LOADER_LAYERS_DISABLE=~implicit~"

set "OPENMW_REMIX_READBACK=0"

setlocal
set "OPENMW_BUILD_CONFIG=Release"
call "%~dp0run-legacy.cmd" %*
endlocal
