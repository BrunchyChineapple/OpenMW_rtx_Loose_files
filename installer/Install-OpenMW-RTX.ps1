#requires -Version 5.1
[CmdletBinding()]
param(
    [string] $Morrowind,
    [string] $InstallRoot = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\OpenMW-RTX'),
    [string] $ManifestPath,
    [switch] $OfferGrass,
    [switch] $WithGrass,
    [switch] $OfferOpenPBR,
    [switch] $WithOpenPBR,
    [switch] $OfferDesktopShortcut,
    [switch] $WithDesktopShortcut
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem
. (Join-Path $PSScriptRoot 'OpenMW-RTX-Shortcuts.ps1')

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

function Set-EngineProfile {
    param([string] $Path)

    $original = [IO.File]::ReadAllText($Path)
    $base = [regex]::Replace($original, '(?im)^[ \t]*(config|user-data|data-local)[ \t]*=[^\r\n]*(?:\r?\n|$)', '')
    # OpenMW resolves these paths relative to Versions/<release>/Engine.
    $profilePaths = @('config="../../../Profile"', 'user-data="../../../Profile"', 'data-local="../../../Profile/Data"')
    $isolated = ($profilePaths -join "`r`n") + "`r`n" + $base
    if ($isolated -cne $original) { Write-InstallFile $Path $isolated }
}

function Set-RTXPreviewDefaults {
    param([string] $SettingsPath)

    $original = if (Test-Path -LiteralPath $SettingsPath -PathType Leaf) { [IO.File]::ReadAllText($SettingsPath) } else { '' }
    $lines = [Collections.Generic.List[string]]::new()
    if ($original) { $lines.AddRange([string[]]($original.TrimEnd("`r", "`n") -split '\r?\n')) }
    $defaults = [ordered] @{
        # Cover near terrain as well as distant chunks. OpenMW's minimum Morrowind chunk size is 1/8 cell.
        Terrain = [ordered] @{ 'composite map level' = '-3'; 'composite map resolution' = '512' }
        Remix = [ordered] @{ 'terrain composite' = 'true'; 'cull margin' = '3072'; 'fog end transmittance' = '0.72' }
    }
    $changed = $false
    foreach ($section in $defaults.Keys) {
        $start = $lines.FindIndex([Predicate[string]]{ param($line) $line.Trim() -eq "[$section]" })
        if ($start -lt 0) {
            if ($lines.Count -gt 0) { $lines.Add('') }
            $lines.Add("[$section]")
            $start = $lines.Count - 1
        }
        $end = $start + 1
        $keys = @{}
        while ($end -lt $lines.Count -and $lines[$end] -notmatch '^\s*\[') {
            if ($lines[$end] -match '^\s*([^#;=]+?)\s*=') { $keys[$Matches[1].Trim()] = $true }
            $end++
        }
        foreach ($key in $defaults[$section].Keys) {
            if (!$keys.ContainsKey($key)) {
                $lines.Insert($end, "$key = $($defaults[$section][$key])")
                $end++
                $changed = $true
            }
        }
    }
    if ($changed) { Write-InstallFile $SettingsPath (($lines -join "`r`n") + "`r`n") }
}

function Set-RTXWeatherDefaults {
    param([string] $Path)

    $exists = Test-Path -LiteralPath $Path -PathType Leaf
    $original = if ($exists) { [IO.File]::ReadAllText($Path) } else { '' }
    $config = if ($exists) { $original } else { '# RTX Remix settings for this profile.' }
    $oldStock = $exists -and (Get-FileHash -LiteralPath $Path).Hash -eq
        'D0B9F136958B4AFFCD6104512057BE2B5F248CB3523AD2A30EF97D785BEE997D'
    $userPath = Join-Path (Split-Path -Parent $Path) 'user.conf'
    $userOriginal = if (Test-Path -LiteralPath $userPath -PathType Leaf) { [IO.File]::ReadAllText($userPath) } else { '' }
    $user = $userOriginal
    if ($oldStock) {
        $config = $config.Replace('rtx.volumetrics.froxelGridResolutionScale = 4', 'rtx.volumetrics.froxelGridResolutionScale = 3')
        $user = [regex]::Replace($user, '(?m)^rtx\.volumetrics\.froxelGridResolutionScale[ \t]*=[ \t]*4[ \t]*(?=\r?$)',
            'rtx.volumetrics.froxelGridResolutionScale = 3')
        $user = [regex]::Replace($user, '(?m)^rtx\.volumetrics\.enable[ \t]*=[ \t]*True[ \t]*(?:\r?\n|$)', '')
    }
    $config = [regex]::Replace($config, '(?m)^rtx\.atmosphere\.sunIlluminance[ \t]*=[ \t]*24,[ \t]*20,[ \t]*14[ \t]*(?=\r?$)',
        'rtx.atmosphere.sunIlluminance = 20.5, 20.5, 20.5')
    $userDefaults = [ordered] @{
        'rtx.volumetrics.froxelGridResolutionScale' = '3'
        'rtx.volumetrics.fogDensityDecoupleFromColor' = 'True'
        'rtx.volumetrics.fogDensityReferenceTransmittance' = '0.8'
        'rtx.atmosphere.nightGainStops' = '8'
    }
    $userAdditions = foreach ($key in $userDefaults.Keys) {
        $prefix = '(?m)^[ \t]*' + [regex]::Escape($key) + '[ \t]*=[ \t]*'
        $pattern = $prefix + '([^\r\n]+)(?:\r?\n|$)'
        $stored = [regex]::Matches($config, $pattern)
        if ($user -notmatch $prefix) {
            $value = if ($stored.Count) { $stored[$stored.Count - 1].Groups[1].Value.Trim() } else { $userDefaults[$key] }
            "$key = $value"
        }
        $config = [regex]::Replace($config, $pattern, '')
    }
    if ($userAdditions) {
        $user = (($user.TrimEnd("`r", "`n"), ($userAdditions -join "`r`n")) -join "`r`n").TrimStart("`r", "`n") + "`r`n"
    }
    if ($user -cne $userOriginal) { Write-InstallFile $userPath $user }
    $defaults = [ordered] @{
        'rtx.volumetrics.fogAmbientBrightness' = '1'
        'rtx.bloom.burnIntensity' = '0.3'
        'rtx.bloom.steps' = '3'
        'rtx.weather.followGame' = 'True'
        # Remix resolves this setting relative to Versions/<release>/Engine.
        'rtx.weather.presetDirectory' = '../../../Profile/rtx-remix/weather'
        'rtx.atmosphere.timeCycleEnable' = 'False'
        'rtx.atmosphere.sunSize' = '0.82'
        'rtx.atmosphere.sunIlluminance' = '20.5, 20.5, 20.5'
        'rtx.atmosphere.realMoonEnabled' = 'False'
        'rtx.atmosphere.moon0.angularDiameter' = '3.5'
        'rtx.atmosphere.moon1.angularDiameter' = '10.0'
        'rtx.atmosphere.moon0.color' = '0.4, 0.4, 0.4'
        'rtx.atmosphere.moon1.color' = '0.08, 0.08, 0.08'
    }
    $missing = foreach ($key in $defaults.Keys) {
        if ($config -notmatch ('(?m)^[ \t]*' + [regex]::Escape($key) + '[ \t]*=')) {
            "$key = $($defaults[$key])"
        }
    }
    if ($missing) {
        $config = $config.TrimEnd("`r", "`n") + "`r`n" + ($missing -join "`r`n") + "`r`n"
    }
    if ($config -cne $original) { Write-InstallFile $Path $config }
}

function Install-WeatherPresets {
    param([string] $Profile)

    $target = Join-Path $Profile 'rtx-remix\weather'
    [IO.Directory]::CreateDirectory($target) | Out-Null
    $previousDefaults = @{
        'OpenMW-clear.conf' = @('384F772771F0474E06E99A06DC2CFA8923E2FC01A7D4F24EEE367A6E8091A434',
            '579E931533206E2992A2BB7C1E9CFACA7291365B0DA1E3C587D5420EC3529480')
        'OpenMW-partlyCloudy.conf' = @('0D2F3AA4BDE258E04962E9DB763478E19C1E9F783AFC93ECF2720863BFEF81A7',
            'FB05F3276B1BACA5AB14789D83B2AA5EF7710B495E02E5C557F663AA5A9A0272')
    }
    foreach ($preset in (Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'weather') -Filter '*.conf' -File)) {
        $path = Join-Path $target $preset.Name
        if (!(Test-Path -LiteralPath $path) -or ($previousDefaults.ContainsKey($preset.Name) -and
            (Get-FileHash -LiteralPath $path).Hash -in $previousDefaults[$preset.Name])) {
            Write-InstallFile $path ([IO.File]::ReadAllText($preset.FullName))
        }
    }
}

