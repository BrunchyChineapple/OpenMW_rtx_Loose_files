# What formats does the pack ship, and will each map type survive the runtime's upload rules?
#
# The two paths have different tolerances, so a count of files is not a count of maps that will work:
#   normals  -- textureFor passes block-compressed data through untouched, so any DDS format with a Remix
#               equivalent is fine.
#   specular -- roughnessTextureFor converts per texel and does not decode block formats, so only
#               uncompressed sources convert. Worse, BC1/DXT1 has no alpha channel at all, and the alpha is
#               where OpenMW keeps the shininess -- so a DXT1 specular map carries no roughness data for
#               anyone, this integration included.

$pack = (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) '00 core\Textures')

function Get-Fourcc([string]$Path) {
    try {
        $fs = [System.IO.File]::OpenRead($Path)
        try {
            $buf = New-Object byte[] 92
            if ($fs.Read($buf, 0, 92) -lt 92) { return 'short' }
        } finally { $fs.Dispose() }
    } catch { return 'unreadable' }
    if ([System.Text.Encoding]::ASCII.GetString($buf, 0, 4) -ne 'DDS ') { return 'not-dds' }
    $flags = [System.BitConverter]::ToUInt32($buf, 80)
    $fourcc = [System.Text.Encoding]::ASCII.GetString($buf, 84, 4).Trim([char]0)
    if (($flags -band 0x4) -ne 0) { return $fourcc }
    return 'uncompressed'
}

$all = @(Get-ChildItem -LiteralPath $pack -Recurse -File -Filter *.dds -ErrorAction SilentlyContinue)

$groups = [ordered]@{
    'base (albedo)' = @($all | Where-Object { $n = $_.BaseName.ToLower(); -not ($n.EndsWith('_nh') -or $n.EndsWith('_n') -or $n.EndsWith('_spec') -or $n.EndsWith('_g')) })
    'normal (_nh/_n)' = @($all | Where-Object { $n = $_.BaseName.ToLower(); $n.EndsWith('_nh') -or $n.EndsWith('_n') })
    'specular (_spec)' = @($all | Where-Object { $_.BaseName.ToLower().EndsWith('_spec') })
    'glow (_g)' = @($all | Where-Object { $_.BaseName.ToLower().EndsWith('_g') })
}

foreach ($k in $groups.Keys) {
    $set = $groups[$k]
    Write-Output ("=== {0}: {1} file(s)" -f $k, $set.Count)
    if ($set.Count -eq 0) { Write-Output ''; continue }
    $set | ForEach-Object { Get-Fourcc $_.FullName } | Group-Object | Sort-Object Count -Descending |
        ForEach-Object { Write-Output ("     {0,5} x {1}" -f $_.Count, $_.Name) }
    Write-Output ''
}

# The bottom line for roughness, stated as a number rather than left to inference.
$spec = $groups['specular (_spec)']
$usable = @($spec | Where-Object { (Get-Fourcc $_.FullName) -eq 'uncompressed' })
Write-Output ("specular maps that can become roughness: {0} of {1}" -f $usable.Count, $spec.Count)
