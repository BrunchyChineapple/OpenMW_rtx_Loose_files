# Every capture stage on the machine, with its size and the shape of the folder it lives in.
# Written as a file because long inline pipelines get mangled by this shell.
#
# The point is to find the pair the user is comparing: the same interior captured by MGE-XE and by
# OpenMW. A stage that is four times the size for the same room is a direct measurement of the host
# emitting more, which is a different problem from the toolkit expanding what it is given.

param(
    [string[]]$Roots = @(
        "C:\rtxgames\OpenMWRTX\deps\captures",
        "C:\rtxgames\NVdemo",
        "C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\captures"
    )
)

foreach ($root in $Roots) {
    if (-not (Test-Path -LiteralPath $root)) { continue }
    Write-Output "=============================================================="
    Write-Output "ROOT  $root"

    # Stage files sit at the top level of a capture directory.
    $stages = Get-ChildItem -LiteralPath $root -File -Include *.usd, *.usda, *.usdc -ErrorAction SilentlyContinue
    if (-not $stages) {
        $stages = Get-ChildItem -LiteralPath $root -File -ErrorAction SilentlyContinue |
                  Where-Object { $_.Extension -in '.usd', '.usda', '.usdc' }
    }
    if ($stages) {
        Write-Output "  stages:"
        foreach ($s in ($stages | Sort-Object LastWriteTime -Descending)) {
            Write-Output ("    {0,10:N0} KB  {1}  {2}" -f ($s.Length / 1KB), $s.LastWriteTime.ToString('yyyy-MM-dd HH:mm'), $s.Name)
        }
    } else {
        Write-Output "  stages: none at the top level"
    }

    Write-Output "  subdirectories:"
    foreach ($d in (Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue)) {
        $files = Get-ChildItem -LiteralPath $d.FullName -Recurse -File -ErrorAction SilentlyContinue
        $n = ($files | Measure-Object).Count
        $mb = if ($n) { ($files | Measure-Object -Property Length -Sum).Sum / 1MB } else { 0 }
        Write-Output ("    {0,-14} {1,7} files  {2,10:N1} MiB" -f $d.Name, $n, $mb)
    }
}
