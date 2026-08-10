# Count how many of a capture's material keys the replacement pack can actually address.
#
# The toolkit composites the pack over a capture by matching prim names, so a material replacement only
# appears if the capture records the material under the name the pack was authored against. Remix's D3D9
# path names a material by its albedo texture hash alone; the API path publishes a richer identity, so
# an OpenMW capture and an MGE-XE-authored pack share no material names at all.
#
# This is the before/after measurement for changing what the API path publishes. The figure to beat is
# the one recorded in remixscene.cpp: 0 of 254 for an OpenMW capture, against 131 of 244 for MGE-XE.

param(
    [Parameter(Mandatory = $true)][string]$Capture
)

$packDir = 'C:\rtxgames\OpenMWRTX'
$packLayers = @('morrowind_pack.usda', 'mod.usda', 'NV_MWRTX_demo.usda')

if (-not (Test-Path -LiteralPath $Capture)) { Write-Output "no such capture: $Capture"; return }

# Capture keys. A .usd crate file is binary, but the mat_<hash> prim names appear as plain ASCII in the
# token table, so a byte scan finds them without needing pxr.
$bytes = [System.IO.File]::ReadAllBytes($Capture)
$text = [System.Text.Encoding]::ASCII.GetString($bytes)
$capKeys = [regex]::Matches($text, 'mat_[0-9A-F]{16}') | ForEach-Object { $_.Value } | Sort-Object -Unique
Write-Output ("capture: {0}" -f (Split-Path -Leaf $Capture))
Write-Output ("  distinct mat_ keys: {0}" -f @($capKeys).Count)

$packKeys = New-Object System.Collections.Generic.HashSet[string]
foreach ($l in $packLayers) {
    $p = Join-Path $packDir $l
    if (-not (Test-Path -LiteralPath $p)) { continue }
    $t = Get-Content -LiteralPath $p -Raw
    $n = 0
    foreach ($m in [regex]::Matches($t, 'mat_[0-9A-F]{16}')) {
        if ($packKeys.Add($m.Value)) { $n++ }
    }
    Write-Output ("  pack layer {0,-24} contributed {1} new keys" -f $l, $n)
}
Write-Output ("  pack distinct mat_ keys: {0}" -f $packKeys.Count)

$hit = @($capKeys | Where-Object { $packKeys.Contains($_) })
Write-Output ""
Write-Output ("=== MATCHED: {0} of {1} capture materials are addressable by the pack" -f @($hit).Count, @($capKeys).Count)
if (@($hit).Count -gt 0) {
    @($hit) | Select-Object -First 10 | ForEach-Object { Write-Output "    $_" }
    if (@($hit).Count -gt 10) { Write-Output ("    ... and {0} more" -f (@($hit).Count - 10)) }
}
