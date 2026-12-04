#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $AssetPack,
    [string] $InstallRoot = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\OpenMW-RTX'),
    [string] $LayerPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if (!$LayerPath) {
    $besideScript = Join-Path $PSScriptRoot 'openmw_grass.usda'
    $LayerPath = if (Test-Path -LiteralPath $besideScript -PathType Leaf) {
        $besideScript
    } else {
        Join-Path (Split-Path $PSScriptRoot -Parent) 'OpenMWRTX\openmw_grass.usda'
    }
}
$marker = Join-Path $InstallRoot '.openmw-rtx-install'
if (!(Test-Path -LiteralPath $marker -PathType Leaf) -or
    [IO.File]::ReadAllText((Get-Item -LiteralPath $marker).FullName).Trim() -ne 'OpenMW RTX standalone install v1') {
    throw 'Install the standalone OpenMW RTX preview first, or specify its directory with -InstallRoot.'
}
$pack = (Get-Item -LiteralPath $AssetPack).FullName
if ($pack.Contains('@')) { throw 'The asset pack path must not contain @.' }
$layer = [IO.File]::ReadAllText((Get-Item -LiteralPath $LayerPath).FullName)
$assetReference = '@\./(?:OpenMWGrass|EManMorrowind_RTX)/([^@\r\n]+)@'
$prototypes = [regex]::Matches($layer, $assetReference) |
    ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique
if (!$prototypes) { throw 'The supplied layer has no grass asset references.' }
foreach ($prototype in $prototypes) {
    if ([IO.Path]::IsPathRooted($prototype) -or $prototype -match '(^|[/\\])\.\.([/\\]|$)' -or
        !(Test-Path -LiteralPath (Join-Path $pack $prototype) -PathType Leaf)) {
        throw "The grass asset pack is missing an expected prototype at $prototype"
    }
}
$modDir = Join-Path $InstallRoot 'Profile\rtx-remix\mods\OpenMWGrass'
$target = Join-Path $modDir 'mod.usda'
$prefix = '@' + $pack.Replace('\', '/').TrimEnd('/') + '/'
$linked = [regex]::Replace($layer, $assetReference, { param($match) $prefix + $match.Groups[1].Value + '@' })
if (Test-Path -LiteralPath $target) {
    if ((Get-Content -LiteralPath $target -Raw) -cne $linked) {
        throw "A different OpenMWGrass layer already exists at $target"
    }
} else {
    [IO.Directory]::CreateDirectory($modDir) | Out-Null
    $absoluteTarget = [IO.Path]::GetFullPath($target)
    $stream = [IO.File]::Open($absoluteTarget, 'CreateNew', 'Write', 'None')
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($linked)
        $stream.Write($bytes, 0, $bytes.Length)
    } finally { $stream.Dispose() }
}
Write-Host "Enabled the optional grass layer at $target"
Write-Host 'Enable your chosen OpenMW groundcover plugins in your RTX profile.'
