# Bisect the GPU device loss against this fork's world-anchored scatter submission.
#
# Evidence so far. Three Aftermath dumps today, all Error_DMA_PageFault, and the older dumps' metadata
# names the faulting resource outright: "BLAS Merged", destroyed=true, at 16 MB to 356 MB. So the GPU
# faulted reading an acceleration structure. Raising rtx.numFramesToKeepBLAS from 1 to 4 did not help --
# verified as resolved to 4 in the runtime log for the crashing session -- so the plain BLAS lifetime
# window is not the whole story.
#
# What is consistent is the timing. Every crash follows a large change in the world-anchored scatter
# group count, in either direction:
#
#   12:40   1962 drawn /   90 out of scope  ->   279 drawn / 1773 out of scope  -> crash
#   12:54    899 drawn / 1153 out of scope  ->  1962 drawn /   90 out of scope  -> crash
#
# A group gated out of scope hits a continue in submitWorldAnchoredInstancers and never has its
# frameLastSeen refreshed, so garbageCollectReplacementInstances retires it a few frames later. 1773
# groups leaving scope at once therefore destroys 1773 replacement instances in a burst, and 1153
# entering scope builds that many at once. Either is mass acceleration-structure churn in one frame.
#
# Three states, one variable each:
#
#   Normal    stock behaviour, scoping on. The crashing configuration.
#   Ungated   geometry still drawn, scoping gate removed, so scope transitions stop happening. If this
#             is stable, the gate's mass churn is the cause rather than the geometry. Costs correctness:
#             exterior groundcover appears inside interiors that share those coordinates, which the
#             option's own documentation describes as reproducing a real bug on purpose.
#   Disabled  the subsystem off entirely. Loses the scatter geometry, but if this still crashes then the
#             scatter path is not responsible and the search moves elsewhere.
#
# Try Ungated first: it keeps the visuals and tests the narrower hypothesis.

param(
    [ValidateSet("Normal", "Ungated", "Disabled", "Status")][string]$Mode = "Status",
    [string]$Conf = "c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx.conf",
    [string]$BackupDir = "c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW"
)

$states = @{
    Normal   = @{ "rtx.enableWorldAnchoredInstancers" = "True";  "rtx.worldAnchoredInstancersDrawUngated" = "False" }
    Ungated  = @{ "rtx.enableWorldAnchoredInstancers" = "True";  "rtx.worldAnchoredInstancersDrawUngated" = "True" }
    Disabled = @{ "rtx.enableWorldAnchoredInstancers" = "False"; "rtx.worldAnchoredInstancersDrawUngated" = "False" }
}

if (-not (Test-Path -LiteralPath $Conf)) { throw "no rtx.conf at $Conf" }
$lines = [System.Collections.ArrayList]::new()
Get-Content -LiteralPath $Conf | ForEach-Object { [void]$lines.Add($_) }

function Find-Line([string]$name) {
    $pattern = "^\s*$([regex]::Escape($name))\s*="
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match $pattern) { return $i } }
    return -1
}

if ($Mode -eq "Status") {
    Write-Output "current scatter state in rtx.conf:"
    foreach ($name in @("rtx.enableWorldAnchoredInstancers", "rtx.worldAnchoredInstancersDrawUngated")) {
        $i = Find-Line $name
        $val = if ($i -ge 0) { ($lines[$i] -split '=', 2)[1].Trim() } else { "(not set -- default applies)" }
        Write-Output ("  {0,-46} {1}" -f $name, $val)
    }
    Write-Output ""
    Write-Output "scatterbisect.ps1 -Mode Ungated    keep the geometry, remove the scoping gate"
    Write-Output "scatterbisect.ps1 -Mode Disabled   turn the subsystem off entirely"
    Write-Output "scatterbisect.ps1 -Mode Normal     back to stock"
    Write-Output ""
    Write-Output "After each run, check whether a new dump appeared:"
    Write-Output "  Get-ChildItem '$BackupDir\crashdumps' | Sort-Object LastWriteTime -Descending | Select-Object -First 3"
    exit 0
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
Copy-Item -LiteralPath $Conf -Destination (Join-Path $BackupDir "rtx.conf.$stamp.scatter$Mode.bak") -Force
Write-Output "backed up rtx.conf -> rtx.conf.$stamp.scatter$Mode.bak"
Write-Output ""

foreach ($name in $states[$Mode].Keys) {
    $target = $states[$Mode][$name]
    $i = Find-Line $name
    if ($i -ge 0) {
        $before = ($lines[$i] -split '=', 2)[1].Trim()
        if ($before -eq $target) {
            Write-Output ("  {0,-46} already {1}" -f $name, $target)
        } else {
            $lines[$i] = "$name = $target"
            Write-Output ("  {0,-46} {1} -> {2}" -f $name, $before, $target)
        }
    } else {
        [void]$lines.Add("$name = $target")
        Write-Output ("  {0,-46} (added) -> {1}" -f $name, $target)
    }
}

Set-Content -LiteralPath $Conf -Value $lines -Encoding utf8
Write-Output ""
Write-Output "Mode: $Mode"
switch ($Mode) {
    "Ungated" {
        Write-Output "  Walk the same route to Pelagiad. Expect exterior groundcover showing inside interiors --"
        Write-Output "  that is this mode working as documented, not a new fault."
        Write-Output "  No crash => the scoping gate's mass instance churn is the cause."
        Write-Output "  Crash    => run -Mode Disabled next to take the subsystem out entirely."
    }
    "Disabled" {
        Write-Output "  Scatter geometry will be missing. This is a diagnostic state, not a playable one."
        Write-Output "  No crash => the scatter path is responsible."
        Write-Output "  Crash    => it is not, and the search moves to the general replacement/BLAS path."
    }
    "Normal" { Write-Output "  Stock behaviour restored." }
}
