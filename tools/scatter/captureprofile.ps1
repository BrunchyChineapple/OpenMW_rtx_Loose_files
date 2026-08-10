# Temporarily reduce what is resident when a capture is taken, then restore whatever was there before.
#
# A Remix capture is a snapshot of the *resident* set rather than the visible set. Measured: the interior
# capture holds 274 textures while the engine reported 279 resident at the same moment. So anything that
# keeps more assets resident enlarges the capture, independently of how the capture is written.
#
# Restores from a snapshot taken at the moment of switching, never from hardcoded values. An earlier
# version of this script carried a fixed table of "play" settings and would have raised settings that had
# since been lowered by hand -- OpenMW rewrites settings.cfg on exit, so any value baked into a tool here
# goes stale the next time the game closes.

param(
    [ValidateSet("Capture", "Restore", "Status")][string]$Mode = "Status",
    [string]$Settings = "$env:USERPROFILE\Documents\My Games\OpenMW\settings.cfg",
    [string]$BackupDir = "c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW",
    [int]$ViewDistance = 7168
)

# Settings that change how much is resident. Capture values are OpenMW's own defaults except for view
# distance, which is the parameter above.
$leanValues = [ordered]@{
    "viewing distance"          = "$ViewDistance"
    "cache expiry delay"        = "5"
    "preload cell expiry delay" = "5"
    "preload cell cache min"    = "12"
    "preload cell cache max"    = "20"
    "preload distance"          = "1000"
}

if (-not (Test-Path -LiteralPath $Settings)) { throw "no settings.cfg at $Settings" }

function Get-Occurrences([string[]]$lines, [string]$name) {
    # Every occurrence, with its section, so a duplicated key cannot be silently half-edited.
    $out = @()
    $section = ""
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*\[(.+)\]') { $section = $matches[1]; continue }
        if ($lines[$i] -match "^\s*$([regex]::Escape($name))\s*=") {
            $out += [pscustomobject]@{
                Index = $i; Section = $section; Value = ($lines[$i] -split '=', 2)[1].Trim()
            }
        }
    }
    return $out
}

$lines = [System.Collections.ArrayList]::new()
Get-Content -LiteralPath $Settings | ForEach-Object { [void]$lines.Add($_) }

if ($Mode -eq "Status") {
    Write-Output "settings.cfg last written: $((Get-Item -LiteralPath $Settings).LastWriteTime)"
    Write-Output "  (OpenMW rewrites this file on exit, so values can change between runs)"
    Write-Output ""
    Write-Output ("{0,-28} {1,-12} {2,-10} {3}" -f "setting", "current", "for capture", "section")
    foreach ($name in $leanValues.Keys) {
        $found = Get-Occurrences $lines $name
        if ($found.Count -eq 0) {
            Write-Output ("{0,-28} {1,-12} {2,-10} not present (engine default applies)" -f `
                $name, "-", $leanValues[$name])
        } else {
            foreach ($f in $found) {
                Write-Output ("{0,-28} {1,-12} {2,-10} [{3}]" -f `
                    $name, $f.Value, $leanValues[$name], $f.Section)
            }
            if ($found.Count -gt 1) {
                Write-Output ("  WARNING: {0} appears {1} times" -f $name, $found.Count)
            }
        }
    }
    Write-Output ""
    Write-Output "backups available to restore:"
    $backups = Get-ChildItem -LiteralPath $BackupDir -Filter "settings.cfg.*.captureprofile.bak" -File -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending | Select-Object -First 5
    if ($backups) { $backups | ForEach-Object { Write-Output ("  " + $_.Name) } } else { Write-Output "  (none)" }
    exit 0
}

if ($Mode -eq "Restore") {
    $latest = Get-ChildItem -LiteralPath $BackupDir -Filter "settings.cfg.*.captureprofile.bak" -File -ErrorAction SilentlyContinue |
              Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $latest) { Write-Output "no captureprofile backup found in $BackupDir"; exit 1 }
    Copy-Item -LiteralPath $latest.FullName -Destination $Settings -Force
    Write-Output "restored settings.cfg from $($latest.Name)"
    exit 0
}

# Capture mode. Snapshot first, so Restore returns exactly what was there rather than an assumption.
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = Join-Path $BackupDir "settings.cfg.$stamp.captureprofile.bak"
Copy-Item -LiteralPath $Settings -Destination $backup -Force
Write-Output "snapshot -> $(Split-Path -Leaf $backup)"
Write-Output ""

foreach ($name in $leanValues.Keys) {
    $target = $leanValues[$name]
    $found = Get-Occurrences $lines $name
    if ($found.Count -eq 0) {
        Write-Output ("  {0,-28} not present; leaving the engine default" -f $name)
        continue
    }
    foreach ($f in $found) {
        if ($f.Value -eq $target) {
            Write-Output ("  {0,-28} already {1}" -f $name, $target)
        } else {
            $lines[$f.Index] = "$name = $target"
            Write-Output ("  {0,-28} {1} -> {2}   [{3}]" -f $name, $f.Value, $target, $f.Section)
        }
    }
}

Set-Content -LiteralPath $Settings -Value $lines -Encoding utf8
Write-Output ""
Write-Output "Lean capture settings applied. Procedure:"
Write-Output "  1. Launch and load a save already standing in the exterior you want."
Write-Output "  2. Capture immediately, before walking -- residency grows with distance travelled."
Write-Output "  3. captureprofile.ps1 -Mode Restore    to put your settings back."
Write-Output ""
Write-Output "The capture can be analysed without the toolkit, so it does not matter if it will not load."