function Find-MorrowindArchive {
    param([string] $Data, [string] $Config)

    if ($Data) { return Join-Path $Data 'Morrowind.bsa' }
    foreach ($line in [IO.File]::ReadLines($Config)) {
        if ($line -notmatch '^[ \t]*data[ \t]*=[ \t]*(.+?)[ \t]*$') { continue }
        $folder = $Matches[1].Trim('"').Replace('&&', '&')
        if (![IO.Path]::IsPathRooted($folder)) { $folder = Join-Path (Split-Path -Parent $Config) $folder }
        $archive = Join-Path $folder 'Morrowind.bsa'
        if (Test-Path -LiteralPath $archive -PathType Leaf) { return $archive }
    }
    throw 'Could not find Morrowind.bsa in the RTX profile. Run setup with -Morrowind and the path to your game.'
}

function Install-MoonMaps {
    param([string] $Profile, [string] $Data, [string] $Config, [string] $Engine, [string] $Stage)

    $target = Join-Path $Profile 'rtx-remix\nightsky'
    [IO.Directory]::CreateDirectory($target) | Out-Null
    $maps = [ordered] @{ 'moon_game0.bin' = 'tx_secunda_full.dds'; 'moon_game1.bin' = 'tx_masser_full.dds' }
    $missing = @($maps.Keys | Where-Object { !(Test-Path -LiteralPath (Join-Path $target $_) -PathType Leaf) })
    if (!$missing.Count) { return }
    if (!('OpenMWMoonMap' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'New-OpenMWMoonMap.cs') }
    $archive = Find-MorrowindArchive $Data $Config
    $scratch = Join-Path $Stage 'Moons'
    [IO.Directory]::CreateDirectory($scratch) | Out-Null
    $extractor = Join-Path $Engine 'bsatool.exe'
    foreach ($name in $missing) {
        $texture = $maps[$name]
        & $extractor extract $archive "textures/$texture" $scratch | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Could not extract $texture from $archive" }
        $map = Join-Path $scratch $name
        [OpenMWMoonMap]::Write((Join-Path $scratch $texture), $map)
        [IO.File]::Move($map, (Join-Path $target $name))
    }
    Write-Host 'Generated the Masser and Secunda surface maps from your Morrowind data.'
}

