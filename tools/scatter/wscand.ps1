# Honest sizes for the actual cleanup candidates. Read-only, deletes nothing.
#
# The earlier -Include scan followed the OpenMWRTX <-> rtx-remix link cycle and inflated its results
# (8,626.6 MiB of "dumps" was one 268.6 MiB folder counted ~32 times). Everything here walks manually
# and skips reparse points, so each byte is counted once.

$root = 'c:\rtxgames\Vibe-Reverse-Engineering'

function Walk([string]$Path) {
    $out = New-Object System.Collections.Generic.List[System.IO.FileInfo]
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($Path)
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        try {
            $di = New-Object System.IO.DirectoryInfo $dir
            foreach ($sub in $di.EnumerateDirectories()) {
                if ($sub.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { continue }
                $stack.Push($sub.FullName)
            }
            foreach ($f in $di.EnumerateFiles()) { $out.Add($f) }
        } catch { }
    }
    return $out
}

Write-Output "=== backups (*.bak/*.orig/*.old), true count"
$all = Walk $root
$bak = $all | Where-Object { $_.Extension -in '.bak', '.orig', '.old', '.backup' -and $_.FullName -notmatch '\\RTXremixMW\\|\\\.git\\' }
Write-Output ("  {0:N1} MiB across {1:N0} files" -f (($bak | Measure-Object Length -Sum).Sum / 1MB), @($bak).Count)
$bak | Group-Object { Split-Path $_.FullName -Parent } |
    Sort-Object { ($_.Group | Measure-Object Length -Sum).Sum } -Descending | Select-Object -First 8 |
    ForEach-Object {
        Write-Output ("    {0,9:N1} MiB  {1,5:N0} files  {2}" -f
            (($_.Group | Measure-Object Length -Sum).Sum / 1MB), $_.Count, $_.Name.Substring($root.Length + 1))
    }
Write-Output ""

Write-Output "=== crash dumps, true count"
$dumps = $all | Where-Object { $_.Extension -in '.nv-gpudmp', '.dmp' -and $_.FullName -notmatch '\\RTXremixMW\\' }
Write-Output ("  {0:N1} MiB across {1:N0} files" -f (($dumps | Measure-Object Length -Sum).Sum / 1MB), @($dumps).Count)
$dumps | Group-Object { Split-Path $_.FullName -Parent } |
    Sort-Object { ($_.Group | Measure-Object Length -Sum).Sum } -Descending | Select-Object -First 6 |
    ForEach-Object {
        Write-Output ("    {0,9:N1} MiB  {1,5:N0} files  {2}" -f
            (($_.Group | Measure-Object Length -Sum).Sum / 1MB), $_.Count, $_.Name.Substring($root.Length + 1))
    }
Write-Output ""

foreach ($t in @('patches\rtxdll', 'patches\RTXremixOpenMW', 'patches\scatter', 'ScatterKit\Testmodels', 'ScatterKit\patches')) {
    $p = Join-Path $root $t
    if (-not (Test-Path -LiteralPath $p)) { continue }
    Write-Output "=== $t\  (depth 1)"
    foreach ($e in Get-ChildItem -LiteralPath $p -Force -ErrorAction SilentlyContinue -Directory) {
        if ($e.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            Write-Output ("  {0,10}  [LINK] {1}" -f '', $e.Name); continue
        }
        $f = Walk $e.FullName
        Write-Output ("  {0,10:N1} MiB  {1,7:N0} files  {2}" -f (($f | Measure-Object Length -Sum).Sum / 1MB), @($f).Count, $e.Name)
    }
    $loose = Get-ChildItem -LiteralPath $p -Force -File -ErrorAction SilentlyContinue
    if ($loose) {
        Write-Output ("  {0,10:N1} MiB  {1,7:N0} files  (loose files)" -f (($loose | Measure-Object Length -Sum).Sum / 1MB), @($loose).Count)
    }
    Write-Output ""
}
