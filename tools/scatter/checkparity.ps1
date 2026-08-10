# Did the configured sampling settings actually survive this run?
#
# The runtime logs its resolved option values at startup, after every config layer and every preset has
# been applied. That makes the log the only trustworthy check: the values in rtx.conf and user.conf were
# being overwritten by rtx.rayreconstruction.pathTracerPreset before reaching the renderer, and user.conf
# was being rewritten with the preset's values, so reading the file back proves nothing.
#
# Run after a session. Anything reported as MISMATCH means the preset is still winning.

param(
    [string]$Log = "c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\logs\remix-dxvk.log",
    [string]$UserConf = "c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\user.conf"
)

if (-not (Test-Path -LiteralPath $Log)) { throw "no runtime log at $Log" }

# option -> the value we intend it to have after the fix
$expected = [ordered]@{
    "rtx.rayreconstruction.preserveSettingsWithRayReconstruction" = "True"
    "rtx.di.initialSampleCount"                                  = "64"
    "rtx.di.enableBestLightSampling"                             = "True"
    "rtx.rayreconstruction.model"                                = "1"
    "rtx.texturemanager.budgetPercentageOfAvailableVram"         = "100"
    "rtx.adaptiveResolutionReservedGPUMemoryGiB"                 = "2"
    "rtx.numFramesToKeepBLAS"                                    = "4"
    "rtx.numFramesToKeepInstances"                               = "4"
    "rtx.pathMaxBounces"                                         = "8"
}

Write-Output "resolved option values from the runtime log"
Write-Output ("{0,-58} {1,-10} {2,-10} {3}" -f "option", "expected", "logged", "")
$bad = 0
foreach ($name in $expected.Keys) {
    $want = $expected[$name]
    $hit = Select-String -LiteralPath $Log -Pattern ("^\s*\[[^\]]+\]\s*info:\s*" + [regex]::Escape($name) + "\s*=") |
           Select-Object -Last 1
    if (-not $hit) {
        # The startup dump only lists options that differ from their default, so an absent line is not
        # automatically wrong -- report it rather than guessing.
        Write-Output ("{0,-58} {1,-10} {2,-10} not logged (may be at its default)" -f $name, $want, "-")
        continue
    }
    $got = ($hit.Line -split '=', 2)[1].Trim()
    $mark = if ($got -eq $want) { "ok" } else { "MISMATCH"; }
    if ($got -ne $want) { $bad++ }
    Write-Output ("{0,-58} {1,-10} {2,-10} {3}" -f $name, $want, $got, $mark)
}

Write-Output ""
if ($bad -gt 0) {
    Write-Output "$bad option(s) did not resolve to the configured value -- the preset is still overwriting them."
} else {
    Write-Output "every checked option resolved to its configured value."
}

Write-Output ""
Write-Output "user.conf as it stands now (it was previously being rewritten by the preset):"
Select-String -LiteralPath $UserConf -Pattern "initialSampleCount|enableBestLightSampling|rayreconstruction.model|spatialSamples|disocclusionSamples" |
    ForEach-Object { Write-Output ("  " + $_.Line.Trim()) }
