# Warns when the executable about to run is older than the engine source.
#
# Two build configurations exist and nothing inside the game says which one is running, so a test can
# silently exercise a binary older than the change being tested. That has already cost a wasted run whose
# log looked simply "wrong" rather than "old".
#
# Warns rather than blocks: running a stale build deliberately is sometimes exactly what an A/B needs.
# Any failure in here is silent, because a broken freshness check must never stop the game launching.

param(
    [Parameter(Mandatory = $true)][string] $ExePath,
    [Parameter(Mandatory = $false)][string] $Config = ''
)

$ErrorActionPreference = 'SilentlyContinue'

try {
    if (-not (Test-Path -LiteralPath $ExePath)) { exit 0 }
    $exe = (Get-Item -LiteralPath $ExePath).LastWriteTime

    $roots = @(
        'c:\rtxgames\Vibe-Reverse-Engineering\openmw\apps',
        'c:\rtxgames\Vibe-Reverse-Engineering\openmw\components'
    ) | Where-Object { Test-Path -LiteralPath $_ }
    if (-not $roots) { exit 0 }

    # Where-Object on the extension rather than -Include: -Recurse with -Include returns nothing at all in
    # this workspace, which would leave the guard permanently silent and therefore useless.
    $newest = Get-ChildItem -LiteralPath $roots -Recurse -File |
        Where-Object { $_.Extension -in '.cpp', '.hpp', '.h' } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $newest) { exit 0 }

    if ($newest.LastWriteTime -gt $exe) {
        Write-Host ''
        Write-Host '  ****************************************************************'
        Write-Host "  *  WARNING: this $Config build is OLDER than the source."
        Write-Host "  *  $($newest.Name) changed at $($newest.LastWriteTime.ToString('HH:mm:ss'))"
        Write-Host "  *  openmw.exe was linked at $($exe.ToString('HH:mm:ss'))"
        Write-Host '  *  Rebuild first, or this run tests old code.'
        Write-Host '  ****************************************************************'
        Write-Host ''
    }
}
catch {
    exit 0
}
