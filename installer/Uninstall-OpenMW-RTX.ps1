#requires -Version 5.1
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [string] $InstallRoot = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\OpenMW-RTX'),
    [switch] $RemoveProfile
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'OpenMW-RTX-Shortcuts.ps1')
$root = Get-Item -LiteralPath $InstallRoot -Force
$marker = Join-Path $root.FullName '.openmw-rtx-install'
$signature = Get-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
if (!$root.PSIsContainer -or !$signature -or $signature.PSIsContainer -or
    ($signature.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    [IO.File]::ReadAllText($marker).Trim() -ne 'OpenMW RTX standalone install v1') {
    throw 'Choose the directory created by OpenMW RTX setup.'
}
for ($directory = $root; $directory; $directory = $directory.Parent) {
    if ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Run the uninstaller from the real installation path: $($directory.FullName) is a link."
    }
}

$profile = Join-Path $root.FullName 'Profile'
$versions = Join-Path $root.FullName 'Versions'
$lockPath = Join-Path $root.FullName '.install.lock'
$lockFile = Get-Item -LiteralPath $lockPath -Force -ErrorAction SilentlyContinue
if ($lockFile -and ($lockFile.PSIsContainer -or ($lockFile.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
    throw "Unexpected installation lock at $lockPath."
}
$action = if ($RemoveProfile) { 'Uninstall OpenMW RTX and delete its profile, saves, and mods' }
    else { 'Uninstall OpenMW RTX and keep its profile, saves, and mods' }
if (!$PSCmdlet.ShouldProcess($root.FullName, $action)) { return }

function Remove-InstallEntry {
    param([IO.FileSystemInfo] $Entry)

    # Delete links themselves. Only descend into directories physically inside this installation.
    if (!$Entry.FullName.StartsWith($root.FullName + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "Unexpected path outside this installation: $($Entry.FullName)"
    }
    if ($Entry -is [IO.DirectoryInfo]) {
        if (!($Entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            foreach ($child in $Entry.GetFileSystemInfos()) { Remove-InstallEntry $child }
        }
        [IO.Directory]::Delete($Entry.FullName)
    } else {
        Remove-Item -LiteralPath $Entry.FullName -Force -Confirm:$false
    }
}

$lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'Delete')
try {
    $running = Get-Process | Where-Object {
        $_.Path -and $_.Path.StartsWith($versions + '\', [StringComparison]::OrdinalIgnoreCase)
    } | Select-Object -First 1
    if ($running) { throw "Close $($running.ProcessName) from this OpenMW RTX install and try again." }

    $versionDir = Get-Item -LiteralPath $versions -Force -ErrorAction SilentlyContinue
    if ($versionDir -and (!$versionDir.PSIsContainer -or ($versionDir.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
        throw "Unexpected Versions directory at $versions."
    }
    Remove-OpenMWRTXDesktopShortcut $root.FullName ([Environment]::GetFolderPath('DesktopDirectory'))
    $launcherLink = Join-Path $root.FullName 'OpenMW RTX Launcher.lnk'
    if (Test-OpenMWRTXShortcut $launcherLink $root.FullName) { Remove-InstallEntry (Get-Item -LiteralPath $launcherLink) }
    foreach ($name in 'active-release.txt', 'OpenMW RTX.cmd', 'OpenMW RTX Launcher.cmd', 'Start-OpenMW-RTX.ps1', 'OpenMW RTX.ico') {
        $file = Get-Item -LiteralPath (Join-Path $root.FullName $name) -Force -ErrorAction SilentlyContinue
        if ($file -and !$file.PSIsContainer) { Remove-InstallEntry $file }
    }
    if ($versionDir) {
        foreach ($version in $versionDir.GetDirectories()) {
            if ($version.Name -match '^[0-9a-f]{16}-[0-9a-f]{16}$') { Remove-InstallEntry $version }
        }
        if (!(Get-ChildItem -LiteralPath $versions -Force | Select-Object -First 1)) { [IO.Directory]::Delete($versions) }
    }
    if ($RemoveProfile) {
        $profileDir = Get-Item -LiteralPath $profile -Force -ErrorAction SilentlyContinue
        if ($profileDir -and $profileDir.PSIsContainer) { Remove-InstallEntry $profileDir }
        foreach ($name in 'Uninstall OpenMW RTX.cmd', 'Uninstall-OpenMW-RTX.ps1', 'OpenMW-RTX-Shortcuts.ps1', '.openmw-rtx-install') {
            $file = Get-Item -LiteralPath (Join-Path $root.FullName $name) -Force -ErrorAction SilentlyContinue
            if ($file -and !$file.PSIsContainer) { Remove-InstallEntry $file }
        }
        [IO.File]::Delete($lockPath)
        Write-Host 'Uninstalled OpenMW RTX and removed its profile.'
    } else {
        Write-Host "Uninstalled OpenMW RTX. Your profile remains at $profile"
    }
} finally {
    $lock.Dispose()
}
