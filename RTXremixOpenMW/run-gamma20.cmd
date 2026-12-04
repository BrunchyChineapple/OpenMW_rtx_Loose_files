@echo off
REM Display compensation at 2.0, a notch down from the 2.2 default.
REM See the BRIGHTNESS block near the top of run.cmd for what this is and why it is not a real fix.
set "OPENMW_REMIX_GAMMA=2.0"
call "%~dp0run-legacy.cmd" %*
