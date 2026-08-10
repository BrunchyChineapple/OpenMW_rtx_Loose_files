# Does the Remix texture cache ever release anything, and does its resident set plateau or climb?
#
# The engine logs, every sample: "textures resident N MiB (peak N MiB) over N identities, N released and
# N materials with them". Every interior sample so far reported 0 released, which the source says is
# correct behaviour rather than a leak -- release is decided on OpenMW freeing the underlying osg::Image,
# and indoors it never does, because the cell stays loaded.
#
# The exterior case was never checked, and it is the one that matters: cells unload as you walk, OSG
# should free those images, and releases should follow. If they do not, the resident set only grows for
# as long as the session runs, which is the shape of the exterior capture running out of memory.
#
# Newly relevant: the texture budget was just raised from 50% to 100% of available VRAM and BLAS/instance
# retention from 1 frame to 4. Both increase residency, so if release is broken this made it worse.
#
# Reports the residency series in order so a plateau can be told from a ramp, and pairs it with the
# camera position so interior samples can be told from exterior ones.

param(
    [string]$Log = "$env:USERPROFILE\Documents\My Games\OpenMW\openmw.log"
)

if (-not (Test-Path -LiteralPath $Log)) { throw "no log at $Log" }

$hits = Select-String -LiteralPath $Log -Pattern 'textures resident' -ErrorAction SilentlyContinue
if (-not $hits) { Write-Output "no residency lines in this log"; exit 0 }

Write-Output ("{0,4} {1,9} {2,9} {3,7} {4,9} {5,9} {6}" -f `
    "#", "resident", "peak", "ids", "released", "mats", "camera / instances")

$i = 0
$prevResident = $null
$anyRelease = $false
foreach ($h in $hits) {
    $i++
    $line = $h.Line
    $resident = if ($line -match 'textures resident (\d+) MiB') { [int]$matches[1] } else { -1 }
    $peak = if ($line -match 'peak (\d+) MiB') { [int]$matches[1] } else { -1 }
    $ids = if ($line -match 'over (\d+) identities') { [int]$matches[1] } else { -1 }
    $rel = if ($line -match '(\d+) released') { [int]$matches[1] } else { -1 }
    $mats = if ($line -match 'and (\d+) materials with them') { [int]$matches[1] } else { -1 }
    $inst = if ($line -match 'handed over (\d+) instances') { $matches[1] } else { "?" }
    $cam = if ($line -match 'camera eye ([-\d.]+), ([-\d.]+), ([-\d.]+)') {
        "{0:N0},{1:N0},{2:N0}" -f [double]$matches[1], [double]$matches[2], [double]$matches[3]
    } else { "?" }

    if ($rel -gt 0) { $anyRelease = $true }
    $delta = ""
    if ($null -ne $prevResident -and $resident -ne $prevResident) {
        $delta = " ({0:+#;-#;0} MiB)" -f ($resident - $prevResident)
    }
    $prevResident = $resident

    Write-Output ("{0,4} {1,9} {2,9} {3,7} {4,9} {5,9} inst={6,-6} eye={7}{8}" -f `
        $i, $resident, $peak, $ids, $rel, $mats, $inst, $cam, $delta)
}

Write-Output ""
$first = $hits | Select-Object -First 1
$last = $hits | Select-Object -Last 1
$firstR = if ($first.Line -match 'textures resident (\d+) MiB') { [int]$matches[1] } else { 0 }
$lastR = if ($last.Line -match 'textures resident (\d+) MiB') { [int]$matches[1] } else { 0 }
$lastPeak = if ($last.Line -match 'peak (\d+) MiB') { [int]$matches[1] } else { 0 }

Write-Output ("samples: {0}   first resident: {1} MiB   last: {2} MiB   peak: {3} MiB" -f `
    $hits.Count, $firstR, $lastR, $lastPeak)

if (-not $anyRelease) {
    Write-Output ""
    Write-Output "NO releases in this log."
    Write-Output "  Expected for an interior-only session: release is gated on OpenMW freeing the osg::Image,"
    Write-Output "  and a loaded cell keeps its images alive."
    Write-Output "  NOT expected if this session walked an exterior across cell boundaries -- that should free"
    Write-Output "  images and drive releases. If resident also rose steadily above, the release path is not"
    Write-Output "  keeping up and an exterior capture would accumulate everything ever seen."
} else {
    Write-Output ""
    Write-Output "Releases observed -- the release path does fire, so residency is being reclaimed."
}

if ($lastPeak -gt 0 -and $lastR -lt $lastPeak) {
    Write-Output ("Resident is below peak ({0} < {1} MiB), which means memory was reclaimed at some point." -f $lastR, $lastPeak)
}
