# Confirm the exclusion actually happened and left the pack coherent.
#
# Two things could go wrong quietly. A base texture could be gone while its normal map stayed, which would
# put a map into the install with nothing to attach to. And a Seyda Neen texture could still be sitting in
# the pack, which is the whole thing this was meant to prevent.

$pack = (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) '00 core\Textures')
$moved = (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) '00 core\_excluded_seyda_neen')
$list = 'c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\scatter\seyda_land_textures.txt'

$exclude = @(Get-Content -LiteralPath $list | Where-Object { $_.Trim() -ne '' } | ForEach-Object { $_.Trim().ToLower() })

function Base-Stem([string]$stem) {
    $low = $stem.ToLower()
    foreach ($s in @('_diffusespec', '_spec', '_nh', '_n', '_g', '_e')) {
        if ($low.EndsWith($s)) { return $low.Substring(0, $low.Length - $s.Length) }
    }
    return $low
}

$packFiles = @(Get-ChildItem -LiteralPath $pack -Recurse -File -Filter *.dds -ErrorAction SilentlyContinue)
$movedFiles = @(Get-ChildItem -LiteralPath $moved -Recurse -File -Filter *.dds -ErrorAction SilentlyContinue)

Write-Output ("pack now:  {0} files, {1:N1} MiB" -f $packFiles.Count, (($packFiles | Measure-Object -Sum Length).Sum / 1MB))
Write-Output ("moved out: {0} files, {1:N1} MiB" -f $movedFiles.Count, (($movedFiles | Measure-Object -Sum Length).Sum / 1MB))
Write-Output ''

# Nothing from the Seyda Neen set may remain.
$leaks = @($packFiles | Where-Object { $exclude -contains (Base-Stem $_.BaseName) })
Write-Output ("Seyda Neen textures still in the pack: {0}" -f $leaks.Count)
$leaks | ForEach-Object { Write-Output ("   ! {0}" -f $_.Name) }
Write-Output ''

# Every remaining map should still have its base texture beside it.
$stems = New-Object 'System.Collections.Generic.HashSet[string]'
foreach ($f in $packFiles) { [void]$stems.Add($f.BaseName.ToLower()) }

$orphans = @()
foreach ($f in $packFiles) {
    $b = Base-Stem $f.BaseName
    if ($b -ne $f.BaseName.ToLower() -and -not $stems.Contains($b)) { $orphans += $f }
}
Write-Output ("maps left without their base texture: {0}" -f $orphans.Count)
$orphans | Select-Object -First 12 | ForEach-Object { Write-Output ("   ? {0}" -f $_.Name) }
Write-Output ''

# What the pack will contribute to the terrain normal path, which only reads uncompressed or BC data it can
# upload -- worth a count now that terrain normals are actually wired up.
$normals = @($packFiles | Where-Object { $_.BaseName.ToLower().EndsWith('_nh') -or $_.BaseName.ToLower().EndsWith('_n') })
Write-Output ("normal maps shipping to the install: {0}" -f $normals.Count)
$specs = @($packFiles | Where-Object { $_.BaseName.ToLower().EndsWith('_spec') })
Write-Output ("specular maps shipping to the install: {0}" -f $specs.Count)
