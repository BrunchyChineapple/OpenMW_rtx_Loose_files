# Is the mesh cache growing without bound, and if so at what rate?
#
# 393,689 cached meshes after a long run, against 72,198 after a short one, is either a cache that legitimately
# holds a big loaded world or a cache that never catches up with its own garbage. The two look identical in a
# single sample and are told apart by the trend: a legitimate population plateaus when the world stops
# growing, whereas a leak climbs for as long as the session runs.
#
# The suspected mechanism is an asymmetry between the two ceilings. Builds are now allowed 512 a frame and
# destroys 64. Anything that supersedes a mesh every frame -- an animated drawable, whose vertices change, so
# it fails the identity memo's modified-count gate and re-hashes -- produces one dead mesh per frame each.
# If that production rate exceeds 64 a frame, the surplus can never be retired.

param(
    [string]$Log = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\OpenMW\openmw.log')
)

$rows = @()
foreach ($line in Get-Content -LiteralPath $Log) {
    if ($line -notmatch 'Remix scene: handed over') { continue }
    $cached = if ($line -match 'from (\d+) cached meshes') { [int]$matches[1] } else { continue }
    $built = if ($line -match ', (\d+) BUILT THIS FRAME') { [int]$matches[1] } else { -1 }
    $shared = if ($line -match '\((\d+) geometries shared') { [int]$matches[1] } else { -1 }
    $inst = if ($line -match 'handed over (\d+) instances') { [int]$matches[1] } else { -1 }
    $rows += [pscustomobject]@{ Cached = $cached; Built = $built; Shared = $shared; Instances = $inst }
}

Write-Output "samples: $($rows.Count)"
Write-Output ''
Write-Output ("{0,10} {1,8} {2,10} {3,10}  {4}" -f 'cached', 'built', 'shared', 'instances', 'delta cached')
Write-Output ('-' * 62)
$prev = $null
foreach ($r in $rows) {
    $delta = if ($prev -ne $null) { $r.Cached - $prev } else { 0 }
    Write-Output ("{0,10:N0} {1,8} {2,10:N0} {3,10:N0}  {4,12:N0}" -f $r.Cached, $r.Built, $r.Shared, $r.Instances, $delta)
    $prev = $r.Cached
}

Write-Output ''
$climbs = 0
$prev = $null
foreach ($r in $rows) {
    if ($prev -ne $null -and $r.Cached -gt $prev) { $climbs++ }
    $prev = $r.Cached
}
Write-Output "reports where the cache grew: $climbs of $([Math]::Max(1, $rows.Count - 1))"
Write-Output "peak cached: $(($rows | Measure-Object -Maximum Cached).Maximum)"
Write-Output ''
Write-Output "A cache that plateaus is a population. One that grows at every sample is a backlog, and the"
Write-Output "destroy ceiling is the thing that would cause it."
