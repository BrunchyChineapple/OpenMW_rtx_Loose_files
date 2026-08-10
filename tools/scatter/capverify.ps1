# Confirm every variant stage opens and resolves all of its assets before any of them is loaded in
# the toolkit. A variant that fails to compose would look like a memory win for the wrong reason.
param(
    [string]$CaptureDir = "C:\rtxgames\OpenMWRTX\deps\captures",
    [string]$Scatter = "c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\scatter"
)

Push-Location $Scatter
try {
    $stages = Get-ChildItem -LiteralPath $CaptureDir -Filter "*.usd" -File | Sort-Object Name
    foreach ($s in $stages) {
        $out = cmd /c "usdpy.cmd capstage.py ""$($s.FullName)""" 2>&1
        $tex = ($out | Select-String -Pattern '^\s+textures\s+(\d+) files\s+([\d.]+) MiB').Matches
        $tot = ($out | Select-String -Pattern 'TOTAL\s+([\d.]+) MiB').Matches
        $missing = ($out | Select-String -Pattern 'do not exist').Matches
        $meshes = ($out | Select-String -Pattern 'Mesh prims\s+(\d+)').Matches

        $texFiles = if ($tex.Count -gt 0) { $tex[0].Groups[1].Value } else { '?' }
        $texMiB = if ($tex.Count -gt 0) { $tex[0].Groups[2].Value } else { '?' }
        $totMiB = if ($tot.Count -gt 0) { $tot[0].Groups[1].Value } else { '?' }
        $meshN = if ($meshes.Count -gt 0) { $meshes[0].Groups[1].Value } else { '?' }
        $flag = if ($missing.Count -gt 0) { 'MISSING REFS' } else { 'ok' }

        "{0,-30} meshes={1,-6} textures={2,-5} ({3,8} MiB)  referenced={4,8} MiB  {5}" -f `
            $s.Name, $meshN, $texFiles, $texMiB, $totMiB, $flag
    }
} finally {
    Pop-Location
}
