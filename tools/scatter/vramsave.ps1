# What is actually resident in video memory, and what recompressing it would give back.
#
# Reads the runtime's own per-texture log rather than the files on disk. That distinction matters: the disk
# holds 26,795 textures and only the ones a session touched cost anything, and the log reports the format
# after the loader has had its say -- so a file whose format the loader could not read does not appear at
# all, which is itself the answer to "is this format supported".
#
# Byte figures are computed from dimensions, mip count and bytes-per-block, not guessed. Mip chains are
# summed properly (each level a quarter of the last, floored at one block) rather than approximated by the
# usual 1.333x, which is wrong for small or non-square textures.

param(
    [string]$Log = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\OpenMW\openmw.log')
)

# Bytes per 4x4 block for block formats; bytes per texel for uncompressed. Names match
# kCompressedFormats in remixscene.cpp plus whatever the uncompressed path reports.
$blockBytes = @{
    'BC1_RGB' = 8; 'BC1_RGBA' = 8; 'BC2' = 16; 'BC3' = 16; 'BC5' = 16; 'BC7' = 16
}

function Get-TextureBytes([string]$fmt, [int]$w, [int]$h, [int]$mips) {
    $total = 0
    for ($i = 0; $i -lt [Math]::Max(1, $mips); $i++) {
        $lw = [Math]::Max(1, $w -shr $i)
        $lh = [Math]::Max(1, $h -shr $i)
        if ($blockBytes.ContainsKey($fmt)) {
            $bw = [Math]::Max(1, [Math]::Ceiling($lw / 4))
            $bh = [Math]::Max(1, [Math]::Ceiling($lh / 4))
            $total += $bw * $bh * $blockBytes[$fmt]
        } else {
            # Uncompressed: four bytes a texel. The upload path hands over RGBA8 for anything it had to
            # convert, so this is the honest figure for everything that is not a block format.
            $total += $lw * $lh * 4
        }
    }
    return $total
}

$re = [regex]'Remix texture \d+: [0-9A-F]+ (?<path>\S+) (?<w>\d+)x(?<h>\d+) (?<fmt>\S+?)(?: (?<cs>sRGB|raw|auto|linear))?, (?<mips>\d+) mips'

$rows = @{}
foreach ($line in Get-Content -LiteralPath $Log) {
    $m = $re.Match($line)
    if (-not $m.Success) { continue }
    $path = $m.Groups['path'].Value
    if ($rows.ContainsKey($path)) { continue }   # one entry per texture identity
    $rows[$path] = [pscustomobject]@{
        Path = $path
        Fmt  = $m.Groups['fmt'].Value
        W    = [int]$m.Groups['w'].Value
        H    = [int]$m.Groups['h'].Value
        Mips = [int]$m.Groups['mips'].Value
    }
}

$all = @($rows.Values | ForEach-Object {
    $bytes = Get-TextureBytes $_.Fmt $_.W $_.H $_.Mips
    $_ | Add-Member -NotePropertyName Bytes -NotePropertyValue $bytes -PassThru
})

Write-Output ("textures uploaded this session: {0}" -f $all.Count)
Write-Output ("total resident (computed):       {0:N0} MiB" -f (($all | Measure-Object -Sum Bytes).Sum / 1MB))
Write-Output ''

Write-Output '=== by format'
$all | Group-Object Fmt | Sort-Object { ($_.Group | Measure-Object -Sum Bytes).Sum } -Descending | ForEach-Object {
    $mib = ($_.Group | Measure-Object -Sum Bytes).Sum / 1MB
    Write-Output ("  {0,-14} {1,5} textures  {2,9:N1} MiB" -f $_.Name, $_.Count, $mib)
}
Write-Output ''

# The savings case. A block format is already 4x-8x smaller than raw, so the candidates are whatever is
# still uncompressed. BC5 for normal maps (two channels, linear, no colour meaning), BC7 for anything with
# colour that needs quality, BC1 for opaque colour.
$raw = @($all | Where-Object { -not $blockBytes.ContainsKey($_.Fmt) })
Write-Output ("=== uncompressed, i.e. the recompression candidates: {0} texture(s), {1:N0} MiB" -f $raw.Count, (($raw | Measure-Object -Sum Bytes).Sum / 1MB))

$isNormal = { param($p) $s = $p.ToLower(); $s -match '_n\.dds$' -or $s -match '_nh\.dds$' -or $s -match 'normal' }

$normals = @($raw | Where-Object { & $isNormal $_.Path })
$others  = @($raw | Where-Object { -not (& $isNormal $_.Path) })

foreach ($pair in @(@('normal maps -> BC5', $normals, 4.0), @('everything else -> BC7', $others, 4.0))) {
    $label = $pair[0]; $set = $pair[1]; $ratio = $pair[2]
    if ($set.Count -eq 0) { Write-Output ("  {0}: none" -f $label); continue }
    $now = ($set | Measure-Object -Sum Bytes).Sum / 1MB
    Write-Output ("  {0}: {1} texture(s), {2:N0} MiB -> {3:N0} MiB, saves {4:N0} MiB" -f $label, $set.Count, $now, ($now / $ratio), ($now - $now / $ratio))
}
Write-Output ''

Write-Output '=== biggest 15 uncompressed textures'
$raw | Sort-Object Bytes -Descending | Select-Object -First 15 | ForEach-Object {
    Write-Output ("  {0,8:N1} MiB  {1,5}x{2,-5} {3,2} mips  {4}" -f ($_.Bytes / 1MB), $_.W, $_.H, $_.Mips, $_.Path)
}
