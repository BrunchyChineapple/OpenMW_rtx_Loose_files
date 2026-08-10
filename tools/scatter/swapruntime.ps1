# Bisect the toolkit regression into "the Remix runtime" versus "everything else in Kit".
#
# Why this instead of more reading. The regression is real and reproducible: the same capture costs
# ~5.7 GB in toolkit build main.25506 and ~15.6 GB in main.27053. Between those builds sit 103 commits,
# a Kit platform bump from cp310 to cp312, and about a thousand changed extension files. Reading
# commits has so far eliminated candidates rather than found one -- the GPU crash recorder and its
# buffer retention both default to false, Aftermath is enabled identically in both installs, and the
# froxel-rebuild fix has no early return that could leave resources being recreated per frame.
#
# The toolkit's viewport renders through HdRemix.dll, which drives d3d9.dll -- and d3d9.dll IS
# dxvk-remix. So swapping just those two files answers, in one load, which side of that boundary the
# regression lives on. That is worth more than another dozen commit diffs.
#
# Two stages, because the smaller change is the more informative one if it works:
#   -Stage Runtime  swap d3d9.dll only. The delegate stays new, the runtime goes old.
#   -Stage Both     swap d3d9.dll and HdRemix.dll together, in case the pair must match.
#
# Everything is backed up first and -Restore puts it back. Nothing is deleted.
#
# A mismatch may simply fail to start, and that is an acceptable outcome -- it costs one launch and
# tells us the interface moved. It cannot corrupt anything: these are two files in one install.

param(
    [string]$Broken = "D:\backups\cleankit",
    [string]$Working = "C:\rtxgames\test",
    [ValidateSet("Runtime", "Both")][string]$Stage = "Runtime",
    [switch]$Restore,
    [switch]$Status
)

$rel = "exts\lightspeed.hydra.remix.core\deps\hdremix"
$backupDir = Join-Path $Broken "$rel\_original_backup"

$files = switch ($Stage) {
    "Runtime" { @("d3d9.dll") }
    "Both" { @("d3d9.dll", "HdRemix.dll") }
}

function Show-State {
    Write-Output "current state of $Broken\$rel :"
    foreach ($n in @("d3d9.dll", "HdRemix.dll")) {
        $p = Join-Path $Broken "$rel\$n"
        if (-not (Test-Path -LiteralPath $p)) { Write-Output "  $n  MISSING"; continue }
        $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.Substring(0, 16)
        $len = (Get-Item -LiteralPath $p).Length
        # Identify which build this is by comparing against the working install.
        $w = Join-Path $Working "$rel\$n"
        $tag = "unknown"
        if (Test-Path -LiteralPath $w) {
            $wh = (Get-FileHash -LiteralPath $w -Algorithm SHA256).Hash.Substring(0, 16)
            $tag = if ($h -eq $wh) { "OLD (from the working install)" } else { "NEW (original broken build)" }
        }
        Write-Output ("  {0,-14} {1,14:N0} bytes  {2}  {3}" -f $n, $len, $h, $tag)
    }
    if (Test-Path -LiteralPath $backupDir) {
        Write-Output "backup present:"
        Get-ChildItem -LiteralPath $backupDir -File | ForEach-Object {
            Write-Output ("  {0,-14} {1,14:N0} bytes" -f $_.Name, $_.Length)
        }
    } else {
        Write-Output "no backup directory yet"
    }
}

if ($Status) { Show-State; exit 0 }

if ($Restore) {
    if (-not (Test-Path -LiteralPath $backupDir)) {
        Write-Output "nothing to restore: $backupDir does not exist"
        exit 1
    }
    foreach ($f in (Get-ChildItem -LiteralPath $backupDir -File)) {
        $target = Join-Path $Broken "$rel\$($f.Name)"
        Copy-Item -LiteralPath $f.FullName -Destination $target -Force
        Write-Output "restored $($f.Name)"
    }
    Write-Output ""
    Show-State
    exit 0
}

# Refuse to run while the toolkit is up: replacing a loaded DLL will fail, and a partial swap is worse
# than no swap.
$running = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^kit$|kit\.exe' }
if ($running) {
    Write-Output "The toolkit appears to be running (pid $($running.Id -join ', ')). Close it first."
    exit 1
}

foreach ($side in @($Broken, $Working)) {
    if (-not (Test-Path -LiteralPath (Join-Path $side $rel))) {
        Write-Output "missing $rel under $side"
        exit 1
    }
}

New-Item -ItemType Directory -Path $backupDir -Force | Out-Null

foreach ($n in $files) {
    $target = Join-Path $Broken "$rel\$n"
    $source = Join-Path $Working "$rel\$n"
    $backup = Join-Path $backupDir $n

    if (-not (Test-Path -LiteralPath $source)) { Write-Output "no source for $n, skipping"; continue }

    # Back up the original exactly once, so re-running the swap never overwrites the real original
    # with an already-swapped copy.
    if (-not (Test-Path -LiteralPath $backup)) {
        Copy-Item -LiteralPath $target -Destination $backup -Force
        Write-Output "backed up $n"
    } else {
        Write-Output "backup for $n already exists, left alone"
    }

    Copy-Item -LiteralPath $source -Destination $target -Force
    Write-Output "swapped in the older $n"
}

Write-Output ""
Show-State
Write-Output ""
Write-Output "Now start the toolkit, load ONE capture in a fresh session, and read the memory figure"
Write-Output "after the ramp flattens."
Write-Output ""
Write-Output "  drops to ~5.7 GB  -> the regression is in dxvk-remix / HdRemix, and our game runtime"
Write-Output "                       very likely carries it too (our fork has NVIDIA code through"
Write-Output "                       2026-07-28, inside the window)"
Write-Output "  stays at ~15.6 GB -> the regression is on the Kit side, and our game runtime is clear"
Write-Output "  fails to start    -> the delegate and runtime must match; re-run with -Stage Both"
Write-Output ""
Write-Output "Undo with:  swapruntime.ps1 -Restore"
