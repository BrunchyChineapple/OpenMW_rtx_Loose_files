# Sample the toolkit's memory until it stops moving, then report the settled figure.
#
# Why this exists. Every memory number collected in this investigation has turned out to be
# confounded, and three conclusions were drawn and withdrawn as a result. Two confounds are now known:
#
#   The ramp. A freshly loaded capture reads about 5.7 GB and climbs to about 15.6 GB over the next
#   few seconds. Reading it early and reading it late give answers that differ by 10 GB, so any two
#   figures taken at different points in that ramp cannot be compared.
#
#   Session accumulation. Loading a second capture without restarting does not return to the first
#   capture's figure. Sessions that opened six captures in a row were read as six measurements of six
#   different stages when they were really one measurement of a session's history.
#
# So this waits for the value to stop changing rather than sampling once, prints the whole curve so
# the settle can be seen rather than assumed, and records the process start time so a session that has
# been up too long to be a clean single-load measurement is obvious.
#
# Usage, once per capture, each in a freshly started toolkit:
#
#   memwatch.ps1 -Label "ours-interior"
#   memwatch.ps1 -Label "mgexe-same-room"
#   memwatch.ps1 -Label "bare-no-geometry"
#
# Appends a line per run to memwatch.csv so the runs can be compared afterwards.

param(
    [string]$Label = "unlabelled",
    [int]$IntervalMs = 1000,
    [int]$MaxSeconds = 120,
    # Settled means this many consecutive samples within this fraction of each other.
    [int]$StableSamples = 6,
    [double]$StableFraction = 0.01,
    [string]$Csv = "$PSScriptRoot\memwatch.csv"
)

function Get-KitProcess {
    $candidates = Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessName -match '^kit$|kit\.exe|omni' -and $_.WorkingSet64 -gt 500MB
    }
    if (-not $candidates) { return $null }
    return ($candidates | Sort-Object WorkingSet64 -Descending | Select-Object -First 1)
}

function Get-DedicatedBytes([int]$TargetId) {
    # Per-process dedicated video memory. The instance name embeds the pid.
    try {
        $samples = (Get-Counter "\GPU Process Memory(pid_${TargetId}*)\Dedicated Usage" -ErrorAction Stop).CounterSamples
    } catch {
        return $null
    }
    $total = 0
    foreach ($s in $samples) { $total += $s.CookedValue }
    return $total
}

$proc = Get-KitProcess
if (-not $proc) {
    Write-Output "No toolkit process found. Start the toolkit, load one capture, then run this."
    exit 1
}

Write-Output ("watching pid {0} ({1}), started {2}" -f $proc.Id, $proc.ProcessName, $proc.StartTime)
$uptime = (Get-Date) - $proc.StartTime
Write-Output ("process uptime {0:N1} minutes" -f $uptime.TotalMinutes)
if ($uptime.TotalMinutes -gt 20) {
    Write-Output "  NOTE: this session has been up a while. If it has loaded more than one capture,"
    Write-Output "        the figure below is the session's history, not this capture's cost."
}
Write-Output ""
Write-Output ("{0,6}  {1,12}  {2,12}  {3,12}" -f "sec", "VRAM GB", "workingSet GB", "delta GB")

$history = @()
$last = $null
$settled = $null
$sw = [System.Diagnostics.Stopwatch]::StartNew()

while ($sw.Elapsed.TotalSeconds -lt $MaxSeconds) {
    try { $proc.Refresh() } catch { Write-Output "process exited"; break }
    $ws = $proc.WorkingSet64
    $vram = Get-DedicatedBytes -TargetId $proc.Id
    $vramGB = if ($null -ne $vram) { $vram / 1GB } else { [double]::NaN }
    $wsGB = $ws / 1GB
    $delta = if ($null -ne $last) { $vramGB - $last } else { 0 }
    Write-Output ("{0,6:N0}  {1,12:N2}  {2,12:N2}  {3,12:N2}" -f $sw.Elapsed.TotalSeconds, $vramGB, $wsGB, $delta)

    $history += $vramGB
    $last = $vramGB

    if ($history.Count -ge $StableSamples) {
        $recent = $history[-$StableSamples..-1]
        $lo = ($recent | Measure-Object -Minimum).Minimum
        $hi = ($recent | Measure-Object -Maximum).Maximum
        if ($hi -gt 0 -and (($hi - $lo) / $hi) -le $StableFraction) {
            $settled = $hi
            break
        }
    }
    Start-Sleep -Milliseconds $IntervalMs
}

Write-Output ""
if ($null -ne $settled) {
    Write-Output ("SETTLED: {0:N2} GB VRAM after {1:N0}s  [{2}]" -f $settled, $sw.Elapsed.TotalSeconds, $Label)
} else {
    $settled = $last
    Write-Output ("DID NOT SETTLE within {0}s; last reading {1:N2} GB  [{2}]" -f $MaxSeconds, $settled, $Label)
}

if (-not (Test-Path -LiteralPath $Csv)) {
    "timestamp,label,settledVramGB,workingSetGB,secondsToSettle,processUptimeMin" |
        Set-Content -LiteralPath $Csv -Encoding utf8
}
$row = "{0},{1},{2:N2},{3:N2},{4:N0},{5:N1}" -f (Get-Date -Format s), $Label, $settled,
    ($proc.WorkingSet64 / 1GB), $sw.Elapsed.TotalSeconds, $uptime.TotalMinutes
Add-Content -LiteralPath $Csv -Value $row
Write-Output "appended to $Csv"
