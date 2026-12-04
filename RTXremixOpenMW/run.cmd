@echo off
if "%~1"=="" goto play
if /i "%~1"=="-Prepare" goto play
call "%~dp0run-legacy.cmd" %*
exit /b %ERRORLEVEL%
:play
call "%~dp0Play OpenMW.cmd" %*
exit /b %ERRORLEVEL%
