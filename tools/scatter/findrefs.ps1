# Determine whether the toolkit composes the replacement mod on top of the capture.
#
# The hdremix warnings in the 14:12 session name prims shaped like
#   /RootNode/meshes/mesh_<hash>/ref_<guid>/XForms/World/ReferenceTarget_skel/Skeleton
# A capture contains no ref_<guid> children; that structure is how a Remix mod authors a
# replacement under a captured mesh. If those prims are present, the toolkit is holding
# capture + replacement pack, and the pack is keyed on distinct mesh identity rather than
# instance count -- which is why deduplicating instances in the capture changed nothing.
#
# Patterns are anchored deliberately. An earlier pass used 'oom' as a substring and matched
# 'omni.kit.widget.zoombar' 1124 times.

param(
    [string]$Log = "$env:USERPROFILE\.nvidia-omniverse\logs\Kit\RTX Remix\1.5\kit_20260808_141233.log"
)

if (-not (Test-Path -LiteralPath $Log)) { Write-Output "no such log: $Log"; exit 1 }
Write-Output "log: $(Split-Path -Leaf $Log)"
Write-Output ""

# 1. Replacement references actually instantiated by the render delegate.
$refHits = Select-String -LiteralPath $Log -Pattern 'ref_[0-9a-f]{32}' -AllMatches
$guids = [System.Collections.Generic.HashSet[string]]::new()
$meshes = [System.Collections.Generic.HashSet[string]]::new()
foreach ($h in $refHits) {
    foreach ($m in $h.Matches) { [void]$guids.Add($m.Value) }
    foreach ($m in [regex]::Matches($h.Line, 'mesh_[0-9A-F]{16}')) { [void]$meshes.Add($m.Value) }
}
Write-Output "=== replacement references seen by hdremix"
Write-Output "  distinct ref_<guid>   : $($guids.Count)"
Write-Output "  distinct mesh_<hash>  : $($meshes.Count)  (captured meshes carrying a replacement)"

# 2. Which layers were opened. A project pulls in mod.usda, which sublayers the pack.
Write-Output ""
Write-Output "=== USD layers opened (.usda / mod / project)"
Select-String -LiteralPath $Log -Pattern '[A-Za-z]:[\\/][^"'',\s]*\.usda' -AllMatches |
    ForEach-Object { $_.Matches } | ForEach-Object { $_.Value } |
    Sort-Object -Unique | Select-Object -First 25 | ForEach-Object { Write-Output "  $_" }

# 3. Replacement asset payloads referenced by path.
Write-Output ""
Write-Output "=== replacement asset directories referenced"
Select-String -LiteralPath $Log -Pattern '[A-Za-z]:[\\/][^"'',\s]*(NVMorrowind|EManMorrowind|David|rtx-remix[\\/]mods)[^"'',\s]*' -AllMatches |
    ForEach-Object { $_.Matches } | ForEach-Object { $_.Value } |
    ForEach-Object { if ($_ -match '^(.*[\\/]mods[\\/][^\\/]+)') { $Matches[1] } else { $_ } } |
    Group-Object | Sort-Object Count -Descending | Select-Object -First 12 |
    ForEach-Object { Write-Output ("  {0,6}x {1}" -f $_.Count, $_.Name) }

# 4. The specific warning, and how much of the stage it covers.
Write-Output ""
Write-Output "=== 'mesh with no triangles' warnings"
$noTri = Select-String -LiteralPath $Log -Pattern 'Tried to process mesh with no triangles'
Write-Output "  occurrences: $($noTri.Count)"
$noTriMeshes = [System.Collections.Generic.HashSet[string]]::new()
foreach ($h in $noTri) { foreach ($m in [regex]::Matches($h.Line, 'mesh_[0-9A-F]{16}')) { [void]$noTriMeshes.Add($m.Value) } }
Write-Output "  distinct meshes affected: $($noTriMeshes.Count)"
