@echo off
REM Display compensation at 1.8, two notches down from the 2.2 default.
REM
REM Worth reaching for, not just a smaller number: 2.2 is the exponent a full extra sRGB decode would
REM need, and it came out too bright. If a value nearer 1.8 or 1.6 is what actually looks right, then
REM whatever is dimming the frame is probably not a transfer function at all, which points the hunt
REM somewhere quite different.
set "OPENMW_REMIX_GAMMA=1.5"
call "%~dp0run-legacy.cmd" %*
