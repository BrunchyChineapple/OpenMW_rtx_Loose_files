# What format are the terrain normal maps, and do they pair with land textures?
#
# Terrain binds its normal map at texture unit 2 with no role tag, which is why the Remix path never saw
# it. Before wiring unit 2 up it is worth knowing whether the maps that exist are in a format the upload
# path can actually take: if they are all block-compressed and compressed uploads are rejected, the wiring
# would be inert and the ground would look unchanged.

$root = 'D:\SteamLibrary\steamapps\common\Morrowind\Data Files'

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

# Land textures live in the folders terrain layers are drawn from. tr\lnd is Tamriel Rebuilt's, which is
# the pack the user knows touches the ground.
$landDirs = @('Textures\tr\lnd', 'Textures', 'Textures\tr\b')

foreach ($rel in $landDirs) {
    $dir = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $dir)) { Write-Output "missing: $rel"; continue }

    $files = @(Get-ChildItem -LiteralPath $dir -File -Filter *.dds -ErrorAction SilentlyContinue)
    $maps = @($files | Where-Object { $_.BaseName.EndsWith('_n') -or $_.BaseName.EndsWith('_nh') })
    Write-Output ("=== {0}: {1} normal map(s) of {2} .dds" -f $rel, $maps.Count, $files.Count)
    if ($maps.Count -eq 0) { Write-Output ''; continue }

    $maps | ForEach-Object { Get-Fourcc $_.FullName } | Group-Object | Sort-Object Count -Descending |
        ForEach-Object { Write-Output ("     {0,5} x {1}" -f $_.Count, $_.Name) }

    Write-Output '   examples:'
    $maps | Select-Object -First 6 | ForEach-Object {
        Write-Output ("     {0,-40} {1}" -f $_.Name, (Get-Fourcc $_.FullName))
    }
    Write-Output ''
}
