# A/B the neural radiance cache in our own game, and measure it with our own instrumentation.
#
# Why this is the right test now. Our game runtime ships the post-regression NRC stack bit-for-bit
# identical to the toolkit build that regressed: NRC_Vulkan.dll, cudart64_13.dll, nvrtc64_130_0.dll and
# nvrtc-builtins64_133.dll all hash-match the broken toolkit, while the working toolkit carries the
# CUDA 12 generation instead. The DLL swap that would have proved this on the toolkit side is
# impossible -- those two builds differ by an entire platform (USD library renaming, Python 3.10 vs
# 3.11, TBB vs TBB12, CUDA 12 vs 13), so no file-level substitution can bridge them.
#
# But we do not need the toolkit to answer it. Our engine already logs the runtime's allocator
# breakdown, and the bucket that dominates is the one nothing inside a capture could ever explain:
# 4,475 MiB of 11,328 MiB reported as "outside the allocator", which our own comment attributes to
# "DLSS and NGX working memory, raytracing pipeline state, bindless descriptor pools, NRC". NRC's CUDA
# allocations are invisible to Remix's allocator by construction, so that is exactly where a bloated
# NRC would hide.
#
# So: switch the indirect integrator off NRC, play the same interior, and compare the breakdown.
#
#   ReSTIR GI (1) rather than Importance Sampled (0), because 0 is documented as a reference mode that
#   produces the noisiest output. ReSTIR still does real GI, so the comparison isolates NRC rather than
#   conflating it with "GI turned off".
#
# Written into user.conf rather than rtx.conf: integrateIndirectMode carries the UserSetting flag, and
# the User layer outranks the base config for those. graphicsPreset is already Custom in user.conf, so
# the Quality layer will not shadow the write.

param(
    [ValidateSet("NRC", "ReSTIR", "ImportanceSampled", "Status", "Restore")]
    [string]$Mode = "Status",
    [string]$UserConf = "c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\user.conf",
    [string]$BackupDir = "c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW"
)

$optionName = "rtx.integrateIndirectMode"
$values = @{ ImportanceSampled = 0; ReSTIR = 1; NRC = 2 }

if (-not (Test-Path -LiteralPath $UserConf)) { throw "no user.conf at $UserConf" }

function Get-Current {
    $line = Select-String -LiteralPath $UserConf -Pattern "^\s*$([regex]::Escape($optionName))\s*=" |
            Select-Object -First 1
    if (-not $line) { return $null }
    return ($line.Line -split '=', 2)[1].Trim()
}

if ($Mode -eq "Status") {
    $cur = Get-Current
    if ($null -eq $cur) {
        Write-Output "$optionName is not set in user.conf -- the runtime default applies, which is 2 (NeuralRadianceCache)."
    } else {
        $name = ($values.GetEnumerator() | Where-Object { $_.Value -eq [int]$cur }).Key
        Write-Output "$optionName = $cur  ($name)"
    }
    Write-Output ""
    Write-Output "backups of user.conf in $BackupDir :"
    Get-ChildItem -LiteralPath $BackupDir -Filter "user.conf.*.bak" -File -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 5 |
        ForEach-Object { Write-Output ("  {0}  {1}" -f $_.Name, $_.LastWriteTime) }
    exit 0
}

if ($Mode -eq "Restore") {
    $latest = Get-ChildItem -LiteralPath $BackupDir -Filter "user.conf.*.bak" -File -ErrorAction SilentlyContinue |
              Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $latest) { Write-Output "no backup found in $BackupDir"; exit 1 }
    Copy-Item -LiteralPath $latest.FullName -Destination $UserConf -Force
    Write-Output "restored user.conf from $($latest.Name)"
    exit 0
}

# Timestamped backup, per this project's convention, before any edit.
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = Join-Path $BackupDir "user.conf.$stamp.bak"
Copy-Item -LiteralPath $UserConf -Destination $backup -Force
Write-Output "backed up user.conf -> $(Split-Path -Leaf $backup)"

$target = $values[$Mode]
$lines = Get-Content -LiteralPath $UserConf
$pattern = "^\s*$([regex]::Escape($optionName))\s*="
if ($lines -match $pattern) {
    $lines = $lines | ForEach-Object {
        if ($_ -match $pattern) { "$optionName = $target" } else { $_ }
    }
    Write-Output "updated existing $optionName"
} else {
    $lines += "$optionName = $target"
    Write-Output "added $optionName"
}
Set-Content -LiteralPath $UserConf -Value $lines -Encoding utf8

Write-Output "$optionName = $target  ($Mode)"
Write-Output ""
Write-Output "Now run the game, stand in the same interior for ~30 seconds so several VRAM samples land,"
Write-Output "then read the breakdown:"
Write-Output ""
Write-Output "    .\vramsplit.ps1"
Write-Output ""
Write-Output "Baseline to compare against, same interior with NRC active:"
Write-Output "    driver 11,328 MiB   allocator 6,853   accel 434   matTex 1,113   rTgts 3,460"
Write-Output "    outside the allocator 4,475 MiB   <- the bucket NRC lives in"
Write-Output ""
Write-Output "Undo with:  nrcab.ps1 -Mode Restore"