function New-InstallStage {
    param([string] $Versions)

    $path = Join-Path $Versions ('.install-' + [guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($path) | Out-Null
    $path
}

function Move-InstallDirectory {
    param([string] $Source, [string] $Destination)

    # Windows can deny a directory move while another process has an extracted file open.
    $retryDelays = 100, 250, 500, 1000, 2000, 4000
    for ($attempt = 0; ; $attempt++) {
        try {
            [IO.Directory]::Move($Source, $Destination)
            return
        } catch [System.Management.Automation.MethodInvocationException] {
            $failure = $_.Exception.GetBaseException()
            if ($attempt -ge $retryDelays.Count -or $failure.HResult -notin 0x80070005, 0x80070020, 0x80070021 -or
                ![IO.Directory]::Exists($Source) -or [IO.Directory]::Exists($Destination) -or [IO.File]::Exists($Destination)) {
                throw
            }
            $delay = $retryDelays[$attempt]
            Write-Verbose ("Windows denied the move to '{0}' (0x{1:X8}). Retrying in {2} ms." -f $Destination, $failure.HResult, $delay)
            Start-Sleep -Milliseconds $delay
        }
    }
}

function Expand-PreviewAddon {
    param($Asset, [string] $Name, [string] $Stage)

    if (!$Asset.source -or $Asset.sha256 -notmatch '^[0-9a-f]{64}$') {
        throw "The $Name archive needs a download and SHA-256 checksum in the release manifest."
    }
    $zip = Join-Path $Stage "$Name.zip"
    Get-ReleaseArchive $Asset 'OpenMW_rtx_Loose_files' $zip
    $unpacked = Join-Path $Stage $Name
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $unpacked)
    $unpacked
}

function Confirm-SetupChoice {
    param([string] $Message)

    Add-Type -AssemblyName System.Windows.Forms
    $answer = [Windows.Forms.MessageBox]::Show(
        $Message,
        'OpenMW RTX setup',
        [Windows.Forms.MessageBoxButtons]::YesNo,
        [Windows.Forms.MessageBoxIcon]::Question,
        [Windows.Forms.MessageBoxDefaultButton]::Button2
    )
    $answer -eq [Windows.Forms.DialogResult]::Yes
}

function Enable-OpenPBRPreview {
    param([string] $Path)

    $original = [IO.File]::ReadAllText($Path)
    $config = $original
    foreach ($key in 'rtx.opaqueMaterial.enableOpenPbrOpaqueBase', 'rtx.opaqueMaterial.enableOpenPbrLayeredDiffuse') {
        $pattern = '(?m)^[ \t]*' + [regex]::Escape($key) + '[ \t]*=[^\r\n]*'
        if ($config -match $pattern) {
            $config = [regex]::Replace($config, $pattern, "$key = True")
        } else {
            $config = $config.TrimEnd("`r", "`n") + "`r`n$key = True`r`n"
        }
    }
    if ($config -ceq $original) { return }
    if ($WithOpenPBR -or (Confirm-SetupChoice 'Enable experimental OpenPBR shading for this RTX profile?')) {
        Write-InstallFile $Path $config
        Write-Host 'Enabled experimental OpenPBR shading for this RTX profile.'
    }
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
$water = if ($manifest.PSObject.Properties['water']) { $manifest.water }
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
        Set-EngineProfile (Join-Path $payload 'Engine\openmw.cfg')
        Copy-Item -LiteralPath $ManifestPath -Destination (Join-Path $payload 'release.json')
        Move-InstallDirectory $payload $version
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
    Get-ChildItem -LiteralPath $versions -Directory | Where-Object {
        $_.Name -match '^[0-9a-f]{16}-[0-9a-f]{16}$' -and !($_.Attributes -band [IO.FileAttributes]::ReparsePoint)
    } | ForEach-Object {
        $localConfig = Join-Path $_.FullName 'Engine\openmw.cfg'
        if (Test-Path -LiteralPath $localConfig -PathType Leaf) { Set-EngineProfile $localConfig }
    }
    Set-RTXPreviewDefaults (Join-Path $profile 'settings.cfg')
    Set-RTXWeatherDefaults (Join-Path $profile 'rtx.conf')
    Install-WeatherPresets $profile
    $nightSky = Join-Path $profile 'rtx-remix\nightsky'
    if (!(Test-Path -LiteralPath (Join-Path $nightSky 'moon_game0.bin') -PathType Leaf) -or
        !(Test-Path -LiteralPath (Join-Path $nightSky 'moon_game1.bin') -PathType Leaf)) {
        if (!$stage) { $stage = New-InstallStage $versions }
        Install-MoonMaps $profile $data $config (Join-Path $version 'Engine') $stage
    }

    $waterFolder = Join-Path $profile 'rtx-remix\water'
    if ($water -and !(Test-Path -LiteralPath $waterFolder)) {
        if (!$stage) { $stage = New-InstallStage $versions }
        $source = Join-Path (Expand-PreviewAddon $water 'Water' $stage) 'water'
        if (!(Test-Path -LiteralPath (Join-Path $source 'CommonWaterNormalsFlipbook.dds') -PathType Leaf)) {
            throw 'The water archive is missing its normal-map flipbook.'
        }
        Move-InstallDirectory $source $waterFolder
        Write-Host "Installed the animated water texture in $waterFolder"
    }
    if ($water -and $water.PSObject.Properties['credits']) {
        $waterCredits = Join-Path $waterFolder 'CREDITS.txt'
        if ((Test-Path -LiteralPath $waterCredits -PathType Leaf) -and
            [IO.File]::ReadAllText($waterCredits).TrimEnd() -ceq 'Animated water normal map by E-Man. Included in OpenMW RTX with permission.') {
            Write-InstallFile $waterCredits ($water.credits.TrimEnd() + [Environment]::NewLine)
        }
    }

    foreach ($script in 'Start-OpenMW-RTX.ps1', 'Uninstall-OpenMW-RTX.ps1', 'OpenMW-RTX-Shortcuts.ps1') {
        Write-InstallFile (Join-Path $InstallRoot $script) ([IO.File]::ReadAllText((Join-Path $PSScriptRoot $script)))
    }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'OpenMW RTX.ico') -Destination (Join-Path $InstallRoot 'OpenMW RTX.ico') -Force
    Write-InstallFile (Join-Path $InstallRoot 'OpenMW RTX.cmd') @'
@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-OpenMW-RTX.ps1" %*
if errorlevel 1 pause
'@
    Write-InstallFile (Join-Path $InstallRoot 'OpenMW RTX Launcher.cmd') @'
@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-OpenMW-RTX.ps1" -Launcher %*
if errorlevel 1 pause
'@
    Write-InstallFile (Join-Path $InstallRoot 'Uninstall OpenMW RTX.cmd') @'
@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Uninstall-OpenMW-RTX.ps1" -InstallRoot "%~dp0."
if errorlevel 1 pause
'@
    Write-InstallFile (Join-Path $InstallRoot 'active-release.txt') ($id + "`r`n")
    $launcherLink = Join-Path $InstallRoot 'OpenMW RTX Launcher.lnk'
    if (!(Get-Item -LiteralPath $launcherLink -Force -ErrorAction SilentlyContinue)) {
        New-OpenMWRTXShortcut $launcherLink $InstallRoot
    }
    Write-Host "Installed OpenMW RTX in $InstallRoot"
    Write-Host "Launch with $(Join-Path $InstallRoot 'OpenMW RTX.cmd')"
    Write-Host "Manage mods with $launcherLink"
    Write-Host "Uninstall with $(Join-Path $InstallRoot 'Uninstall OpenMW RTX.cmd')"
    Write-Host "Profile and mods are in $profile"

    if ($WithOpenPBR -or $OfferOpenPBR) {
        Enable-OpenPBRPreview (Join-Path $profile 'rtx.conf')
    }

    if ($WithDesktopShortcut -or $OfferDesktopShortcut) {
        $desktop = [Environment]::GetFolderPath('DesktopDirectory')
        $desktopLink = Get-OpenMWRTXDesktopShortcut $InstallRoot $desktop
        if (!(Test-OpenMWRTXShortcut $desktopLink $InstallRoot) -and
            ($WithDesktopShortcut -or (Confirm-SetupChoice 'Create an OpenMW RTX Launcher shortcut on your desktop?'))) {
            try {
                $desktopLink = Add-OpenMWRTXDesktopShortcut $InstallRoot $desktop
                Write-Host "Created $desktopLink"
            } catch {
                Write-Warning "OpenMW RTX is installed. The desktop shortcut could not be created. $($_.Exception.Message)"
            }
        }
    }

    $grassFolder = Join-Path $profile 'rtx-remix\mods\OpenMWGrass'
    $grassLayer = Join-Path $grassFolder 'mod.usda'
    $grassHashes = Join-Path $grassFolder 'grasshashes.json'
    $upgradeFrom = if ($grass -and $grass.PSObject.Properties['upgradeFrom']) { $grass.upgradeFrom }
    $upgradeGrass = $false
    if ($upgradeFrom -and (Test-Path -LiteralPath $grassLayer -PathType Leaf) -and
        (Test-Path -LiteralPath $grassHashes -PathType Leaf)) {
        $layerHash = (Get-FileHash -LiteralPath $grassLayer).Hash
        $meshManifestHash = (Get-FileHash -LiteralPath $grassHashes).Hash
        $upgradeGrass = [bool](@($upgradeFrom) | Where-Object { $_.layer -eq $layerHash -and $_.hashes -eq $meshManifestHash })
    }
    if ($grass -and ($OfferGrass -or $WithGrass -or $upgradeGrass)) {
        if ((Test-Path -LiteralPath $grassFolder) -and !$upgradeGrass) {
            Write-Host "Kept your existing grass folder at $grassFolder"
        } elseif ($upgradeGrass -or $WithGrass -or (Confirm-SetupChoice 'Download the optional grass replacement pack? You choose which groundcover plugins to enable in your OpenMW RTX profile.')) {
            try {
                if (!$stage) { $stage = New-InstallStage $versions }
                Write-Host 'Downloading the optional grass pack...'
                $source = Join-Path (Expand-PreviewAddon $grass 'Grass' $stage) 'OpenMWGrass'
                $sourceLayer = Join-Path $source 'mod.usda'
                if (!(Test-Path -LiteralPath $sourceLayer -PathType Leaf)) { throw 'The grass archive is missing its layer.' }
                $layer = [IO.File]::ReadAllText($sourceLayer)
                $assetRefs = [regex]::Matches($layer, '@\./((?:OpenMWGrass|EManMorrowind_RTX)/[^@\r\n]+)@')
                if (!$assetRefs.Count -or ($assetRefs | Where-Object {
                    !(Test-Path -LiteralPath (Join-Path $source $_.Groups[1].Value) -PathType Leaf)
                })) {
                    throw 'The grass archive is missing its referenced assets.'
                }
                if ($upgradeGrass) {
                    $assetName = ($assetRefs[0].Groups[1].Value -split '/')[0]
                    $assetFolder = Join-Path $grassFolder $assetName
                    if (!(Test-Path -LiteralPath $assetFolder -PathType Container)) {
                        Move-InstallDirectory (Join-Path $source $assetName) $assetFolder
                    }
                    $previousHashes = [IO.File]::ReadAllText($grassHashes)
                    Write-InstallFile $grassHashes ([IO.File]::ReadAllText((Join-Path $source 'grasshashes.json')))
                    try {
                        $sourceCredits = Join-Path $source 'CREDITS.txt'
                        if (Test-Path -LiteralPath $sourceCredits -PathType Leaf) {
                            Write-InstallFile (Join-Path $grassFolder 'CREDITS.txt') ([IO.File]::ReadAllText($sourceCredits))
                        }
                        Write-InstallFile $grassLayer $layer
                    } catch {
                        Write-InstallFile $grassHashes $previousHashes
                        throw
                    }
                } else {
                    Move-InstallDirectory $source $grassFolder
                }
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
