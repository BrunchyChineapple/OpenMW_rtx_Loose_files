@echo off
REM Smoke test for slice step 1: does the Remix runtime load and Startup() succeed inside OpenMW?
REM
REM Launches OpenMW with the Remix backend requested, gives it time to reach the main menu, then
REM kills it and prints the Remix lines from openmw.log. Nothing is rendered through Remix yet, so
REM the game should look and behave exactly as it does without the backend -- that is the point:
REM initialising the runtime must not disturb normal rendering.
REM
REM OPENMW_REMIX_DLL points straight at the build tree's _output so the runtime's sibling DLLs
REM (DLSS, NRD, NRC, USD, ...) resolve from their own directory via LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR.
REM No copying required.

setlocal
set "ROOT=%~dp0.."
set "EXE=%ROOT%\openmw\MSVC2022_64_Ninja\RelWithDebInfo\openmw.exe"
set "OPENMW_REMIX=1"
set "OPENMW_REMIX_DLL=%ROOT%\remixplusclean_numos3\dxvk-remix\_output\d3d9.dll"

if not exist "%EXE%" echo Error: %EXE% not found & exit /b 1
if not exist "%OPENMW_REMIX_DLL%" echo Error: Remix runtime not found at %OPENMW_REMIX_DLL% & exit /b 1

echo Runtime : %OPENMW_REMIX_DLL%
echo Exe     : %EXE%
echo.
echo Launching for %1 seconds...

set "SECS=%~1"
if "%SECS%"=="" set "SECS=30"

start "" "%EXE%"
timeout /t %SECS% /nobreak > nul
taskkill /IM openmw.exe /F > nul 2>&1

echo.
echo --- Remix lines from openmw.log ---
findstr /C:"Remix" "%USERPROFILE%\Documents\My Games\OpenMW\openmw.log"
echo --- end ---
exit /b 0
