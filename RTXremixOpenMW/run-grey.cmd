@echo off
REM Double-clickable wrapper for "run.cmd grey".
REM
REM Flat 0.5 mid grey. Worth a look after the white test: white can survive a transfer-function error
REM almost unchanged, because both the linear and the sRGB curve put 1.0 at 1.0. Mid grey is where they
REM diverge most -- linear 0.5 shown as if it were sRGB reads as roughly 0.21.
REM
REM Load a save; the composite does not run at the main menu.
call "%~dp0run-legacy.cmd" grey
