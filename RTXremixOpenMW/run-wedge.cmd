@echo off
REM Double-clickable wrapper for "run.cmd wedge".
REM
REM Five bands across the screen, black to white, left to right: 0.0, 0.25, 0.5, 0.75, 1.0.
REM
REM This separates two faults that look the same in a photograph. If every band is darker by roughly
REM the same proportion, the frame is being scaled on the way to the display. If the bands bunch up
REM toward black while white stays put, a transfer function is being applied that should not be --
REM writing linear values where sRGB is expected maps 0.5 to about 0.21, which reads as dim and washed
REM out at the same time.
REM
REM Load a save; the composite does not run at the main menu.
call "%~dp0run-legacy.cmd" wedge
