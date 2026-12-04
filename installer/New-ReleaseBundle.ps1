#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $EngineDirectory,
    [Parameter(Mandatory)][string] $EngineSource,
    [Parameter(Mandatory)][string] $RemixDirectory,
    [Parameter(Mandatory)][string] $RemixSource,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{40}$')][string] $EngineCommit,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{40}$')][string] $RemixCommit,
    [Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]+$')][string] $Tag,
    [switch] $LegacyDisplayApi,
    [Parameter(Mandatory)][string] $OutputDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Write-Zip {
    param([string] $Path, [string] $Directory, [hashtable] $Extras = @{})

    $zip = [IO.Compression.ZipFile]::Open($Path, 'Create')
    try {
        if ($Directory) {
            $base = (Get-Item -LiteralPath $Directory).FullName.TrimEnd('\', '/')
            Get-ChildItem -LiteralPath $base -Recurse -File | Where-Object {
                $_.Extension -notin '.pdb', '.lib', '.exp', '.ilk'
            } | ForEach-Object {
                $name = $_.FullName.Substring($base.Length + 1).Replace('\', '/')
                [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $name, 'Optimal')
            }
        }
        foreach ($entry in $Extras.GetEnumerator()) {
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $entry.Value, $entry.Key, 'Optimal')
        }
    } finally { $zip.Dispose() }
}

foreach ($required in (Join-Path $EngineDirectory 'openmw.exe'), (Join-Path $EngineDirectory 'resources'),
    (Join-Path $RemixDirectory 'd3d9.dll'), (Join-Path $RemixSource 'LICENSE'), (Join-Path $RemixSource 'ThirdPartyLicenses.txt')) {
    if (!(Test-Path -LiteralPath $required)) { throw "Packaging input missing at $required" }
}
$output = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $output) { throw "Choose a new output directory. Already exists at $output" }
foreach ($inputDir in $EngineDirectory, $RemixDirectory) {
    $inputPath = (Get-Item -LiteralPath $inputDir).FullName.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if ($output.StartsWith($inputPath, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'The output directory must be outside both build installation trees.'
    }
}
[IO.Directory]::CreateDirectory($output) | Out-Null
$engineName = 'openmw-rtx-engine-win-x64.zip'
$remixName = 'openmw-rtx-remix-win-x64.zip'
$engineZip = Join-Path $output $engineName
$remixZip = Join-Path $output $remixName
$engineLicenses = @{}
foreach ($file in 'COPYING', 'COPYING.txt', 'LICENSE', 'LICENSE.txt', 'AUTHORS.md') {
    $source = Join-Path $EngineSource $file
    if (Test-Path -LiteralPath $source -PathType Leaf) { $engineLicenses["licenses/$file"] = $source }
}
if (!$engineLicenses.Count) { throw "OpenMW license files are missing from $EngineSource." }
$licenses = @{}
foreach ($file in 'LICENSE', 'LICENSE-MIT', 'ThirdPartyLicenses.txt') {
    $source = Join-Path $RemixSource $file
    if (Test-Path -LiteralPath $source -PathType Leaf) { $licenses["licenses/$file"] = $source }
}
Write-Zip $engineZip $EngineDirectory $engineLicenses
Write-Zip $remixZip $RemixDirectory $licenses

$manifest = [ordered] @{
    schema = 1
    engine = [ordered] @{ source = "https://github.com/BrunchyChineapple/openmwrtx/releases/download/$Tag/$engineName"
        sha256 = (Get-FileHash -LiteralPath $engineZip).Hash; commit = $EngineCommit }
    remix = [ordered] @{ source = "https://github.com/BrunchyChineapple/dxvk-remix-remixplus_OpenMW/releases/download/$Tag/$remixName"
        sha256 = (Get-FileHash -LiteralPath $remixZip).Hash; commit = $RemixCommit }
    grass = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'grass-release.json') -Raw | ConvertFrom-Json
    water = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'water-release.json') -Raw | ConvertFrom-Json
}
if ($LegacyDisplayApi) { $manifest.engine['legacyDisplayApi'] = $true }
$online = Join-Path $output 'release.json'
[IO.File]::WriteAllText($online, ($manifest | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))
$manifest.engine.source = $engineName
$manifest.remix.source = $remixName
[IO.File]::WriteAllText((Join-Path $output 'release-offline.json'), ($manifest | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))

$setup = @{ 'release.json' = $online }
foreach ($file in 'Install OpenMW RTX.cmd', 'Install-OpenMW-RTX.ps1', 'Start-OpenMW-RTX.ps1', 'Uninstall-OpenMW-RTX.ps1',
    'OpenMW-RTX-Shortcuts.ps1', 'OpenMW RTX.ico', 'New-OpenMWMoonMap.cs') {
    $setup[$file] = Join-Path $PSScriptRoot $file
}
foreach ($preset in (Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'weather') -Filter '*.conf' -File)) {
    $setup["weather/$($preset.Name)"] = $preset.FullName
}
$distribution = Split-Path -Parent $PSScriptRoot
$setup['README.md'] = Join-Path $distribution 'README.md'
$setup['optional-grass/openmw_grass.usda'] = Join-Path $distribution 'OpenMWRTX/openmw_grass.usda'
$setup['optional-grass/grasshashes.json'] = Join-Path $distribution 'tools/scatter/grasshashes.json'
$setup['optional-grass/Enable-OpenMWRTXGrass.ps1'] = Join-Path $PSScriptRoot 'Enable-OpenMWRTXGrass.ps1'
Write-Zip (Join-Path $output 'openmw-rtx-setup-win-x64.zip') '' $setup
Get-ChildItem -LiteralPath $output -File | Select-Object Name, Length
