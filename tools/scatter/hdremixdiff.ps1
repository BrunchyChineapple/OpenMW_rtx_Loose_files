# Compare the full hdremix dependency folder between two toolkit installs.
#
# Swapping d3d9.dll alone failed with "failed to load the remix dll", and swapping HdRemix.dll with it
# failed with "hdremix not found". So the boundary is wider than two files: either the older
# HdRemix.dll is missing an export the newer Kit extension resolves by name, or the folder carries
# sibling dependencies that also moved between builds.
#
# This lists both folders side by side so the difference is visible, and compares the exported symbol
# names of each HdRemix.dll -- the Python side loads functions by name
# (lightspeed.hydra.remix.core.extern resolves "hdremix_setconfigvariable" and friends through ctypes),
# so a missing export is exactly what "not found" would look like.

param(
    [string]$Broken = "D:\backups\cleankit",
    [string]$Working = "C:\rtxgames\test"
)

$rel = "exts\lightspeed.hydra.remix.core\deps\hdremix"

$a = Join-Path $Broken $rel
$b = Join-Path $Working $rel

function Inventory([string]$dir) {
    $out = @{}
    if (-not (Test-Path -LiteralPath $dir)) { return $out }
    foreach ($f in Get-ChildItem -LiteralPath $dir -File -ErrorAction SilentlyContinue) {
        if ($f.Directory.Name -eq "_original_backup") { continue }
        $out[$f.Name] = $f.Length
    }
    return $out
}

$ia = Inventory $a
$ib = Inventory $b

Write-Output "=== files in the hdremix folder"
Write-Output ("{0,-40} {1,16} {2,16}" -f "file", "BROKEN install", "WORKING install")
$names = ($ia.Keys + $ib.Keys) | Sort-Object -Unique
foreach ($n in $names) {
    $sa = if ($ia.ContainsKey($n)) { "{0:N0}" -f $ia[$n] } else { "-- absent --" }
    $sb = if ($ib.ContainsKey($n)) { "{0:N0}" -f $ib[$n] } else { "-- absent --" }
    $mark = if ($sa -ne $sb) { "  <- differs" } else { "" }
    Write-Output ("{0,-40} {1,16} {2,16}{3}" -f $n, $sa, $sb, $mark)
}

Write-Output ""
Write-Output "=== subdirectories"
foreach ($pair in @(@{L = "BROKEN"; P = $a }, @{L = "WORKING"; P = $b })) {
    $dirs = Get-ChildItem -LiteralPath $pair.P -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -ne "_original_backup" }
    Write-Output ("  {0}: {1}" -f $pair.L, (($dirs | ForEach-Object { $_.Name }) -join ", "))
}

Write-Output ""
Write-Output "=== exported symbols the Python side resolves by name"
# The extension resolves these through ctypes; a missing one presents as "not found".
$wanted = @("hdremix_setconfigvariable", "hdremix_findworldposition", "hdremix_objectpicking",
    "hdremix_highlightpaths", "hdremix_setconfigvariable")

foreach ($pair in @(@{L = "BROKEN (new HdRemix)"; P = (Join-Path $Broken "$rel\_original_backup\HdRemix.dll") },
                    @{L = "WORKING (old HdRemix)"; P = (Join-Path $Working "$rel\HdRemix.dll") })) {
    Write-Output ("  --- {0}" -f $pair.L)
    if (-not (Test-Path -LiteralPath $pair.P)) { Write-Output "      missing: $($pair.P)"; continue }
    # dumpbin is not guaranteed present; read the export table by scanning for the names as ASCII.
    $bytes = [System.IO.File]::ReadAllBytes($pair.P)
    $text = [System.Text.Encoding]::ASCII.GetString($bytes)
    foreach ($w in ($wanted | Sort-Object -Unique)) {
        $present = $text.Contains($w)
        Write-Output ("      {0,-36} {1}" -f $w, $(if ($present) { "present" } else { "ABSENT" }))
    }
    # Also surface every hdremix_* symbol name found, which is the real export surface.
    $found = [regex]::Matches($text, 'hdremix_[a-zA-Z0-9_]{3,40}') | ForEach-Object { $_.Value } |
             Sort-Object -Unique
    Write-Output ("      all hdremix_* strings ({0}): {1}" -f $found.Count, ($found -join ", "))
}
