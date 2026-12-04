# What will the new landscape maps cost in VRAM once they are actually being uploaded?
#
# Worth asking now rather than after a capture dies. Normal maps only started reaching the runtime with the
# terrain unit-2 fix, so this pack's contribution is new load that did not exist in any previous session,
# and the toolkit has already been seen falling over on exterior captures at 19 GB of VRAM.
#
# Uncompressed matters twice over here. On disk it is roughly 4x a BC1 equivalent, and it uploads at that
# size too, because nothing in the path recompresses it. A pack of large uncompressed normal maps is
# therefore the most expensive possible way to ship the same detail.

$pack = (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) '00 core\Textures')

function Get-DdsInfo([string]$Path) {
    $fs = [System.IO.File]::OpenRead($Path)
    try {
        $buf = New-Object byte[] 92
        if ($fs.Read($buf, 0, 92) -lt 92) { return $null }
    } finally { $fs.Dispose() }
    if ([System.Text.Encoding]::ASCII.GetString($buf, 0, 4) -ne 'DDS ') { return $null }
    [pscustomobject]@{
        Height = [System.BitConverter]::ToUInt32($buf, 12)
        Width  = [System.BitConverter]::ToUInt32($buf, 16)
    }
}

$all = @(Get-ChildItem -LiteralPath $pack -Recurse -File -Filter *.dds -ErrorAction SilentlyContinue)
$normals = @($all | Where-Object { $n = $_.BaseName.ToLower(); $n.EndsWith('_nh') -or $n.EndsWith('_n') })
$bases = @($all | Where-Object { $n = $_.BaseName.ToLower(); -not ($n.EndsWith('_nh') -or $n.EndsWith('_n') -or $n.EndsWith('_spec') -or $n.EndsWith('_g')) })

foreach ($pair in @(@('base albedo', $bases), @('normal maps', $normals))) {
    $label = $pair[0]; $set = $pair[1]
    $mib = ($set | Measure-Object -Sum Length).Sum / 1MB
    Write-Output ("=== {0}: {1} files, {2:N0} MiB on disk, {3:N1} MiB average" -f $label, $set.Count, $mib, ($mib / [Math]::Max(1, $set.Count)))

    $dims = @{}
    foreach ($f in $set) {
        $i = Get-DdsInfo $f.FullName
        if ($i) { $key = "$($i.Width)x$($i.Height)"; $dims[$key] = 1 + ($dims[$key] | ForEach-Object { $_ }) }
    }
    $dims.GetEnumerator() | Sort-Object { [int]($_.Key -split 'x')[0] } -Descending | ForEach-Object {
        Write-Output ("     {0,5} x {1}" -f $_.Value, $_.Key)
    }
    Write-Output ''
}

Write-Output ("pack total: {0:N0} MiB across {1} files" -f (($all | Measure-Object -Sum Length).Sum / 1MB), $all.Count)
