# What PBR maps are installed, and in what formats.
#
# The runtime reports 2240 materials with 50 normals (2%) and 3 roughness maps (0%). Three is not low
# coverage, it is a failure, and the most likely cause is on our side: the specular-to-roughness
# conversion only accepts uncompressed RGBA sources, because it reads alpha per texel and does not decode
# block formats. A pack shipping DXT specular maps would be skipped almost entirely.
#
# This counts the maps OpenMW would detect (its patterns are _n, _nh for normals and _spec / _diffusespec
# for specular) and reports their DDS formats, so "the packs ship compressed" can be confirmed rather
# than assumed. Also worth knowing: BC1 has no alpha at all, so a BC1 specular map carries no shininess
# channel and OpenMW's own shader would read 1.0 from it.

$dirs = @('D:\SteamLibrary\steamapps\common\Morrowind\Data Files')

function Get-Fourcc([string]$Path) {
    try {
        $fs = [System.IO.File]::OpenRead($Path)
        try {
            $buf = New-Object byte[] 92
            if ($fs.Read($buf, 0, 92) -lt 92) { return 'short' }
        } finally { $fs.Dispose() }
    } catch { return 'unreadable' }
    if ([System.Text.Encoding]::ASCII.GetString($buf, 0, 4) -ne 'DDS ') { return 'not-dds' }
    $flags = [System.BitConverter]::ToUInt32($buf, 80)   # DDPIXELFORMAT.dwFlags
    $fourcc = [System.Text.Encoding]::ASCII.GetString($buf, 84, 4).Trim([char]0)
    if (($flags -band 0x4) -ne 0) { return $fourcc }     # DDPF_FOURCC
    return 'uncompressed'
}

foreach ($d in $dirs) {
    if (-not (Test-Path -LiteralPath $d)) { Write-Output "missing: $d"; continue }
    $all = Get-ChildItem -LiteralPath $d -Recurse -File -Filter *.dds -ErrorAction SilentlyContinue

    $groups = [ordered]@{
        'normal  (_n)'        = @($all | Where-Object { $_.BaseName -like '*_n' })
        'normal  (_nh)'       = @($all | Where-Object { $_.BaseName -like '*_nh' })
        'specular (_spec)'    = @($all | Where-Object { $_.BaseName -like '*_spec' })
        'terrain (_diffusespec)' = @($all | Where-Object { $_.BaseName -like '*_diffusespec' })
    }

    Write-Output "root: $d"
    Write-Output "  total .dds: $($all.Count)"
    Write-Output ""

    foreach ($k in $groups.Keys) {
        $set = $groups[$k]
        Write-Output ("=== {0}: {1} file(s)" -f $k, $set.Count)
        if ($set.Count -eq 0) { Write-Output ""; continue }
        $set | ForEach-Object { Get-Fourcc $_.FullName } |
            Group-Object | Sort-Object Count -Descending |
            ForEach-Object { Write-Output ("      {0,6} x {1}" -f $_.Count, $_.Name) }
        Write-Output ""
    }
}
