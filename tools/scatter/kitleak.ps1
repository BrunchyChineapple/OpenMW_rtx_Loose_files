# Does the toolkit release a stage when you switch captures?
#
# Chasing a specific line seen once in a session log:
#   [Warning] [omni.usd] Unexpected reference count of N for UsdStage '...' while being closed in
#   UsdContext (this may indicate it is still resident in memory).
#
# If that fires each time a capture is closed, then loading several captures in one session
# accumulates stages that were never freed -- and every high figure measured so far was taken after
# working through a series of captures, while a fresh session with one capture would read far lower.
# That would make the footprint a function of how many captures had been opened, not of what is in
# them, which fits every measurement taken so far including the ones that made no sense.
#
# Reports, per session log: how many stages were opened, how many close warnings fired, and the
# session's duration.

$dir = "$env:USERPROFILE\.nvidia-omniverse\logs\Kit\RTX Remix\1.5"
$files = Get-ChildItem -LiteralPath $dir -File | Sort-Object LastWriteTime -Descending | Select-Object -First 12

"{0,-28} {1,7} {2,9} {3,9} {4,9}" -f "log", "MB", "opened", "closeWarn", "residentWarn"
foreach ($f in $files) {
    $opened = (Select-String -LiteralPath $f.FullName -Pattern 'Opening stage|open_stage|Stage Opened|openStage' -ErrorAction SilentlyContinue | Measure-Object).Count
    $closeWarn = (Select-String -LiteralPath $f.FullName -Pattern 'while being closed in UsdContext' -ErrorAction SilentlyContinue | Measure-Object).Count
    $resident = (Select-String -LiteralPath $f.FullName -Pattern 'still resident in memory' -ErrorAction SilentlyContinue | Measure-Object).Count
    "{0,-28} {1,7:N1} {2,9} {3,9} {4,9}" -f $f.Name, ($f.Length/1MB), $opened, $closeWarn, $resident
}

Write-Output ""
Write-Output "=== every distinct capture path opened, newest session first"
foreach ($f in $files | Select-Object -First 4) {
    Write-Output "--- $($f.Name)"
    $hits = Select-String -LiteralPath $f.FullName -Pattern 'captures[/\\][A-Za-z0-9_]+\.usd' -AllMatches -ErrorAction SilentlyContinue
    $seen = @{}
    foreach ($h in $hits) {
        foreach ($m in $h.Matches) {
            $v = $m.Value
            if (-not $seen.ContainsKey($v)) { $seen[$v] = 0 }
            $seen[$v]++
        }
    }
    if ($seen.Count -eq 0) { Write-Output "    (no capture stage path logged)" }
    foreach ($k in ($seen.Keys | Sort-Object)) { Write-Output ("    {0,-44} mentioned {1} times" -f $k, $seen[$k]) }
}

Write-Output ""
Write-Output "=== Omniverse texture cache on disk"
$tc = "$env:LOCALAPPDATA\ov\cache\texturecache"
if (Test-Path -LiteralPath $tc) {
    $cf = Get-ChildItem -LiteralPath $tc -Recurse -File -ErrorAction SilentlyContinue
    "  {0} files, {1:N1} MiB" -f ($cf | Measure-Object).Count, (($cf | Measure-Object -Property Length -Sum).Sum / 1MB)
} else {
    "  absent: $tc"
}
