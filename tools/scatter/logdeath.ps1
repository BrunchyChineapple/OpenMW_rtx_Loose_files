# Find what a Kit session was doing when it died.
#
# The Seyda Neen capture consumes system RAM until the process dies without rendering a frame, which is
# an unbounded allocation rather than a large load. This reports the tail of the log plus counts for the
# specific failure shapes worth distinguishing: allocation failures, repeated asset resolution, and any
# message that repeats enough to indicate a loop.
#
# Patterns are anchored. A previous pass used 'oom' as a substring and matched
# 'omni.kit.widget.zoombar' 1124 times.

param(
    [string]$Log
)

if (-not $Log) {
    $dir = "$env:USERPROFILE\.nvidia-omniverse\logs\Kit\RTX Remix\1.5"
    $Log = (Get-ChildItem -LiteralPath $dir -File -Filter "kit_*.log" |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
}
Write-Output "log: $(Split-Path -Leaf $Log)"
$lines = Get-Content -LiteralPath $Log
Write-Output "lines: $($lines.Count)"
Write-Output ""

Write-Output "=== allocation / memory failures"
$memPat = 'bad_alloc|bad allocation|Out of memory|out of host memory|OUT_OF_HOST_MEMORY|OUT_OF_DEVICE_MEMORY|Failed to allocate|cannot allocate|std::bad'
$hits = $lines | Select-String -Pattern $memPat
if (@($hits).Count -eq 0) { Write-Output "  none" }
else {
    Write-Output "  occurrences: $(@($hits).Count)"
    @($hits) | Select-Object -First 6 | ForEach-Object { Write-Output "    $($_.Line.Trim())" }
}
Write-Output ""

Write-Output "=== most repeated message shapes (loop detection)"
# Strip numbers and hashes so repeats of the same message collapse together.
$lines |
    Where-Object { $_ -match '\[(Error|Warning|Fatal)\]' } |
    ForEach-Object {
        $t = $_ -replace '0x[0-9a-fA-F]+', '<hex>'
        $t = $t -replace '\b[0-9A-F]{16}\b', '<hash>'
        $t = $t -replace '\d+', '<n>'
        if ($t.Length -gt 150) { $t.Substring(0, 150) } else { $t }
    } |
    Group-Object | Sort-Object Count -Descending | Select-Object -First 8 |
    ForEach-Object { Write-Output ("  {0,7}x {1}" -f $_.Count, $_.Name) }
Write-Output ""

Write-Output "=== last 30 lines before death"
$lines | Select-Object -Last 30 | ForEach-Object { Write-Output "  $_" }
