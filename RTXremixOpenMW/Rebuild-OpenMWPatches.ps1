#requires -Version 5.1
<#
.SYNOPSIS
Rebuilds and installs multipatch.esp and delta-merged.omwaddon for the active OpenMW load order.
.EXAMPLE
.\Rebuild-OpenMWPatches.ps1
.EXAMPLE
.\Rebuild-OpenMWPatches.ps1 -BuildOnly
Builds and validates both patches in a temporary folder without installing them.
#>
[CmdletBinding()]
param(
    [string] $ConfigPath = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\OpenMW\openmw.cfg'),
    [string] $InstallData = 'C:\rtxgames\Morrowind\Data Files',
    [string] $Tes3cmd = 'C:\rtxgames\Morrowind\Data Files\tes3cmd.exe',
    [string] $DeltaPlugin = 'C:\rtxgames\Morrowind\tools\delta_plugin.exe',
    [string] $EsmTool = 'C:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\OpenMW\esmtool.exe',
    [string] $BackupRoot = 'D:\backups\Vibe-Reverse-Engineering\OpenMW-patches',
    [switch] $BuildOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Invoke-PatchTool {
    param([string] $Executable, [string[]] $Arguments, [string] $LogPath)

    # Capture native stderr in the log in both Windows PowerShell and PowerShell 7.
    try {
        $ErrorActionPreference = 'Continue'
        $PSNativeCommandUseErrorActionPreference = $false
        $lines = @(& $Executable @Arguments 2>&1 | ForEach-Object { $_.ToString() })
        $exitCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = 'Stop' }
    [IO.File]::WriteAllLines($LogPath, [string[]] $lines)
    if ($exitCode -ne 0) {
        throw "$(Split-Path $Executable -Leaf) exited with code $exitCode. See $LogPath"
    }
    $lines
}

function Find-ActivePlugin {
    param([string] $Name)

    for ($index = $dataDirs.Count - 1; $index -ge 0; $index--) {
        $candidate = Join-Path $dataDirs[$index] $Name
        if ([IO.File]::Exists($candidate)) { return $candidate }
    }
}

function Remove-StagedLuaRecords {
    param([string] $Path)

    $bytes = [IO.File]::ReadAllBytes($Path)
    # Most plugins have no LUAL tag. Only traverse TES3 records when the tag occurs.
    if ([Text.Encoding]::ASCII.GetString($bytes).IndexOf('LUAL', [StringComparison]::Ordinal) -lt 0) { return 0 }

    $output = [IO.MemoryStream]::new()
    try {
        $removed = 0
        $offset = 0
        while ($offset -lt $bytes.Length) {
            if ($bytes.Length - $offset -lt 16) { throw "Invalid TES3 record header in $Path" }
            $tag = [Text.Encoding]::ASCII.GetString($bytes, $offset, 4)
            $length = 16L + [BitConverter]::ToUInt32($bytes, $offset + 4)
            if ($length -gt $bytes.Length - $offset) { throw "Invalid TES3 record size in $Path" }
            if ($tag -eq 'LUAL') { $removed++ }
            else { $output.Write($bytes, $offset, [int] $length) }
            $offset += [int] $length
        }
        if ($removed -gt 0) {
            # The first TES3/HEDR subrecord stores the count at byte 24 + 296.
            if ($bytes.Length -lt 324 -or [Text.Encoding]::ASCII.GetString($bytes, 0, 4) -ne 'TES3' -or
                [Text.Encoding]::ASCII.GetString($bytes, 16, 4) -ne 'HEDR' -or
                [BitConverter]::ToUInt32($bytes, 20) -lt 300) { throw "Invalid TES3 header in $Path" }
            $count = [BitConverter]::ToUInt32($bytes, 320)
            if ($count -lt $removed) { throw "Invalid TES3 record count in $Path" }
            $output.Position = 320
            $output.Write([BitConverter]::GetBytes([uint32] ($count - $removed)), 0, 4)
            [IO.File]::WriteAllBytes($Path, $output.ToArray())
        }
        return $removed
    } finally {
        $output.Dispose()
    }
}

function Assert-GameClosed {
    if (!$BuildOnly -and (Get-Process openmw, openmw-launcher -ErrorAction SilentlyContinue)) {
        throw 'Close OpenMW and the OpenMW Launcher before installing the rebuilt patches, or use -BuildOnly.'
    }
}

Assert-GameClosed
$ConfigPath = (Get-Item -LiteralPath $ConfigPath).FullName
$InstallData = (Get-Item -LiteralPath $InstallData).FullName
$Tes3cmd = (Get-Item -LiteralPath $Tes3cmd).FullName
$DeltaPlugin = (Get-Item -LiteralPath $DeltaPlugin).FullName
$EsmTool = (Get-Item -LiteralPath $EsmTool).FullName
$patchNames = 'multipatch.esp', 'delta-merged.omwaddon'
$configHash = (Get-FileHash -LiteralPath $ConfigPath).Hash
$configLines = [IO.File]::ReadAllLines($ConfigPath)
$content = [Collections.Generic.List[string]]::new()
$dataDirs = [Collections.Generic.List[string]]::new()
$stagedConfig = [Collections.Generic.List[string]]::new()
$localData = $null
foreach ($line in $configLines) {
    if ($line -match '^\s*(?<key>data|data-local|content|config)\s*=\s*(?<value>.*?)\s*$') {
        $key = $Matches.key
        $value = $Matches.value.Trim('"')
        switch ($key) {
            'config' { throw "The file $ConfigPath includes another config. Pass a flattened openmw.cfg to -ConfigPath." }
            'content' {
                if (!$value -or [IO.Path]::GetFileName($value) -ne $value) { throw "The value '$value' in $ConfigPath must be a plugin filename." }
                if ($value -in $content) { throw "The active load order contains $value twice." }
                if ($value -ne $patchNames[1]) { $stagedConfig.Add($line) }
                $content.Add($value)
            }
            default {
                if (![IO.Path]::IsPathRooted($value)) { $value = Join-Path (Split-Path $ConfigPath) $value }
                $value = [IO.Path]::GetFullPath($value)
                if ($key -eq 'data-local') { $localData = $value }
                else { $dataDirs.Add($value) }
            }
        }
    } else {
        $stagedConfig.Add($line)
    }
}
if ($localData) { $dataDirs.Add($localData) }
if ($InstallData -notin $dataDirs) { throw "The install folder must be a data directory in $ConfigPath" }
$recordPlugins = @($content | Where-Object { [IO.Path]::GetExtension($_) -ne '.omwscripts' })
if ($recordPlugins.Count -lt 2 -or $recordPlugins[-2] -ne $patchNames[0] -or $recordPlugins[-1] -ne $patchNames[1]) {
    throw 'Put multipatch.esp and delta-merged.omwaddon in that order as the final two record plugins in OpenMW.'
}
$inputs = @{}
$previous = @{}
foreach ($name in $content) {
    $path = Find-ActivePlugin $name
    if ($name -in $patchNames) {
        $destination = Join-Path $InstallData $name
        $previous[$name] = if ([IO.File]::Exists($destination)) { (Get-FileHash -LiteralPath $destination).Hash }
        # The replacement must win over copies in any later data directory.
        for ($index = $dataDirs.Count - 1; $dataDirs[$index] -ne $InstallData; $index--) {
            if ([IO.File]::Exists((Join-Path $dataDirs[$index] $name))) {
                throw "A higher-priority copy of $name is in $($dataDirs[$index]). Set -InstallData to the folder where both patches should load."
            }
        }
    } else {
        if (!$path) { throw "$name is active but missing from OpenMW's data folders." }
        $file = Get-Item -LiteralPath $path
        $inputs[$name] = @{ Path = $path; Length = $file.Length; Modified = $file.LastWriteTimeUtc }
    }
}

$runId = [guid]::NewGuid().ToString('N')
$tempRoot = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName
$stage = Join-Path $tempRoot "openmw-patches-$runId"
$legacy = Join-Path $stage 'legacy'
$legacyData = Join-Path $legacy 'Data Files'
$mergeInput = Join-Path $stage 'merge-input'
$generated = Join-Path $stage 'generated'
$logs = Join-Path $stage 'logs'
$stagedConfigPath = Join-Path $stage 'openmw.cfg'
$mutex = [Threading.Mutex]::new($false, 'Local\RebuildOpenMWPatches')
$lockHeld = $false
$installed = $false
try {
    try { $lockHeld = $mutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $lockHeld = $true }
    if (!$lockHeld) { throw 'Another OpenMW patch rebuild is already running.' }
    New-Item -ItemType Directory -Path $legacyData, $mergeInput, $generated, $logs | Out-Null

    # tes3cmd uses a legacy INI and sorts ESMs first, then ESPs, by timestamp.
    $legacyPlugins = @($content | Where-Object { [IO.Path]::GetExtension($_) -eq '.esm' }) +
                     @($content | Where-Object { [IO.Path]::GetExtension($_) -eq '.esp' -and $_ -notin $patchNames })
    $ini = @('[Game Files]')
    for ($index = 0; $index -lt $legacyPlugins.Count; $index++) {
        $name = $legacyPlugins[$index]
        $copy = Join-Path $legacyData $name
        [IO.File]::Copy($inputs[$name].Path, $copy)
        $removed = Remove-StagedLuaRecords $copy
        if ($removed) { Write-Host "Skipped $removed LUAL record(s) in the staged copy of $name." }
        [IO.File]::SetLastWriteTimeUtc($copy, [datetime]::new(2020, 1, 1, 0, 0, 0, [DateTimeKind]::Utc).AddMinutes($index))
        $ini += "GameFile$index=$name"
    }
    $iniEncoding = [Text.Encoding]::GetEncoding([Globalization.CultureInfo]::CurrentCulture.TextInfo.ANSICodePage)
    [IO.File]::WriteAllLines((Join-Path $legacy 'Morrowind.ini'), $ini, $iniEncoding)

    Write-Host 'Building multipatch.esp with tes3cmd...'
    Push-Location -LiteralPath $legacyData
    try {
        $tes3Log = Invoke-PatchTool $Tes3cmd @('multipatch', '--cellnames', '--fogbug', '--merge-lists', '--summons-persist', '--no-cache', '--no-activate') (Join-Path $logs 'tes3cmd.log')
    } finally { Pop-Location }
    $scanned = @(foreach ($line in $tes3Log) {
        if ($line -match '^Scanning plugin: (.+)$|^tes3cmd multipatch skipping (.+): Bethesda Master\.$') {
            if ($Matches.ContainsKey(1)) { $Matches[1] } else { $Matches[2] }
        }
    })
    if (($scanned -join "`n") -ne ($legacyPlugins -join "`n")) {
        throw 'tes3cmd did not process the expected ESM/ESP order. See tes3cmd.log.'
    }
    $multipatch = Join-Path $generated $patchNames[0]
    $stagedMultipatch = Join-Path $mergeInput $patchNames[0]
    [IO.File]::Copy((Join-Path $legacyData $patchNames[0]), $stagedMultipatch)
    [IO.File]::Copy($stagedMultipatch, $multipatch)

    foreach ($dir in @($dataDirs.ToArray()) + @($mergeInput)) { $stagedConfig.Add(('data="{0}"' -f $dir)) }
    [IO.File]::WriteAllLines($stagedConfigPath, $stagedConfig)
    $found = Invoke-PatchTool $DeltaPlugin @('-c', $stagedConfigPath, 'vfs-find', $patchNames[0]) (Join-Path $logs 'delta-vfs.log')
    if (($found -join '').Trim() -ne $stagedMultipatch) { throw 'Delta Plugin did not resolve the newly rebuilt multipatch.esp.' }

    Write-Host 'Building delta-merged.omwaddon with Delta Plugin...'
    $delta = Join-Path $generated $patchNames[1]
    $deltaLog = Invoke-PatchTool $DeltaPlugin @('-c', $stagedConfigPath, 'merge', '--skip', 'Cell', '--skip', 'Dialogue', '--skip', 'DialogueInfo', $delta) (Join-Path $logs 'delta.log')
    $deltaLog | Where-Object { $_ -match '^WARN\b' } | ForEach-Object { Write-Warning $_ }
    $masters = @(Invoke-PatchTool $DeltaPlugin @('deps', $delta) (Join-Path $logs 'delta-masters.log'))
    $expectedMasters = @($recordPlugins | Where-Object { $_ -ne $patchNames[1] -and $_ -in $masters })
    if ($masters.Count -eq 0 -or $masters[-1] -ne $patchNames[0] -or ($masters -join "`n") -ne ($expectedMasters -join "`n")) {
        throw 'The Delta masters do not match the current OpenMW load order ending in multipatch.esp.'
    }
    foreach ($name in $patchNames) {
        Invoke-PatchTool $EsmTool @('--quiet', 'dump', (Join-Path $generated $name)) (Join-Path $logs "$name.esmtool.log") | Out-Null
    }
    Write-Host 'Both rebuilt patches passed OpenMW plugin validation.'
    if ($BuildOnly) {
        Write-Host "Built patches in $generated"
        return
    }

    Assert-GameClosed
    if ((Get-FileHash -LiteralPath $ConfigPath).Hash -ne $configHash) { throw 'The OpenMW load order changed during the rebuild. Run the script again.' }
    foreach ($name in $inputs.Keys) {
        $snapshot = $inputs[$name]
        $file = Get-Item -LiteralPath (Find-ActivePlugin $name)
        if ($file.FullName -ne $snapshot.Path -or $file.Length -ne $snapshot.Length -or $file.LastWriteTimeUtc -ne $snapshot.Modified) {
            throw "$name changed during the rebuild. Run the script again."
        }
    }

    $backupName = '{0}-{1}' -f [datetime]::UtcNow.ToString("yyyyMMdd-HHmmss'Z'"), $runId.Substring(0, 8)
    $backup = Join-Path $BackupRoot $backupName
    New-Item -ItemType Directory -Path $backup | Out-Null
    Copy-Item -LiteralPath $logs -Destination $backup -Recurse
    foreach ($name in $patchNames) {
        $destination = Join-Path $InstallData $name
        $current = if ([IO.File]::Exists($destination)) { (Get-FileHash -LiteralPath $destination).Hash }
        if ($current -ne $previous[$name]) { throw "The installed $name changed during the rebuild. Run the script again." }
        if ($current) {
            $backupFile = Join-Path $backup $name
            [IO.File]::Copy($destination, $backupFile)
            if ((Get-FileHash -LiteralPath $backupFile).Hash -ne $current) { throw "The backup of $name failed verification." }
        }
    }

    $replaced = [Collections.Generic.List[string]]::new()
    try {
        foreach ($name in $patchNames) {
            $destination = Join-Path $InstallData $name
            $pending = "$destination.$runId.tmp"
            [IO.File]::Copy((Join-Path $generated $name), $pending)
            if ($previous[$name]) { [IO.File]::Replace($pending, $destination, "$destination.$runId.previous") }
            else { [IO.File]::Move($pending, $destination) }
            $replaced.Add($destination)
            if ((Get-FileHash -LiteralPath $destination).Hash -ne (Get-FileHash -LiteralPath (Join-Path $generated $name)).Hash) {
                throw "Verification after install failed for $name."
            }
        }
        $installed = $true
    } catch {
        $replaced.Reverse()
        foreach ($destination in $replaced) {
            try {
                $rollback = "$destination.$runId.previous"
                if ($previous[(Split-Path $destination -Leaf)]) { [IO.File]::Replace($rollback, $destination, [NullString]::Value) }
                else { [IO.File]::Delete($destination) }
            } catch { Write-Warning "Could not restore $destination. Original copies are in $backup." }
        }
        throw
    } finally {
        foreach ($name in $patchNames) {
            $destination = Join-Path $InstallData $name
            Remove-Item -LiteralPath "$destination.$runId.tmp" -ErrorAction SilentlyContinue
            if ($installed) { Remove-Item -LiteralPath "$destination.$runId.previous" -ErrorAction SilentlyContinue }
        }
    }
    Write-Host "Installed both patches. Saved backups and build logs in $backup"
} catch {
    if (Test-Path -LiteralPath $stage) { Write-Warning "Saved staged files and build logs in $stage" }
    throw
} finally {
    if ($lockHeld) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
    if ($installed -and (Resolve-Path -LiteralPath $stage).Path -eq $stage -and
        (Split-Path $stage -Parent) -eq $tempRoot) {
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}
