# Where the Remix runtime's VRAM goes, from the engine's own allocator-reported breakdown.
#
# Why this is the right instrument. The toolkit's viewport renders through HdRemix, which is the same
# Remix runtime the game uses. The game already logs a per-category VRAM breakdown measured by the
# runtime's allocator rather than estimated, so reading it for the same interior tells us what that
# runtime spends on fixed pools for this scene -- and fixed pools are what a content-independent
# footprint has to be made of.
#
# The most useful figure is not in the list: driver-allocated minus allocator-allocated is everything
# outside the runtime's own allocator, which is DLSS/NGX working memory, raytracing pipeline state,
# bindless descriptor pools and the neural radiance cache. That residual is computed here.

param(
    [string]$Log = "$env:USERPROFILE\Documents\My Games\OpenMW\openmw.log"
)

if (-not (Test-Path -LiteralPath $Log)) { throw "no log at $Log" }

$hits = Select-String -LiteralPath $Log -Pattern 'Remix VRAM:' -ErrorAction SilentlyContinue
if (-not $hits) {
    Write-Output "No 'Remix VRAM:' lines in $Log."
    Write-Output "They are emitted every OPENMW_REMIX_SCENE_LOG_FRAMES frames, so play for a few seconds."
    exit 0
}

Write-Output "$($hits.Count) VRAM samples"
Write-Output ""
$fmt = "{0,7} {1,7} {2,7} {3,7} {4,7} {5,7} {6,7} {7,7} {8,7} {9,7} {10,8}"
Write-Output ($fmt -f "driver", "budget", "alloc", "used", "retain", "accel", "replGeo", "matTex", "buffers", "rTgts", "residual")
Write-Output ($fmt -f "MiB", "MiB", "MiB", "MiB", "MiB", "MiB", "MiB", "MiB", "MiB", "MiB", "MiB")

$last = $null
foreach ($h in $hits) {
    $line = $h.Line
    function Num($pattern) {
        if ($line -match $pattern) { return [int]$matches[1] }
        return 0
    }
    $driver  = Num 'driver (\d+) of'
    $budget  = Num 'of (\d+) MiB budget'
    $alloc   = Num 'allocator (\d+) allocated'
    $used    = Num '(\d+) used'
    $retain  = Num '(\d+) retained'
    $accel   = Num 'accel (\d+)'
    $repl    = Num 'replacement geometry (\d+)'
    $mat     = Num 'material textures (\d+)'
    $buf     = Num 'buffers (\d+)'
    $rt      = Num 'render targets (\d+)'
    # Everything the runtime allocator cannot see: NGX/DLSS scratch, RT pipeline state, descriptor
    # pools, NRC.
    $residual = $driver - $alloc
    Write-Output ($fmt -f $driver, $budget, $alloc, $used, $retain, $accel, $repl, $mat, $buf, $rt, $residual)
    $last = @{ driver = $driver; budget = $budget; alloc = $alloc; accel = $accel; mat = $mat; residual = $residual }
}

if ($last) {
    Write-Output ""
    Write-Output "last sample, read as a share of what the driver handed out:"
    $d = [double]$last.driver
    if ($d -gt 0) {
        Write-Output ("  driver allocated                {0,8:N0} MiB of {1:N0} MiB budget" -f $last.driver, $last.budget)
        Write-Output ("  runtime allocator               {0,8:N0} MiB  ({1,5:N1}%)" -f $last.alloc, (100 * $last.alloc / $d))
        Write-Output ("    of which acceleration structs {0,8:N0} MiB  ({1,5:N1}%)" -f $last.accel, (100 * $last.accel / $d))
        Write-Output ("    of which material textures    {0,8:N0} MiB  ({1,5:N1}%)" -f $last.mat, (100 * $last.mat / $d))
        Write-Output ("  outside the allocator           {0,8:N0} MiB  ({1,5:N1}%)" -f $last.residual, (100 * $last.residual / $d))
        Write-Output ("    NGX/DLSS scratch, RT pipeline state, descriptor pools, NRC -- fixed cost,")
        Write-Output ("    sized by resolution and feature set rather than by scene content.")
    }
}

Write-Output ""
Write-Output "=== runtime texture cache entry count over the run"
foreach ($h in ($hits | Select-Object -Last 6)) {
    if ($h.Line -match 'runtime texture cache (\d+) entries') {
        Write-Output ("  {0} entries" -f $matches[1])
    }
}
