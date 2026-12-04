function Test-OpenMWRTXShortcut {
    param([string] $Path, [string] $InstallRoot)

    if (!$Path) { return $false }
    $file = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if (!$file -or $file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
    try {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($Path)
        return $link.TargetPath -eq (Join-Path $InstallRoot 'OpenMW RTX Launcher.cmd') -and
            !$link.Arguments -and $link.Description -eq 'OpenMW RTX isolated launcher'
    } catch {
        return $false
    }
}

function New-OpenMWRTXShortcut {
    param([string] $Path, [string] $InstallRoot)

    $pending = Join-Path (Split-Path -Parent $Path) ('.openmw-rtx-' + [guid]::NewGuid().ToString('N') + '.lnk')
    try {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($pending)
        $link.TargetPath = Join-Path $InstallRoot 'OpenMW RTX Launcher.cmd'
        $link.WorkingDirectory = $InstallRoot
        $link.IconLocation = (Join-Path $InstallRoot 'OpenMW RTX.ico') + ',0'
        $link.Description = 'OpenMW RTX isolated launcher'
        $link.Save()
        [IO.File]::Move($pending, $Path)
    } finally {
        [IO.File]::Delete($pending)
    }
}

function Get-OpenMWRTXDesktopShortcut {
    param([string] $InstallRoot, [string] $DesktopDirectory)

    $marker = Join-Path $InstallRoot '.desktop-shortcut'
    if (!$DesktopDirectory -or !(Test-Path -LiteralPath $marker -PathType Leaf)) { return }
    $name = [IO.File]::ReadAllText($marker).Trim()
    if ($name -match '^OpenMW RTX Launcher(?: \([0-9]+\))?\.lnk$') {
        Join-Path $DesktopDirectory $name
    }
}

function Add-OpenMWRTXDesktopShortcut {
    param([string] $InstallRoot, [string] $DesktopDirectory)

    if (!$DesktopDirectory -or !(Test-Path -LiteralPath $DesktopDirectory -PathType Container)) {
        throw 'Windows did not provide a writable desktop folder.'
    }
    $savedPath = Get-OpenMWRTXDesktopShortcut $InstallRoot $DesktopDirectory
    if (Test-OpenMWRTXShortcut $savedPath $InstallRoot) { return $savedPath }
    $marker = Join-Path $InstallRoot '.desktop-shortcut'
    foreach ($number in 1..50) {
        $name = if ($number -eq 1) { 'OpenMW RTX Launcher.lnk' } else { "OpenMW RTX Launcher ($number).lnk" }
        $path = Join-Path $DesktopDirectory $name
        if (Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue) { continue }
        try {
            New-OpenMWRTXShortcut $path $InstallRoot
        } catch {
            if (Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue) { continue }
            throw
        }
        try {
            [IO.File]::WriteAllText($marker, $name)
        } catch {
            Remove-Item -LiteralPath $path -Force
            throw
        }
        return $path
    }
    throw 'Could not find an unused OpenMW RTX desktop shortcut name.'
}

function Remove-OpenMWRTXDesktopShortcut {
    param([string] $InstallRoot, [string] $DesktopDirectory)

    $path = Get-OpenMWRTXDesktopShortcut $InstallRoot $DesktopDirectory
    if (Test-OpenMWRTXShortcut $path $InstallRoot) { Remove-Item -LiteralPath $path -Force -Confirm:$false }
    $marker = Join-Path $InstallRoot '.desktop-shortcut'
    if (Test-Path -LiteralPath $marker -PathType Leaf) { Remove-Item -LiteralPath $marker -Force -Confirm:$false }
}
