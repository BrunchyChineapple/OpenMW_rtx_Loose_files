# Bring this project's sampling settings to parity with the MGE-XE project.
#
# Derived from parity.py, which diffed the two captures' embedded remix_config -- the runtime's live
# option state at capture time, so it already accounts for conf files, quality presets, developer-menu
# changes and host pushes.
#
# Only the quality-classified differences are applied, and not all of them. Excluded deliberately:
# art direction (tone mapping, sky, clouds, weather -- 125 differences), per-title texture tag lists,
# host-driven fog values that remixsky.cpp pushes per frame, and every setting where this project is
# already ahead (view distance 65000 vs 40000, RTX IO on vs off, real volumetrics vs depth fog).
#
# Which file each setting goes in matters. user.conf is the User layer and outranks rtx.conf for
# options carrying RtxOptionFlags::UserSetting, and three of these are already present in user.conf at
# the lower value -- editing rtx.conf alone would have been silently ineffective.

param(
    [string]$GameDir = "c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW",
    [string]$BackupDir = "c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW",
    [switch]$Restore,
    [switch]$WhatIf
)

# name -> @{ Value; File; Why }
$changes = [ordered]@{
    # Below the shipped default for no apparent reason, and named directly by the user.
    "rtx.di.enableBestLightSampling" = @{
        Value = "True"; File = "user.conf"
        Why = "default is true; ours was False. Includes the best light from the previous frame's neighbourhood in initial sampling."
    }
    "rtx.di.initialSampleCount" = @{
        Value = "64"; File = "user.conf"
        Why = "default is 4, ours was 3, MGE-XE uses 64. Lights considered from the global pool per RTXDI sample. The largest frame-time cost in this set."
    }
    # Documented in-source as the higher quality option, and ours sat on the lower one.
    "rtx.rayreconstruction.model" = @{
        Value = "1"; File = "user.conf"
        Why = "0 = CNN, 1 = Transformer (higher quality), per the option's own documentation. Default is 1."
    }
    # Ours holds 10 GiB back from the texture budget; the shipped default and MGE-XE both use 2.
    "rtx.adaptiveResolutionReservedGPUMemoryGiB" = @{
        Value = "2"; File = "rtx.conf"
        Why = "subtracted from the texture manager's available memory. Ours reserved 10 GiB away; default and MGE-XE are both 2."
    }
    "rtx.texturemanager.budgetPercentageOfAvailableVram" = @{
        Value = "100"; File = "rtx.conf"
        Why = "share of available VRAM the texture manager may use. MGE-XE runs 100 against the default 50, and lands at the same total VRAM."
    }
    # Reduce acceleration-structure rebuild churn. Costs memory, buys stability.
    "rtx.numFramesToKeepBLAS" = @{
        Value = "4"; File = "rtx.conf"
        Why = "frames a BLAS is kept before release. MGE-XE uses 4 against a default of 1, which reduces rebuild churn."
    }
    "rtx.numFramesToKeepInstances" = @{
        Value = "4"; File = "rtx.conf"
        Why = "frames an instance is kept before release. Same reasoning as numFramesToKeepBLAS."
    }
}

function Backup-One([string]$path, [string]$stamp) {
    $name = [System.IO.Path]::GetFileName($path)
    $target = Join-Path $BackupDir "$name.$stamp.parity.bak"
    Copy-Item -LiteralPath $path -Destination $target -Force
    Write-Output "  backed up $name -> $(Split-Path -Leaf $target)"
}

if ($Restore) {
    $found = $false
    foreach ($name in @("user.conf", "rtx.conf")) {
        $latest = Get-ChildItem -LiteralPath $BackupDir -Filter "$name.*.parity.bak" -File -ErrorAction SilentlyContinue |
                  Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $latest) { Write-Output "no parity backup for $name"; continue }
        Copy-Item -LiteralPath $latest.FullName -Destination (Join-Path $GameDir $name) -Force
        Write-Output "restored $name from $($latest.Name)"
        $found = $true
    }
    if (-not $found) { exit 1 }
    exit 0
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$byFile = @{}
foreach ($name in $changes.Keys) {
    $f = $changes[$name].File
    if (-not $byFile.ContainsKey($f)) { $byFile[$f] = @() }
    $byFile[$f] += $name
}

Write-Output "applying $($changes.Count) settings across $($byFile.Keys.Count) files"
Write-Output ""

foreach ($file in $byFile.Keys) {
    $path = Join-Path $GameDir $file
    if (-not (Test-Path -LiteralPath $path)) { Write-Output "MISSING $path"; continue }

    Write-Output "=== $file"
    if (-not $WhatIf) { Backup-One $path $stamp }

    $lines = [System.Collections.ArrayList]::new()
    Get-Content -LiteralPath $path | ForEach-Object { [void]$lines.Add($_) }

    foreach ($name in $byFile[$file]) {
        $value = $changes[$name].Value
        $pattern = "^\s*$([regex]::Escape($name))\s*="
        $index = -1
        for ($i = 0; $i -lt $lines.Count; $i++) {
            if ($lines[$i] -match $pattern) { $index = $i; break }
        }
        if ($index -ge 0) {
            $before = ($lines[$index] -split '=', 2)[1].Trim()
            if ($before -eq $value) {
                Write-Output ("  {0,-52} already {1}" -f $name, $value)
                continue
            }
            $lines[$index] = "$name = $value"
            Write-Output ("  {0,-52} {1} -> {2}" -f $name, $before, $value)
        } else {
            [void]$lines.Add("$name = $value")
            Write-Output ("  {0,-52} (added) -> {1}" -f $name, $value)
        }
    }

    if (-not $WhatIf) {
        Set-Content -LiteralPath $path -Value $lines -Encoding utf8
    }
    Write-Output ""
}

if ($WhatIf) {
    Write-Output "WhatIf: nothing written."
} else {
    Write-Output "Undo with:  applyparity.ps1 -Restore"
    Write-Output ""
    Write-Output "Watch for on the next run:"
    Write-Output "  frame time -- di.initialSampleCount 3 -> 64 is the expensive one here by a wide margin"
    Write-Output "  VRAM       -- texture budget 50% -> 100% and the BLAS/instance retention both cost memory"
    Write-Output "  read both with:  .\vramsplit.ps1   (baseline: driver 11,328 MiB, outside 4,475 MiB)"
}
