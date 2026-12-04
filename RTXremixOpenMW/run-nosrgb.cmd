@echo off
REM Double-clickable wrapper for a normal run with the display compensation turned OFF.
REM
REM OPENMW_REMIX_GAMMA=1 means raw pass-through: whatever the runtime hands us goes to the framebuffer
REM unmodified. This is the dim, collapsed-midtone image -- and, importantly, it is also the state in
REM which the framebuffer contents measure CORRECT. An external capture taken in this mode looks right.
REM
REM Keep this around. It is the "before" half of the comparison that showed the compensation is masking a
REM loss further down the display path rather than fixing our own data, and it is the mode to use if the
REM real fault is ever found and the compensation needs to come back out.
REM
REM Takes arguments, so run-nosrgb.cmd wedge works.
set "OPENMW_REMIX_GAMMA=1"
call "%~dp0run-legacy.cmd" %*
