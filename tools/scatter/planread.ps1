# Read meson's own install plan, so the USD 25.11 deploy follows the documented build path rather
# than a guessed file copy.
#
# The merged runtime imports 14 usd_*.dll plus python311.dll at load time, where the previous one
# imported usd*.dll and python310.dll. _output also carries a 211-entry USD plugin resource tree that
# has to match the USD build, or plugin discovery fails at runtime in ways that do not announce
# themselves -- a capture that silently writes nothing, for instance.
#
# meson knows the full mapping; this prints it.

$plan = 'c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\_Comp64Release\meson-info\intro-install_plan.json'
$j = Get-Content -LiteralPath $plan -Raw | ConvertFrom-Json

Write-Output "=== targets"
foreach ($p in $j.targets.PSObject.Properties) {
    $v = $p.Value
    Write-Output ("  {0}" -f (Split-Path $p.Name -Leaf))
    Write-Output ("      -> {0}   tag={1}" -f $v.destination, $v.tag)
}

Write-Output ""
Write-Output "=== install_subdirs (bulk directory copies)"
foreach ($p in $j.install_subdirs.PSObject.Properties) {
    $v = $p.Value
    Write-Output ("  {0}" -f $p.Name)
    Write-Output ("      -> {0}   tag={1}" -f $v.destination, $v.tag)
    if ($v.exclude_dirs) { Write-Output ("      exclude_dirs: {0}" -f ($v.exclude_dirs -join ', ')) }
    if ($v.exclude_files) { Write-Output ("      exclude_files: {0}" -f ($v.exclude_files -join ', ')) }
}

Write-Output ""
Write-Output "=== data entries grouped by destination directory"
$groups = @{}
foreach ($p in $j.data.PSObject.Properties) {
    $dest = Split-Path $p.Value.destination -Parent
    if (-not $groups.ContainsKey($dest)) { $groups[$dest] = New-Object System.Collections.Generic.List[string] }
    $groups[$dest].Add((Split-Path $p.Name -Leaf))
}
foreach ($k in ($groups.Keys | Sort-Object)) {
    Write-Output ("  {0}   ({1} file(s))" -f $k, $groups[$k].Count)
    $groups[$k] | Select-Object -First 8 | ForEach-Object { Write-Output "      $_" }
    if ($groups[$k].Count -gt 8) { Write-Output ("      ... and {0} more" -f ($groups[$k].Count - 8)) }
}
