param([switch]$Prepare, [switch]$Launcher)

$ErrorActionPreference = 'Stop'
$build = Import-PowerShellDataFile (Join-Path $PSScriptRoot 'Build.psd1')
$engine = Join-Path $PSScriptRoot 'OpenMW'
$exe = Join-Path $engine 'openmw.exe'
$dll = Join-Path $PSScriptRoot 'Remix/d3d9.dll'
$profile = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games/OpenMW'
$resources = Join-Path $engine 'resources'
$runtimeConfig = Join-Path $PSScriptRoot 'rtx.conf'
$launcherExe = Join-Path $engine 'openmw-launcher.exe'

if ((Get-FileHash -LiteralPath $exe).Hash -ne $build.OpenMW) {
  throw 'The packaged OpenMW executable differs from Build.psd1.'
}
if ((Get-FileHash -LiteralPath $dll).Hash -ne $build.Remix) {
  throw 'The packaged Remix DLL differs from Build.psd1.'
}
if (!(Test-Path -LiteralPath (Join-Path $build.GameData 'Morrowind.bsa') -PathType Leaf)) {
  throw "The shared Morrowind data is unavailable at $($build.GameData)."
}
if (!(Test-Path -LiteralPath $build.AuthoredMod -PathType Leaf)) {
  throw "The shared Remix mod is unavailable at $($build.AuthoredMod)."
}

if (!(Test-Path -LiteralPath (Join-Path $profile 'openmw.cfg') -PathType Leaf)) {
  throw "The OpenMW profile is unavailable at $profile."
}
if ($Launcher -and !(Test-Path -LiteralPath $launcherExe -PathType Leaf)) {
  throw 'The graphical OpenMW launcher is missing from the playable install.'
}

# Compose the shared mod pack from the playable install.
$wrap = Join-Path $PSScriptRoot 'rtx-remix/mods/OpenMWRTX/mod.usda'
$modSource = $build.AuthoredMod.Replace('\', '/')
$layer = @"
#usda 1.0
(
    subLayers = [
        @./ChandelierWaxOpacity.usda@,
        @$modSource@
    ]
    timeCodesPerSecond = 24
    upAxis = "Z"
)
"@
if (!(Test-Path -LiteralPath $wrap -PathType Leaf) -or [IO.File]::ReadAllText($wrap) -cne $layer) {
  [IO.File]::WriteAllText($wrap, $layer)
}
$weatherPath = (Join-Path $PSScriptRoot 'rtx-remix/weather').Replace('\', '/')
$oldConfig = [IO.File]::ReadAllText($runtimeConfig)
$newConfig = [regex]::Replace($oldConfig, '(?m)^rtx\.weather\.presetDirectory\s*=[^\r\n]*',
  "rtx.weather.presetDirectory = $weatherPath")
if ($newConfig -cne $oldConfig) {
  [IO.File]::WriteAllText($runtimeConfig, $newConfig)
}
if ($Prepare) {
  Write-Output "OpenMW verified at $PSScriptRoot using $profile"
  return
}

$env:OPENMW_REMIX = '1'
$env:OPENMW_REMIX_DLL = $dll
$env:OPENMW_REMIX_PRESENT = '1'
$env:OPENMW_REMIX_READBACK = '0'
$env:OPENMW_REMIX_TERRAIN_COMPOSITE = '1'
$env:OPENMW_REMIX_TERRAIN_LAYERS = '1'
$env:OPENMW_REMIX_CULL = '1'
$env:OPENMW_REMIX_CULL_MARGIN = '3072'
$env:OPENMW_REMIX_SCENE_LOG_FRAMES = '120'
$env:OPENMW_REMIX_GAMMA = '1'
$env:OPENMW_REMIX_STALL_STACK_MS = '0'
$env:OPENMW_REMIX_COMPOSITE_COMPRESS = '1'
$env:OPENMW_REMIX_BUDGET_NEAREST_FIRST = '1'
$env:OPENMW_REMIX_PRIMITIVE_BUDGET = '56000000'
$env:OPENMW_REMIX_UI = '0'
$env:OPENMW_REMIX_INTERIOR_EXPOSURE = '-3.69'
$env:OPENMW_REMIX_EXTERIOR_EXPOSURE = '-1.61'
$env:VK_LOADER_LAYERS_DISABLE = '~implicit~'
if (Test-Path -LiteralPath (Join-Path $engine 'dlss5-nr.addon64') -PathType Leaf) {
  $env:VK_LOADER_LAYERS_ALLOW = 'VK_LAYER_DLSS5_NR_reshade_proxy'
  $env:RESHADE_BASE_PATH_OVERRIDE = $engine
}
$env:DXVK_LOG_NO_DOUBLE_PRINT_STDERR = '1'
$env:DXVK_USE_RTXIO = 'False'
$env:DXVK_RTX_CONFIG_FILE = $runtimeConfig
$env:DXVK_REMIX_LEGACY_DISPLAY_API = '1'
$env:DXVK_OPENMW_REPLACEMENT_PROBE = '1'
$env:DXVK_OPENMW_REPLACEMENT_PIXELS = $null
$env:OPENMW_REMIX_INPUT_PROBE = $null
$env:DXVK_DUMP_SCREENSHOT_FRAME = $null
$env:DXVK_SCREENSHOT_PATH = $null
$env:DXVK_RTX_CAPTURE_ENABLE_ON_FRAME = $null
$env:RTX_CAPTURE_RENDERED_SCENE = $null
$dumpFolder = Join-Path $PSScriptRoot 'gpu-dumps'
New-Item -ItemType Directory -Path $dumpFolder -Force | Out-Null
$env:DXVK_AFTERMATH_DUMP_PATH = $dumpFolder

if ($Launcher) {
  $process = Start-Process -FilePath $launcherExe -WorkingDirectory $PSScriptRoot -PassThru
  $process.WaitForExit()
  exit $process.ExitCode
}

$arguments = @('--replace', 'config', '--config', $profile, '--user-data', $profile,
  '--resources', $resources, '--skip-menu=0')
$commandLine = ($arguments | ForEach-Object { '"' + $_ + '"' }) -join ' '
$process = Start-Process -FilePath $exe -ArgumentList $commandLine -WorkingDirectory $PSScriptRoot -PassThru
Set-Content -LiteralPath (Join-Path $PSScriptRoot 'process.pid') -Value $process.Id -Encoding ascii
$process.WaitForExit()
exit $process.ExitCode
