# Compare a Kit session that died against one that loaded, to isolate what the dying one does more of.
#
# Balmora at six cells opens at 8.5 GB. Seyda Neen consumes system memory to ~89% and dies without
# rendering. Both compose the same project, the same scatter and the same replacement pack, and
# deactivating the five heaviest hash-keyed replacements changed nothing -- the log came back the same
# length to within 438 bytes. So the difference is in what the session actually processes.
#
# No helper functions: a PowerShell function that both writes progress and returns a value merges the
# two into one stream, which silently produced an empty table on the first attempt.
#
# Counts are per anchored pattern. An earlier pass used 'oom' as a substring and matched
# 'omni.kit.widget.zoombar' 1124 times, so nothing here is a bare substring of a common word.

param(
    [Parameter(Mandatory = $true)][string]$Dead,
    [Parameter(Mandatory = $true)][string]$Alive
)

$patterns = [ordered]@{
    'HdRemix CreateInstancer'   = 'in CreateInstancer at line'
    'Creating instancer lines'  = 'Creating instancer: '
    'mesh with no triangles'    = 'Tried to process mesh with no triangles'
    'ScatterBrush mentions'     = '/RootNode/ScatterBrush/'
    'MDL resolver DONE'         = '\[EntityResolver\] DONE'
    'USD Coding Error'          = 'Coding Error'
    'hdremix mesh.cpp Sync'     = 'hdremix/mesh\.cpp'
    'dds mentions'              = '\.dds'
}

$results = [ordered]@{}
$labels = @('DIED', 'LOADED')
$paths = @($Dead, $Alive)

for ($i = 0; $i -lt 2; $i++) {
    $path = $paths[$i]
    $label = $labels[$i]
    $col = [ordered]@{}

    if (-not (Test-Path -LiteralPath $path)) {
        Write-Output "missing: $path"
        $results[$label] = $col
        continue
    }

    $lines = Get-Content -LiteralPath $path
    $col['lines'] = $lines.Count

    foreach ($k in $patterns.Keys) {
        $col[$k] = @($lines | Select-String -Pattern $patterns[$k]).Count
    }

    $distinct = $lines |
        Select-String -Pattern 'Creating instancer: (\S+)' -AllMatches |
        ForEach-Object { $_.Matches } |
        ForEach-Object { $_.Groups[1].Value } |
        Sort-Object -Unique
    $col['instancer distinct paths'] = @($distinct).Count

    $lastMs = $lines |
        Select-String -Pattern '\[([\d,]+)ms\]' -AllMatches |
        ForEach-Object { $_.Matches } |
        ForEach-Object { $_.Groups[1].Value } |
        Select-Object -Last 1
    $col['last timestamp (ms)'] = $lastMs

    $results[$label] = $col
    Write-Output "$label = $(Split-Path -Leaf $path)"
}

Write-Output ""
Write-Output ("{0,-28} {1,14} {2,14}" -f 'metric', 'DIED', 'LOADED')
Write-Output ("{0,-28} {1,14} {2,14}" -f ('-' * 28), ('-' * 14), ('-' * 14))
foreach ($k in $results['DIED'].Keys) {
    Write-Output ("{0,-28} {1,14} {2,14}" -f $k, $results['DIED'][$k], $results['LOADED'][$k])
}
