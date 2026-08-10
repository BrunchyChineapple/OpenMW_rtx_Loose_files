@echo off
REM Materialise the USD 25.11 runtime layout via meson's own install plan.
REM
REM The merged d3d9.dll load-time imports 14 usd_*.dll plus python311.dll, replacing the previous
REM usd*.dll / python310.dll set. The plugin resource tree also changes shape. Guessing that layout
REM risks silent USD plugin-discovery failures, so this uses the documented build path: the 'unit' tag
REM installs the complete USD runtime (DLLs, lib/usd resources, lib/python) which is then mirrored to
REM the deploy folder.
REM
REM Written as a batch file because the chained cmd invocation gets mangled when passed inline.

set "PM_PACKAGES_ROOT=C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\packman-repo"
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d "C:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\_Comp64Release"
meson install --tags unit --only-changed > "%TEMP%\usdinstall.log" 2>&1
echo EXITCODE=%ERRORLEVEL%
