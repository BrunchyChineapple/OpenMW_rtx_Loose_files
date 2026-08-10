# Second half of the workspace survey: what sits inside the largest trees, and which categories are
# reclaimable. Read-only, deletes nothing.
#
# RTXremixMW is reported but never recommended: that tree and C:\Nv_MW_RTX are off-limits here.

$root = 'c:\rtxgames\Vibe-Reverse-Engineering'

function Get-DirMiB([string]$Path) {
    $m = Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue |
         Measure-Object -Property Length -Sum
    return @([math]::Round(($m.Sum / 1MB), 1), $m.Count)
}

foreach ($top in @('openmw', 'ScatterKit', 'remixplusclean_numos3', 'patches', 'RTXremixOpenMW', 'tools')) {
    $p = Join-Path $root $top
    if (-not (Test-Path -LiteralPath $p)) { continue }
    Write-Output "=== $top\  (depth 1)"
    $kids = New-Object System.Collections.Generic.List[object]
    foreach ($e in Get-ChildItem -LiteralPath $p -Force -Directory -ErrorAction SilentlyContinue) {
        $r = Get-DirMiB $e.FullName
        $kids.Add([pscustomobject]@{ Name = $e.Name; MiB = $r[0]; Files = $r[1] })
    }
    $kids | Sort-Object MiB -Descending | Select-Object -First 8 | ForEach-Object {
        Write-Output ("  {0,10:N1} MiB  {1,8:N0} files  {2}" -f $_.MiB, $_.Files, $_.Name)
    }
    Write-Output ""
}

Write-Output "=== reclaimable categories (excluding RTXremixMW and .git)"

$skip = '\\RTXremixMW\\|\\\.git\\'

$cats = [ordered]@{
    'backups (*.bak/.orig/.old)' = @('*.bak', '*.orig', '*.old', '*.backup')
    'crash dumps (*.nv-gpudmp/*.dmp)' = @('*.nv-gpudmp', '*.dmp')
    'archives (*.zip/*.7z)' = @('*.zip', '*.7z')
    'object/lib artifacts (*.obj/*.lib/*.pdb)' = @('*.obj', '*.lib', '*.pdb')
}

foreach ($k in $cats.Keys) {
    $files = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue -Include $cats[$k] |
             Where-Object { $_.FullName -notmatch $skip }
    $sum = ($files | Measure-Object -Property Length -Sum).Sum
    Write-Output ("  {0,10:N1} MiB  {1,7:N0} files  {2}" -f ($sum / 1MB), @($files).Count, $k)
}

Write-Output ""
Write-Output "=== single largest files outside RTXremixMW and .git"
Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch $skip -and $_.Length -gt 200MB } |
    Sort-Object Length -Descending | Select-Object -First 15 |
    ForEach-Object { Write-Output ("  {0,10:N1} MiB  {1}" -f ($_.Length / 1MB), $_.FullName.Substring($root.Length + 1)) }
