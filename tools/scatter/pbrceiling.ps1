# How much PBR coverage is even possible with what is installed?
#
# The runtime reported 50 of 2240 materials (2%) carrying a normal map, which looks broken. But the whole
# install only holds 444 normal maps against 26795 textures, which is 1.7%. If those two percentages agree
# then the detection path is fine and the content is simply thin, and the useful work moves to the maps
# that DO exist being rejected for format reasons.
#
# So: report which folders supply the normal maps, and whether each one actually pairs with a base texture
# sibling. An unpaired map is one OpenMW can never attach, because detection probes for "<base>_n.dds"
# next to the base texture that a mesh referenced.

$root = 'D:\SteamLibrary\steamapps\common\Morrowind\Data Files'

$all = @(Get-ChildItem -LiteralPath $root -Recurse -File -Filter *.dds -ErrorAction SilentlyContinue)
Write-Output ("total .dds:   {0}" -f $all.Count)

$normals = @($all | Where-Object { $_.BaseName.EndsWith('_n') -or $_.BaseName.EndsWith('_nh') })
$specs   = @($all | Where-Object { $_.BaseName.EndsWith('_spec') })
Write-Output ("normal maps:  {0}" -f $normals.Count)
Write-Output ("specular:     {0}" -f $specs.Count)
Write-Output ("ceiling:      {0:N2}% of installed textures carry a normal map" -f (100.0 * $normals.Count / [Math]::Max(1, $all.Count)))
Write-Output ''

Write-Output '=== folders supplying normal maps (top 15)'
$normals | Group-Object DirectoryName | Sort-Object Count -Descending | Select-Object -First 15 | ForEach-Object {
    $rel = $_.Name.Replace($root, '')
    if ($rel -eq '') { $rel = '\' }
    Write-Output ("  {0,6}  {1}" -f $_.Count, $rel)
}
Write-Output ''

# Detection needs the base texture next to the map. Count how many maps satisfy that.
$have = New-Object 'System.Collections.Generic.HashSet[string]'
foreach ($f in $all) { [void]$have.Add($f.FullName.ToLowerInvariant()) }

$paired = 0
$orphan = @()
foreach ($f in $normals) {
    $stem = $f.BaseName
    if ($stem.EndsWith('_nh')) { $stem = $stem.Substring(0, $stem.Length - 3) }
    else { $stem = $stem.Substring(0, $stem.Length - 2) }
    $base = (Join-Path $f.DirectoryName ($stem + '.dds')).ToLowerInvariant()
    if ($have.Contains($base)) { $paired++ } else { $orphan += $f }
}
Write-Output '=== can OpenMW attach them? (base sibling must exist)'
Write-Output ("  paired:  {0}" -f $paired)
Write-Output ("  orphan:  {0}" -f $orphan.Count)
if ($orphan.Count -gt 0) {
    Write-Output '  examples of orphans:'
    $orphan | Select-Object -First 8 | ForEach-Object { Write-Output ("     {0}" -f $_.Name) }
}
