# Read-only survey of the workspace, to find what is safe to reclaim.
#
# Deletes nothing. Produces the map needed to propose cleanup: size per top-level entry, then the
# specific categories that are usually reclaimable -- build output, package caches, timestamped
# backups, crash dumps, and duplicate files.
#
# RTXremixMW is excluded from every recommendation on purpose: that tree and C:\Nv_MW_RTX are
# off-limits in this project regardless of what they contain.

$root = 'c:\rtxgames\Vibe-Reverse-Engineering'

Write-Output "=== top-level entries by size"
$rows = New-Object System.Collections.Generic.List[object]
foreach ($e in Get-ChildItem -LiteralPath $root -Force -ErrorAction SilentlyContinue) {
    if ($e.PSIsContainer) {
        $m = Get-ChildItem -LiteralPath $e.FullName -Recurse -File -Force -ErrorAction SilentlyContinue |
             Measure-Object -Property Length -Sum
        $rows.Add([pscustomobject]@{
            Name  = $e.Name + '\'
            MiB   = [math]::Round(($m.Sum / 1MB), 1)
            Files = $m.Count
        })
    } else {
        $rows.Add([pscustomobject]@{ Name = $e.Name; MiB = [math]::Round(($e.Length / 1MB), 1); Files = 1 })
    }
}
$total = ($rows | Measure-Object -Property MiB -Sum).Sum
$rows | Sort-Object MiB -Descending | ForEach-Object {
    Write-Output ("  {0,10:N1} MiB  {1,8:N0} files  {2}" -f $_.MiB, $_.Files, $_.Name)
}
Write-Output ("  {0,10:N1} MiB  TOTAL ({1:N2} GiB)" -f $total, ($total / 1024))
Write-Output ""

Write-Output "=== build output and caches (regenerable, but cost a rebuild to restore)"
$buildPatterns = @('_Comp64Release', '_Comp64Debug', '_output', 'MSVC2022_64_Ninja', 'packman-repo',
                   '_build', 'obj', '.vs', 'node_modules', '__pycache__', '.hypothesis')
foreach ($pat in $buildPatterns) {
    $dirs = Get-ChildItem -LiteralPath $root -Recurse -Directory -Force -Filter $pat -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch '\\RTXremixMW\\' }
    if (-not $dirs) { continue }
    $sum = 0.0; $cnt = 0
    foreach ($d in $dirs) {
        $m = Get-ChildItem -LiteralPath $d.FullName -Recurse -File -Force -ErrorAction SilentlyContinue |
             Measure-Object -Property Length -Sum
        $sum += ($m.Sum / 1MB); $cnt += $m.Count
    }
    Write-Output ("  {0,10:N1} MiB  {1,8:N0} files  {2}  ({3} location(s))" -f $sum, $cnt, $pat, @($dirs).Count)
}
Write-Output ""

Write-Output "=== timestamped backups and saved-off copies"
$bak = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue -Include *.bak, *.orig, *.old, *.backup |
       Where-Object { $_.FullName -notmatch '\\RTXremixMW\\|\\\.git\\' }
Write-Output ("  {0:N1} MiB across {1:N0} files" -f (($bak | Measure-Object Length -Sum).Sum / 1MB), @($bak).Count)
$bak | Sort-Object Length -Descending | Select-Object -First 12 | ForEach-Object {
    Write-Output ("    {0,10:N1} MiB  {1}" -f ($_.Length / 1MB), $_.FullName.Substring($root.Length + 1))
}
Write-Output ""

Write-Output "=== crash dumps and Aftermath output"
$dumps = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue -Include *.nv-gpudmp, *.dmp, *.zip |
         Where-Object { $_.FullName -notmatch '\\RTXremixMW\\|\\\.git\\' }
Write-Output ("  {0:N1} MiB across {1:N0} files" -f (($dumps | Measure-Object Length -Sum).Sum / 1MB), @($dumps).Count)
$dumps | Sort-Object Length -Descending | Select-Object -First 8 | ForEach-Object {
    Write-Output ("    {0,10:N1} MiB  {1}" -f ($_.Length / 1MB), $_.FullName.Substring($root.Length + 1))
}
