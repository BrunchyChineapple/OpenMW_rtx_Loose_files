# Every per-frame reason the submission path can omit something, across a whole session.
#
# Single log lines have misled this investigation twice: one sample said "0 builds deferred, 0 instances
# turned away" and was taken as proof that nothing was being refused, when a sample is only evidence about
# the frame it came from. Things that blink are by definition intermittent, so the interesting figure is the
# maximum and how often it is non-zero, not the value in whichever frame happened to be logged.

param(
    [string]$Log = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\OpenMW\openmw.log')
)

$patterns = [ordered]@{
    'skins not ready'      = 'and (\d+) skins were not ready'
    'builds deferred'      = '(\d+) builds deferred to a later frame'
    'instances turned away'= '(\d+) instances turned away'
    'meshes built'         = ', (\d+) built this frame'
    'cached meshes'        = 'from (\d+) cached meshes'
    'held resident'        = '\((\d+) of them held resident'
    'culled'               = '(\d+) drawables outside the frustum were culled'
    'instances'            = 'handed over (\d+) instances'
}

$series = @{}
foreach ($k in $patterns.Keys) { $series[$k] = New-Object System.Collections.ArrayList }

foreach ($line in Get-Content -LiteralPath $Log) {
    if ($line -notmatch 'Remix scene: handed over') { continue }
    foreach ($k in $patterns.Keys) {
        $m = [regex]::Match($line, $patterns[$k])
        if ($m.Success) { [void]$series[$k].Add([int]$m.Groups[1].Value) }
    }
}

$frames = $series['instances'].Count
Write-Output "report lines parsed: $frames"
Write-Output ''
Write-Output ("{0,-24} {1,8} {2,8} {3,8} {4,10}" -f 'metric', 'min', 'max', 'mean', 'non-zero')
Write-Output ('-' * 62)
foreach ($k in $patterns.Keys) {
    $v = @($series[$k])
    if ($v.Count -eq 0) { Write-Output ("{0,-24} {1}" -f $k, 'no samples'); continue }
    $nz = @($v | Where-Object { $_ -ne 0 }).Count
    Write-Output ("{0,-24} {1,8} {2,8} {3,8:N0} {4,10}" -f $k, ($v | Measure-Object -Minimum).Minimum,
        ($v | Measure-Object -Maximum).Maximum, ($v | Measure-Object -Average).Average,
        "$nz/$($v.Count)")
}
