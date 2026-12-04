#requires -Version 5.1
[CmdletBinding()]
param([switch] $Check, [switch] $Launcher)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$id = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'active-release.txt')).Trim()
if ($id -notmatch '^[0-9a-f]{16}-[0-9a-f]{16}$') { throw 'The active OpenMW RTX release marker is invalid.' }
$version = Join-Path $PSScriptRoot "Versions\$id"
$profile = Join-Path $PSScriptRoot 'Profile'
$exe = Join-Path $version $(if ($Launcher) { 'Engine\openmw-launcher.exe' } else { 'Engine\openmw.exe' })
$resources = Join-Path $version 'Engine\resources'
$runtime = Join-Path $version 'Remix\d3d9.dll'
$runtimeConfig = Join-Path $profile 'rtx.conf'
foreach ($file in $exe, $runtime, $runtimeConfig, (Join-Path $profile 'openmw.cfg')) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "OpenMW RTX needs $file" }
}
if (!(Test-Path -LiteralPath $resources -PathType Container)) { throw "OpenMW RTX needs $resources" }
$launchArgs = @()
if ($Launcher) {
    $localConfig = [IO.File]::ReadAllText((Join-Path $version 'Engine\openmw.cfg'))
    $includes = [regex]::Matches($localConfig, '(?im)^[ \t]*config[ \t]*=[^\r\n]+')
    if ($includes.Count -ne 1 -or $includes[0].Value -cne 'config="../../../Profile"') {
        throw 'Run the latest OpenMW RTX setup to isolate the bundled launcher.'
    }
} else {
    $launchArgs = @('--replace', 'config', '--config', $profile, '--user-data', $profile, '--resources', $resources)
}
if ($Check) {
    [pscustomobject] @{ Executable = $exe; Remix = $runtime; WorkingDirectory = $profile; Arguments = $launchArgs }
    return
}

$env:OPENMW_REMIX = '1'
$env:OPENMW_REMIX_DLL = $runtime
$env:OPENMW_REMIX_PRESENT = '1'
$env:OPENMW_REMIX_READBACK = '0'
$env:DXVK_USE_RTXIO = 'False'
$env:DXVK_RTX_CONFIG_FILE = $runtimeConfig
$env:DXVK_LOG_PATH = Join-Path $profile 'remix-logs'
$release = Get-Content -LiteralPath (Join-Path $version 'release.json') -Raw | ConvertFrom-Json
# These engines allocate the 384-byte API buffer that the legacy display hooks fill.
$legacyDisplay = @('a61f5979ea54f5a339ae3f4c6e1caad617466e83', '00ecf11e31aa2bb570f0f2185b247a37a80d4561')
$useLegacyDisplay = if ($release.engine.PSObject.Properties['legacyDisplayApi']) {
    $release.engine.legacyDisplayApi -eq $true
} else {
    $release.engine.commit -in $legacyDisplay
}
$env:DXVK_REMIX_LEGACY_DISPLAY_API = if ($useLegacyDisplay) { '1' } else { $null }
$start = @{ FilePath = $exe; WorkingDirectory = $profile; Wait = $true; PassThru = $true }
if ($launchArgs.Count) { $start.ArgumentList = ($launchArgs | ForEach-Object { '"' + $_ + '"' }) -join ' ' }
$process = Start-Process @start
exit $process.ExitCode
