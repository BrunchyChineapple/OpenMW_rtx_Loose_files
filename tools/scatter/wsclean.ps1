# Reclaim space in the workspace. Lists by default; deletes only with -Apply.
#
# Tier 1 -- holding areas that regenerate or are already proven dead:
#   patches\RTXremixOpenMW\capture-orphans        capture assets proven unreachable; captures regenerate
#   RTXremixOpenMW\rtx-remix\logs\.sentry-native  runtime crash-report cache, rebuilt on demand
#
# Tier 2 -- dated patch snapshots older than the cutoff:
#   patches\rtxdll\backups                        347 snapshots, 2026-04-23 .. 2026-08-06
#   patches\scatter\backups                       9 snapshots, 2026-06-22 .. 2026-07-26
#
# The cutoff is read from each directory's NAME, not its mtime. Every snapshot is named
# YYYY-MM-DD_..., and directory mtimes shift for reasons unrelated to when the snapshot was taken --
# a single stray touch would have silently protected or condemned the wrong one.
#
# Anything whose name does not parse as a date is kept and reported, so an unexpected layout results
# in a skipped directory rather than a deleted one.
#
# RTXremixMW and C:\Nv_MW_RTX are never touched.

param(
    [switch]$Apply,
    [datetime]$Cutoff = '2026-08-01'
)

$root = 'c:\rtxgames\Vibe-Reverse-Engineering'

function Measure-Dir([string]$Path) {
    $bytes = [long]0
    $count = 0
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($Path)
    while ($stack.Count -gt 0) {
        $d = $stack.Pop()
        try {
            $di = New-Object System.IO.DirectoryInfo $d
            foreach ($s in $di.EnumerateDirectories()) {
                if ($s.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { continue }
                $stack.Push($s.FullName)
            }
            foreach ($f in $di.EnumerateFiles()) { $bytes += $f.Length; $count++ }
        } catch { }
    }
    return @($bytes, $count)
}

$targets = New-Object System.Collections.Generic.List[object]

# ---- Tier 1
foreach ($rel in @('patches\RTXremixOpenMW\capture-orphans',
                   'RTXremixOpenMW\rtx-remix\logs\.sentry-native')) {
    $p = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $p)) { Write-Output "  (absent) $rel"; continue }
    $m = Measure-Dir $p
    $targets.Add([pscustomobject]@{ Tier = 1; Path = $p; Rel = $rel; Bytes = $m[0]; Files = $m[1] })
}

# ---- Tier 2
$skipped = New-Object System.Collections.Generic.List[string]
foreach ($rel in @('patches\rtxdll\backups', 'patches\scatter\backups')) {
    $base = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $base)) { continue }
    foreach ($d in Get-ChildItem -LiteralPath $base -Directory -Force -ErrorAction SilentlyContinue) {
        if ($d.Name -notmatch '^(\d{4})-(\d{2})-(\d{2})') {
            $skipped.Add("$rel\$($d.Name)  (name has no leading date)")
            continue
        }
        $stamp = Get-Date -Year $Matches[1] -Month $Matches[2] -Day $Matches[3] -Hour 0 -Minute 0 -Second 0
        if ($stamp -ge $Cutoff) { continue }
        $m = Measure-Dir $d.FullName
        $targets.Add([pscustomobject]@{ Tier = 2; Path = $d.FullName; Rel = "$rel\$($d.Name)"; Bytes = $m[0]; Files = $m[1] })
    }
}

Write-Output ("mode: {0}   Tier 2 cutoff: before {1:yyyy-MM-dd}" -f ($(if ($Apply) { 'APPLY' } else { 'DRY RUN' })), $Cutoff)
Write-Output ""

foreach ($tier in 1, 2) {
    $set = $targets | Where-Object { $_.Tier -eq $tier }
    if (-not $set) { continue }
    $sum = ($set | Measure-Object -Property Bytes -Sum).Sum
    $fc = ($set | Measure-Object -Property Files -Sum).Sum
    Write-Output ("=== Tier {0}: {1} target(s), {2:N1} MiB, {3:N0} files" -f $tier, @($set).Count, ($sum / 1MB), $fc)
    $set | Sort-Object Bytes -Descending | Select-Object -First 10 | ForEach-Object {
        Write-Output ("    {0,9:N1} MiB  {1,6:N0} files  {2}" -f ($_.Bytes / 1MB), $_.Files, $_.Rel)
    }
    if (@($set).Count -gt 10) { Write-Output ("    ... and {0} more" -f (@($set).Count - 10)) }
    Write-Output ""
}

if ($skipped.Count -gt 0) {
    Write-Output "=== kept (name did not parse as a date):"
    $skipped | ForEach-Object { Write-Output "    $_" }
    Write-Output ""
}

$totalBytes = ($targets | Measure-Object -Property Bytes -Sum).Sum
$totalFiles = ($targets | Measure-Object -Property Files -Sum).Sum
Write-Output ("TOTAL: {0:N1} MiB ({1:N2} GiB) across {2:N0} files in {3} directories" -f
    ($totalBytes / 1MB), ($totalBytes / 1GB), $totalFiles, $targets.Count)

if (-not $Apply) {
    Write-Output ""
    Write-Output "Nothing deleted. Re-run with -Apply to remove the above."
    return
}

Write-Output ""
Write-Output "=== deleting"
$okBytes = [long]0
$failed = 0
foreach ($t in $targets) {
    try {
        Remove-Item -LiteralPath $t.Path -Recurse -Force -ErrorAction Stop
        $okBytes += $t.Bytes
    } catch {
        Write-Output ("    FAILED  {0}  -- {1}" -f $t.Rel, $_.Exception.Message)
        $failed++
    }
}
Write-Output ("  removed {0:N1} MiB ({1:N2} GiB); {2} failure(s)" -f ($okBytes / 1MB), ($okBytes / 1GB), $failed)
