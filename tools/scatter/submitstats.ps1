# What OpenMW actually hands to Remix per frame, from its own log.
#
# The question: does the engine submit everything it has loaded, or only what survives culling? That
# decides whether a capture is a picture of the visible scene or of the whole loaded world -- and it
# matters much more for an exterior than for the interior measured so far, because the submitted count
# outdoors is an order of magnitude higher and the exterior capture is the one that will not load.
#
# Reads the scene-submission lines the engine logs every OPENMW_REMIX_SCENE_LOG_FRAMES frames.

param(
    [string]$Log = "$env:USERPROFILE\Documents\My Games\OpenMW\openmw.log"
)

if (-not (Test-Path -LiteralPath $Log)) { throw "no log at $Log" }

Write-Output "=== instances handed over per sample"
$hits = Select-String -LiteralPath $Log -Pattern 'handed over' -ErrorAction SilentlyContinue
if (-not $hits) {
    Write-Output "  (no 'handed over' lines in this log)"
} else {
    $nums = @()
    foreach ($h in $hits) {
        if ($h.Line -match 'handed over\s+([\d,]+)\s+instance') {
            $nums += [int]($matches[1] -replace ',', '')
        }
    }
    if ($nums.Count -gt 0) {
        $stats = $nums | Measure-Object -Minimum -Maximum -Average
        Write-Output ("  {0} samples: min {1:N0}, max {2:N0}, mean {3:N0}" -f $nums.Count, $stats.Minimum, $stats.Maximum, $stats.Average)
    }
    Write-Output "  last 8 lines:"
    foreach ($h in ($hits | Select-Object -Last 8)) {
        Write-Output ("    " + ($h.Line -replace '^\[[^\]]+\]\s*', '').Trim())
    }
}

Write-Output ""
Write-Output "=== culling: how much is rejected before any work"
$cull = Select-String -LiteralPath $Log -Pattern 'cull|rejected|turned away|frustum' -ErrorAction SilentlyContinue
if (-not $cull) {
    Write-Output "  (nothing)"
} else {
    $seen = @{}
    foreach ($c in ($cull | Select-Object -First 400)) {
        $line = ($c.Line -replace '^\[[^\]]+\]\s*', '').Trim()
        $key = $line -replace '\d+', '<n>'
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = 1
        Write-Output "    $line"
        if ($seen.Count -ge 10) { break }
    }
}

Write-Output ""
Write-Output "=== meshes and textures the engine built or cached"
foreach ($pat in @('meshes built', 'builds deferred', 'Remix texture \d+:', 'texture cache', 'mesh cache', 'composite')) {
    $m = Select-String -LiteralPath $Log -Pattern $pat -ErrorAction SilentlyContinue
    $n = ($m | Measure-Object).Count
    Write-Output ("  {0,-28} {1} matching lines" -f $pat, $n)
}

Write-Output ""
Write-Output "=== last scene-summary block"
$scene = Select-String -LiteralPath $Log -Pattern 'Remix scene:' -ErrorAction SilentlyContinue
if ($scene) {
    foreach ($s in ($scene | Select-Object -Last 12)) {
        Write-Output ("    " + ($s.Line -replace '^\[[^\]]+\]\s*', '').Trim())
    }
} else {
    Write-Output "  (none)"
}
