#requires -Version 5.1
[CmdletBinding()]
param(
    [string] $Morrowind,
    [string] $InstallRoot = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\OpenMW-RTX'),
    [string] $ManifestPath,
    [switch] $OfferGrass,
    [switch] $WithGrass
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Get-MorrowindData {
    param([string] $Path)

    if (!$Path) {
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object Windows.Forms.FolderBrowserDialog
        try {
            $dialog.Description = 'Select your installed Morrowind folder or its Data Files folder.'
            $dialog.ShowNewFolderButton = $false
            if ($dialog.ShowDialog() -ne [Windows.Forms.DialogResult]::OK) {
                throw 'Choose your Morrowind installation to continue.'
            }
            $Path = $dialog.SelectedPath
        } finally { $dialog.Dispose() }
    }
    $data = (Get-Item -LiteralPath $Path).FullName
    if (!(Test-Path -LiteralPath (Join-Path $data 'Morrowind.esm') -PathType Leaf)) {
        $data = Join-Path $data 'Data Files'
    }
    foreach ($file in 'Morrowind.esm', 'Morrowind.bsa') {
        if (!(Test-Path -LiteralPath (Join-Path $data $file) -PathType Leaf)) {
            throw "Could not find $file in $data. Select your installed copy of Morrowind."
        }
    }
    $data
}

function Get-ReleaseArchive {
    param($Asset, [string] $Repository, [string] $OutFile)

    $source = [string] $Asset.source
    $uri = $null
    if ([Uri]::TryCreate($source, [UriKind]::Absolute, [ref] $uri)) {
        $prefix = "/BrunchyChineapple/$Repository/releases/download/"
        if ($uri.Scheme -ne 'https' -or $uri.Host -ne 'github.com' -or $uri.Port -ne 443 -or
            !$uri.AbsolutePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw "The release download must be an HTTPS asset from BrunchyChineapple/$Repository."
        }
        Invoke-WebRequest -Uri $uri -UseBasicParsing -TimeoutSec 600 -OutFile $OutFile
    } else {
        if ($source -ne [IO.Path]::GetFileName($source) -or [IO.Path]::GetExtension($source) -ne '.zip') {
            throw 'An offline archive must be a ZIP file beside the manifest.'
        }
        Copy-Item -LiteralPath (Join-Path (Split-Path -Parent $ManifestPath) $source) -Destination $OutFile
    }
    if ((Get-FileHash -LiteralPath $OutFile -Algorithm SHA256).Hash -ne $Asset.sha256) {
        throw "The $Repository archive failed SHA-256 verification."
    }
}

function Write-InstallFile {
    param([string] $Path, [string] $Value)

    $pending = "$Path.$([guid]::NewGuid().ToString('N')).tmp"
    try {
        [IO.File]::WriteAllText($pending, $Value, [Text.UTF8Encoding]::new($false))
        if ([IO.File]::Exists($Path)) {
            [IO.File]::Replace($pending, $Path, [NullString]::Value)
        } else {
            [IO.File]::Move($pending, $Path)
        }
    } finally { [IO.File]::Delete($pending) }
}

function New-InstallStage {
    param([string] $Versions)

    $path = Join-Path $Versions ('.install-' + [guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($path) | Out-Null
    $path
}

function Confirm-GrassDownload {
    Add-Type -AssemblyName System.Windows.Forms
    $answer = [Windows.Forms.MessageBox]::Show(
        "Download the optional grass replacement pack? You choose which groundcover plugins to enable in your OpenMW RTX profile.",
        'OpenMW RTX setup',
        [Windows.Forms.MessageBoxButtons]::YesNo,
        [Windows.Forms.MessageBoxIcon]::Question,
        [Windows.Forms.MessageBoxDefaultButton]::Button2
    )
    $answer -eq [Windows.Forms.DialogResult]::Yes
}

if (!$ManifestPath) { $ManifestPath = Join-Path $PSScriptRoot 'release.json' }
$ManifestPath = (Get-Item -LiteralPath $ManifestPath).FullName
$manifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
if ($manifest.schema -ne 1) { throw 'This installer requires a version 1 release manifest.' }
foreach ($asset in $manifest.engine, $manifest.remix) {
    if ($asset.sha256 -notmatch '^[0-9a-f]{64}$' -or $asset.commit -notmatch '^[0-9a-f]{40}$' -or !$asset.source) {
        throw 'Each release component needs a download, SHA-256 checksum, and source commit.'
    }
}
$grass = if ($manifest.PSObject.Properties['grass']) { $manifest.grass }
if ($WithGrass -and !$grass) { throw 'This release manifest does not include the optional grass pack.' }
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)
$marker = Join-Path $InstallRoot '.openmw-rtx-install'
$profile = Join-Path $InstallRoot 'Profile'
$config = Join-Path $profile 'openmw.cfg'
if ((Test-Path -LiteralPath $InstallRoot) -and !(Test-Path -LiteralPath $marker -PathType Leaf) -and
    @(Get-ChildItem -LiteralPath $InstallRoot -Force).Count) {
    throw "Choose a new or empty directory for OpenMW RTX. The existing directory is $InstallRoot"
}
if (Test-Path -LiteralPath $marker) {
    if ([IO.File]::ReadAllText($marker).Trim() -ne 'OpenMW RTX standalone install v1') {
        throw "Could not verify the existing OpenMW RTX installation at $InstallRoot"
    }
}
$data = if ($Morrowind -or !(Test-Path -LiteralPath $config -PathType Leaf)) { Get-MorrowindData $Morrowind }

[IO.Directory]::CreateDirectory($InstallRoot) | Out-Null
$locked = [IO.File]::Open((Join-Path $InstallRoot '.install.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
$stage = $null
try {
    if (!(Test-Path -LiteralPath $marker -PathType Leaf)) {
        $otherFiles = @(Get-ChildItem -LiteralPath $InstallRoot -Force | Where-Object Name -ne '.install.lock')
        if ($otherFiles.Count) { throw "The destination changed during setup. Choose an empty directory." }
        Write-InstallFile $marker 'OpenMW RTX standalone install v1'
    }
    $versions = Join-Path $InstallRoot 'Versions'
    [IO.Directory]::CreateDirectory($versions) | Out-Null
    $id = ('{0}-{1}' -f $manifest.engine.sha256.Substring(0, 16), $manifest.remix.sha256.Substring(0, 16)).ToLowerInvariant()
    $version = Join-Path $versions $id
    if (!(Test-Path -LiteralPath $version)) {
        $stage = New-InstallStage $versions
        $payload = Join-Path $stage 'Payload'
        [IO.Directory]::CreateDirectory($payload) | Out-Null
        foreach ($part in @(
            @{ Asset = $manifest.engine; Repo = 'openmwrtx'; Folder = 'Engine'; File = 'openmw.exe' }
            @{ Asset = $manifest.remix; Repo = 'dxvk-remix-remixplus_OpenMW'; Folder = 'Remix'; File = 'd3d9.dll' }
        )) {
            Write-Host "Installing $($part.Folder)..."
            $zip = Join-Path $stage ($part.Folder + '.zip')
            Get-ReleaseArchive $part.Asset $part.Repo $zip
            $folder = Join-Path $payload $part.Folder
            [IO.Compression.ZipFile]::ExtractToDirectory($zip, $folder)
            if (!(Test-Path -LiteralPath (Join-Path $folder $part.File) -PathType Leaf)) {
                throw "The $($part.Folder) archive is missing $($part.File)."
            }
        }
        if (!(Test-Path -LiteralPath (Join-Path $payload 'Engine\resources') -PathType Container)) {
            throw 'The OpenMW archive is missing its resources directory.'
        }
        Copy-Item -LiteralPath $ManifestPath -Destination (Join-Path $payload 'release.json')
        [IO.Directory]::Move($payload, $version)
    }
    $installed = Get-Content -LiteralPath (Join-Path $version 'release.json') -Raw | ConvertFrom-Json
    if ($installed.engine.sha256 -ne $manifest.engine.sha256 -or $installed.remix.sha256 -ne $manifest.remix.sha256 -or
        !(Test-Path -LiteralPath (Join-Path $version 'Engine\openmw.exe') -PathType Leaf) -or
        !(Test-Path -LiteralPath (Join-Path $version 'Remix\d3d9.dll') -PathType Leaf)) {
        throw "Could not verify the installed release at $version."
    }

    foreach ($folder in 'Data', 'remix-logs', 'rtx-remix\mods') {
        [IO.Directory]::CreateDirectory((Join-Path $profile $folder)) | Out-Null
    }
    if (!(Test-Path -LiteralPath $config -PathType Leaf)) {
        $quotedData = $data.Replace('&', '&&')
        $quotedLocal = (Join-Path $profile 'Data').Replace('&', '&&')
        Write-InstallFile $config "data=`"$quotedData`"`r`ndata-local=`"$quotedLocal`"`r`nfallback-archive=Morrowind.bsa`r`ncontent=Morrowind.esm`r`n"
    }
    $runtimeConfig = Join-Path $profile 'rtx.conf'
    if (!(Test-Path -LiteralPath $runtimeConfig -PathType Leaf)) {
        Write-InstallFile $runtimeConfig "# Add your RTX Remix settings here.`r`nrtx.volumetrics.froxelGridResolutionScale = 4`r`n"
    }

    Write-InstallFile (Join-Path $InstallRoot 'Start-OpenMW-RTX.ps1') ([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'Start-OpenMW-RTX.ps1')))
    Write-InstallFile (Join-Path $InstallRoot 'OpenMW RTX.cmd') @'
@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-OpenMW-RTX.ps1" %*
if errorlevel 1 pause
'@
    Write-InstallFile (Join-Path $InstallRoot 'active-release.txt') ($id + "`r`n")
    Write-Host "Installed OpenMW RTX in $InstallRoot"
    Write-Host "Launch with $(Join-Path $InstallRoot 'OpenMW RTX.cmd')"
    Write-Host "Profile and mods are in $profile"

    if ($grass -and ($OfferGrass -or $WithGrass)) {
        $grassFolder = Join-Path $profile 'rtx-remix\mods\OpenMWGrass'
        if (Test-Path -LiteralPath $grassFolder) {
            Write-Host "Kept your existing grass folder at $grassFolder"
        } elseif ($WithGrass -or (Confirm-GrassDownload)) {
            try {
                if (!$grass.source -or $grass.sha256 -notmatch '^[0-9a-f]{64}$') {
                    throw 'The grass pack needs a download and SHA-256 checksum in the release manifest.'
                }
                if (!$stage) { $stage = New-InstallStage $versions }
                Write-Host 'Downloading the optional grass pack...'
                $zip = Join-Path $stage 'Grass.zip'
                Get-ReleaseArchive $grass 'OpenMW_rtx_Loose_files' $zip
                $unpacked = Join-Path $stage 'Grass'
                [IO.Compression.ZipFile]::ExtractToDirectory($zip, $unpacked)
                $source = Join-Path $unpacked 'OpenMWGrass'
                if (!(Test-Path -LiteralPath (Join-Path $source 'mod.usda') -PathType Leaf) -or
                    !(Test-Path -LiteralPath (Join-Path $source 'EManMorrowind_RTX') -PathType Container)) {
                    throw 'The grass archive is missing its layer or asset folder.'
                }
                [IO.Directory]::Move($source, $grassFolder)
                Write-Host "Installed the optional grass pack in $grassFolder"
                Write-Host 'Enable your chosen groundcover plugins in your OpenMW RTX profile.'
            } catch {
                throw "OpenMW RTX is ready to launch. The optional grass pack failed to install. $($_.Exception.Message)"
            }
        }
    }
} finally {
    if ($stage -and (Test-Path -LiteralPath $stage)) {
        $resolved = (Resolve-Path -LiteralPath $stage).Path
        if ((Split-Path -Parent $resolved) -eq $versions -and (Split-Path -Leaf $resolved) -match '^\.install-[0-9a-f]{32}$') {
            Remove-Item -LiteralPath $resolved -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    $locked.Dispose()
}
