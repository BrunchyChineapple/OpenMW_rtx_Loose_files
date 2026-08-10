# Inventory the oversized textures installed in the OpenMW data directories.
#
# The exterior capture carries an 8192x8192 DXT5 (85.33 MiB) bound to a 412-triangle mesh and
# several 4096x4096 DXT5 (21.33 MiB) bound to meshes as small as 2 triangles. Full mip chains in
# a block-compressed format means these are authored files on disk, not runtime render targets,
# so they must be present in Data Files. This names them and shows how much of the install is
# tied up in textures far above what Morrowind geometry can use.
#
# Reads only DDS headers for candidates, so the scan is cheap: directory metadata plus 128 bytes
# per large file.

param(
    [int]$MinMiB = 8,
    [int]$Top = 40
)

$dirs = @(
    'D:\SteamLibrary\steamapps\common\Morrowind\Data Files',
    'c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\mods\WeatherTime',
    'c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\mods\CheatMenu',
    'c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\mods\NpcTorch'
)

function Get-DdsInfo([string]$Path) {
    try {
        $fs = [System.IO.File]::OpenRead($Path)
        try {
            $buf = New-Object byte[] 132
            if ($fs.Read($buf, 0, 132) -lt 132) { return $null }
        } finally { $fs.Dispose() }
    } catch { return $null }
    if ([System.Text.Encoding]::ASCII.GetString($buf, 0, 4) -ne 'DDS ') { return $null }
    $h = [System.BitConverter]::ToUInt32($buf, 12)
    $w = [System.BitConverter]::ToUInt32($buf, 16)
    $mips = [System.BitConverter]::ToUInt32($buf, 28)
    $fourcc = [System.Text.Encoding]::ASCII.GetString($buf, 84, 4).Trim([char]0)
    return [pscustomobject]@{ Width = $w; Height = $h; Mips = $mips; FourCC = $fourcc }
}

$min = $MinMiB * 1MB
$found = New-Object System.Collections.Generic.List[object]

foreach ($d in $dirs) {
    if (-not (Test-Path -LiteralPath $d)) { Write-Output "missing: $d"; continue }
    Get-ChildItem -LiteralPath $d -Recurse -File -Include *.dds, *.tga, *.bmp -ErrorAction SilentlyContinue |
        Where-Object { $_.Length -ge $min } |
        ForEach-Object { $found.Add($_) }
}

Write-Output "textures at or above $MinMiB MiB: $($found.Count)"
$total = ($found | Measure-Object -Property Length -Sum).Sum
if ($total) { Write-Output ("combined: {0:N1} MiB" -f ($total / 1MB)) }
Write-Output ""

$rows = $found | Sort-Object Length -Descending | Select-Object -First $Top
foreach ($f in $rows) {
    $info = Get-DdsInfo $f.FullName
    $dim = if ($info) { "{0}x{1} mips={2} {3}" -f $info.Width, $info.Height, $info.Mips, $info.FourCC } else { "(not dds)" }
    $rel = $f.FullName
    foreach ($d in $dirs) { if ($rel.StartsWith($d, 'OrdinalIgnoreCase')) { $rel = $rel.Substring($d.Length).TrimStart('\') } }
    Write-Output ("{0,12:N0}  {1,-30}  {2}" -f $f.Length, $dim, $rel)
}

Write-Output ""
Write-Output "=== exact-size matches for the capture's largest textures"
foreach ($size in @(89478640, 22369776)) {
    $m = $found | Where-Object { [math]::Abs($_.Length - $size) -le 4096 }
    Write-Output ("  {0:N0} bytes -> {1} match(es)" -f $size, @($m).Count)
    foreach ($x in @($m) | Select-Object -First 5) { Write-Output "      $($x.FullName)" }
}
