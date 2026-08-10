# Locate the two large reclaimable categories, grouped by directory. Read-only, deletes nothing.
#
# The survey found 7,737.8 MiB of backups across 2190 files and 8,626.6 MiB of crash dumps across 990
# files. Totals alone are not enough to propose a deletion: a backup that is the only copy of
# something matters, and a dump tied to an open investigation matters. This shows where they live and
# how old they are so the proposal can be specific.
#
# RTXremixMW and .git are excluded throughout.

param([switch]$Dumps, [switch]$Backups)

$root = 'c:\rtxgames\Vibe-Reverse-Engineering'
$skip = '\\RTXremixMW\\|\\\.git\\'

if ($Dumps) {
    $files = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue -Include *.nv-gpudmp, *.dmp |
             Where-Object { $_.FullName -notmatch $skip }
    Write-Output ("crash dumps: {0:N1} MiB across {1:N0} files" -f (($files | Measure-Object Length -Sum).Sum / 1MB), @($files).Count)
    Write-Output ""
    Write-Output "by directory:"
    $files | Group-Object { Split-Path $_.FullName -Parent } | Sort-Object { ($_.Group | Measure-Object Length -Sum).Sum } -Descending |
        Select-Object -First 12 | ForEach-Object {
            $s = ($_.Group | Measure-Object Length -Sum).Sum
            $oldest = ($_.Group | Sort-Object LastWriteTime | Select-Object -First 1).LastWriteTime
            $newest = ($_.Group | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
            Write-Output ("  {0,9:N1} MiB  {1,5:N0} files  {2:yyyy-MM-dd} .. {3:yyyy-MM-dd}  {4}" -f
                ($s / 1MB), $_.Count, $oldest, $newest, $_.Name.Substring($root.Length + 1))
        }
}

if ($Backups) {
    $files = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue -Include *.bak, *.orig, *.old, *.backup |
             Where-Object { $_.FullName -notmatch $skip }
    Write-Output ("backups: {0:N1} MiB across {1:N0} files" -f (($files | Measure-Object Length -Sum).Sum / 1MB), @($files).Count)
    Write-Output ""
    Write-Output "by directory (top 12 by size):"
    $files | Group-Object { Split-Path $_.FullName -Parent } | Sort-Object { ($_.Group | Measure-Object Length -Sum).Sum } -Descending |
        Select-Object -First 12 | ForEach-Object {
            $s = ($_.Group | Measure-Object Length -Sum).Sum
            $oldest = ($_.Group | Sort-Object LastWriteTime | Select-Object -First 1).LastWriteTime
            $newest = ($_.Group | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
            Write-Output ("  {0,9:N1} MiB  {1,5:N0} files  {2:yyyy-MM-dd} .. {3:yyyy-MM-dd}  {4}" -f
                ($s / 1MB), $_.Count, $oldest, $newest, $_.Name.Substring($root.Length + 1))
        }
    Write-Output ""
    Write-Output "largest individual backups:"
    $files | Sort-Object Length -Descending | Select-Object -First 10 | ForEach-Object {
        Write-Output ("  {0,9:N1} MiB  {1:yyyy-MM-dd}  {2}" -f ($_.Length / 1MB), $_.LastWriteTime, $_.FullName.Substring($root.Length + 1))
    }
}
