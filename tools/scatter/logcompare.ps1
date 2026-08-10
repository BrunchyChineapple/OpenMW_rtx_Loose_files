# Compare the Remix runtime logs of the two games on this machine.
#
# The user's measurement redirects the whole investigation: in-game VRAM is roughly the same for both
# games in the same interior (MGE-XE ~10.5-11 GB, OpenMW ~11.3 GB) and MGE-XE runs higher settings. So
# there is no game-side regression to find, and the toolkit is the only real discrepancy.
#
# What is still worth extracting from these logs:
#
#   Runtime version. MGE-XE's runtime is dated 2026-07-19, which sits INSIDE the toolkit regression
#   window (working build 2026-06-29, broken build 2026-07-31) and is fine. If its version string
#   confirms it carries most of that window's commits, the window narrows from 33 days to about 12 --
#   a far smaller set of commits to hand to NVIDIA.
#
#   Feature and memory reporting. Whether the two runtimes bring up the same subsystems, and anything
#   either logs about video memory, so the ~11 GB figure can be attributed rather than assumed.

param(
    [string]$MgeLog = "C:\rtxgames\Morrowind\rtx-remix\logs\remix-dxvk.log",
    [string]$OpenmwLog = "c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\logs\remix-dxvk.log"
)

$pairs = @(
    @{ Label = "MGE-XE "; Path = $MgeLog },
    @{ Label = "OpenMW "; Path = $OpenmwLog }
)

function Section($title, $pattern, $limit) {
    Write-Output ""
    Write-Output "=============================================================================="
    Write-Output $title
    Write-Output "=============================================================================="
    foreach ($p in $pairs) {
        Write-Output ("--- {0} {1}" -f $p.Label, $p.Path)
        if (-not (Test-Path -LiteralPath $p.Path)) { Write-Output "      (log absent)"; continue }
        $hits = Select-String -LiteralPath $p.Path -Pattern $pattern -ErrorAction SilentlyContinue
        if (-not $hits) { Write-Output "      (no match)"; continue }
        $seen = @{}
        $n = 0
        foreach ($h in $hits) {
            $line = $h.Line.Trim()
            $key = $line -replace '\d+', '<n>'
            if ($seen.ContainsKey($key)) { continue }
            $seen[$key] = 1
            Write-Output ("      " + $line)
            $n++
            if ($n -ge $limit) { break }
        }
    }
}

Section "RUNTIME VERSION AND BUILD" 'DXVK: |dxvk-remix|remix-main|Remix version|Version:|Built |commit|githash|Graphics Preset|RTX Remix Runtime' 10
Section "GPU AND DRIVER" 'Device: |Driver: |Vulkan|deviceName|DeviceLocal|memory heap|heapSize|VRAM|video memory' 14
Section "NRC / CUDA" 'NRC|Neural Radiance|CUDA|cuda|nvrtc' 12
Section "SUBSYSTEM BRING-UP" 'Initializing|initialized|Creating|created |enabled|Enabling|pass ' 16
Section "ERRORS AND WARNINGS" 'err\]|warn\]|error|failed|Failed' 14

Write-Output ""
Write-Output "=============================================================================="
Write-Output "LOG SHAPE"
Write-Output "=============================================================================="
foreach ($p in $pairs) {
    if (-not (Test-Path -LiteralPath $p.Path)) { continue }
    $lines = (Get-Content -LiteralPath $p.Path | Measure-Object -Line).Lines
    $item = Get-Item -LiteralPath $p.Path
    Write-Output ("  {0} {1,7} lines  {2,10:N0} bytes  last written {3}" -f `
        $p.Label, $lines, $item.Length, $item.LastWriteTime)
}
