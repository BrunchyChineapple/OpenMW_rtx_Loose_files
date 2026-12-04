@echo off
rem ---------------------------------------------------------------------------
rem Renders at 1920x1080 instead of the window's 3840x2160, to measure how much
rem of the frame is the readback round trip rather than actual rendering.
rem
rem The readback is resolution-bound: it copies the rendered image out of VRAM to
rem system memory and uploads it back every frame. At 3840x2160 that is 31.6 MB
rem each way, 63.2 MB per frame. At 1920x1080 it is 7.9 MB each way, 15.8 MB --
rem exactly a quarter.
rem
rem So compare the SAME spot between run.cmd and this. Path tracing cost falls
rem roughly with pixel count too, but the three readback figures in the frame log
rem -- readback lock, readback copy, upload CPU->GPU -- should fall by about 4x
rem specifically, and how much of the total goes with them is the answer.
rem
rem Note: the Remix developer menu is clipped when the render size and the window
rem size differ, because ImGui measures against the window and draws into the
rem render target. Expected, and only affects this measurement run.
rem ---------------------------------------------------------------------------
setlocal
set "OPENMW_REMIX_WINDOW_SIZE=1920x1080"
call "%~dp0run-legacy.cmd" %*
endlocal
