# Deploy the USD 25.11 / Python 3.11 runtime alongside the merged d3d9.dll.
#
# The merged runtime load-time imports 14 usd_*.dll plus python311.dll, where the previous one imported
# usd*.dll and python310.dll. Because the names differ, the new set is additive and the old set stays
# on disk untouched -- rollback remains a single copy of the preserved d3d9.dll.
#
# The one thing that is not additive is the plugin resource tree. _output\usd holds the old USD's
# plugInfo.json files, which name the old libraries; leaving them mixed with 25.11's tree risks plugin
# discovery resolving to something that no longer exists, and USD fails that quietly -- a capture that
# writes nothing rather than an error. So the old tree is moved aside rather than merged.
#
# Layout comes from meson's own install plan (intro-install_plan.json), not guesswork:
#   lib\*.dll and bin\*.dll  -> next to d3d9.dll
#   lib\usd                  -> <deploy>\usd          (stock plugin resources)
#   lib\python               -> <deploy>\python
#   src\usd-plugins\*        -> <deploy>\usd\plugins\<Name>\  (per scripts-common\install_usd_plugins.bat)
#
# meson install --tags unit would have done this, but it forces a rebuild of the unit tests and
# test_graph_usd_parser.exe does not link in this fork (10 unresolved D3D9DeviceEx symbols), which is
# pre-existing and unrelated to the merge.

param([switch]$Apply)

$repo = 'c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix'
$build = "$repo\_Comp64Release"
$deploy = "$repo\_output"
$usdRoot = "$repo\external\usd_stock_x64\release"
$pyDll = 'C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\packman-repo\chk\python\3.11.10+nv1-windows-x86_64\python311.dll'

$mode = if ($Apply) { 'APPLY' } else { 'DRY RUN' }
Write-Output "mode: $mode"
Write-Output ""

# ---- sanity
$missing = @()
foreach ($p in @("$usdRoot\lib", "$usdRoot\bin", "$usdRoot\lib\usd", "$usdRoot\lib\python", $pyDll,
                 "$build\src\d3d9\d3d9.dll", $deploy)) {
    if (-not (Test-Path -LiteralPath $p)) { $missing += $p }
}
if ($missing.Count -gt 0) {
    Write-Output "ABORT - missing prerequisites:"
    $missing | ForEach-Object { Write-Output "    $_" }
    return
}

$libDlls = @(Get-ChildItem -LiteralPath "$usdRoot\lib" -File -Filter *.dll)
$binDlls = @(Get-ChildItem -LiteralPath "$usdRoot\bin" -File -Filter *.dll)
Write-Output "=== planned"
Write-Output "  lib dlls          : $($libDlls.Count)"
Write-Output "  bin dlls          : $($binDlls.Count)"
Write-Output "  python311.dll     : 1"
Write-Output "  usd tree          : $(@(Get-ChildItem -LiteralPath "$usdRoot\lib\usd" -Recurse -File).Count) files"
Write-Output "  python tree       : $(@(Get-ChildItem -LiteralPath "$usdRoot\lib\python" -Recurse -File).Count) files"
Write-Output "  runtime binaries  : d3d9.dll, RemixParticleSystem.dll, RemixCategories.dll"
Write-Output ""

if (-not $Apply) {
    Write-Output "Nothing written. Re-run with -Apply."
    return
}

# ---- 1. move the old plugin resource tree aside
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if (Test-Path -LiteralPath "$deploy\usd") {
    $aside = "$deploy\usd.py310-$stamp"
    Move-Item -LiteralPath "$deploy\usd" -Destination $aside -Force
    Write-Output "old usd tree moved aside -> $(Split-Path -Leaf $aside)"
}

# ---- 2. USD libraries and third-party deps
Copy-Item -Path "$usdRoot\lib\*.dll" -Destination $deploy -Force
Copy-Item -Path "$usdRoot\bin\*.dll" -Destination $deploy -Force
Copy-Item -LiteralPath $pyDll -Destination $deploy -Force
Write-Output "copied $($libDlls.Count + $binDlls.Count) usd/dep dlls + python311.dll"

# ---- 3. plugin resource trees
Copy-Item -LiteralPath "$usdRoot\lib\usd" -Destination "$deploy\usd" -Recurse -Force
if (Test-Path -LiteralPath "$deploy\python") { Remove-Item -LiteralPath "$deploy\python" -Recurse -Force }
Copy-Item -LiteralPath "$usdRoot\lib\python" -Destination "$deploy\python" -Recurse -Force
Write-Output "copied usd\ and python\ resource trees"

# ---- 4. our own USD plugins, via the project's own script
$env:MESON_BUILD_ROOT = $build
cmd /c "`"$repo\scripts-common\install_usd_plugins.bat`" `"$deploy`"" | Out-Null
Write-Output "ran install_usd_plugins.bat -> $deploy\usd\plugins"

# ---- 5. runtime binaries
Copy-Item -LiteralPath "$build\src\d3d9\d3d9.dll" -Destination "$deploy\d3d9.dll" -Force
foreach ($n in @('RemixParticleSystem.dll', 'RemixCategories.dll')) {
    $src = Get-ChildItem -LiteralPath $build -Recurse -File -Filter $n -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($src) { Copy-Item -LiteralPath $src.FullName -Destination "$deploy\$n" -Force; Write-Output "  deployed $n" }
}
Write-Output "deployed d3d9.dll"

# ---- 6. verify every load-time import is present
Write-Output ""
Write-Output "=== verification: load-time imports resolvable in the deploy folder"
$imports = @('usd_ar.dll', 'usd_arch.dll', 'usd_gf.dll', 'usd_sdf.dll', 'usd_tf.dll', 'usd_usd.dll',
             'usd_usdLux.dll', 'usd_usdGeom.dll', 'usd_usdRender.dll', 'usd_usdShade.dll',
             'usd_usdSkel.dll', 'usd_vt.dll', 'usd_python.dll', 'usd_plug.dll', 'python311.dll')
$bad = 0
foreach ($i in $imports) {
    $ok = Test-Path -LiteralPath "$deploy\$i"
    if (-not $ok) { $bad++ }
    Write-Output ("  {0,-22} {1}" -f $i, $(if ($ok) { 'present' } else { '*** MISSING ***' }))
}
Write-Output ""
Write-Output "  RESULT: $(if ($bad -eq 0) { 'all 15 load-time imports satisfied' } else { "$bad MISSING - the game will fail to start" })"
