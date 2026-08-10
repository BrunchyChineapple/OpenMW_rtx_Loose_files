# Compare two RTX Remix Toolkit installs.
#
# The point: an older toolkit build does not have the VRAM problem, so the regression is in the
# toolkit, not in the captures or in this project's configuration. Every experiment this session held
# the toolkit constant and varied our side of the boundary, which is why ten capture variants all
# measured the same.
#
# What matters most is HdRemix -- the toolkit's viewport renders through it, and it is dxvk-remix
# compiled as a Hydra delegate, so a change there changes the renderer's pools directly. Its build
# stamp, file version and size are the concrete evidence for a bug report and for deciding which
# install to keep using.

param(
    [Parameter(Mandatory = $true)][string]$A,
    [Parameter(Mandatory = $true)][string]$B
)

function Show-Install([string]$root, [string]$label) {
    Write-Output "=============================================================="
    Write-Output "$label  $root"
    if (-not (Test-Path -LiteralPath $root)) { Write-Output "  MISSING"; return }

    $item = Get-Item -LiteralPath $root
    Write-Output ("  directory modified   {0}" -f $item.LastWriteTime)

    # Kit's own version file, if present.
    foreach ($vf in @("kit\VERSION", "VERSION", "kit\kit.version")) {
        $p = Join-Path $root $vf
        if (Test-Path -LiteralPath $p) {
            Write-Output ("  {0,-20} {1}" -f $vf, ((Get-Content -LiteralPath $p -Raw).Trim()))
        }
    }

    # The build hash appears in extscache directory names, e.g. omni.usd.libs-1.0.3+6312fa25.
    $stamped = Get-ChildItem -LiteralPath (Join-Path $root "extscache") -Directory -ErrorAction SilentlyContinue |
               Where-Object { $_.Name -match '\+([0-9a-f]{6,})' } | Select-Object -First 1
    if ($stamped -and $stamped.Name -match '\+([0-9a-f]{6,})') {
        Write-Output ("  build stamp          {0}   (from {1})" -f $matches[1], $stamped.Name)
    }

    # HdRemix: the renderer.
    Write-Output "  --- HdRemix"
    $found = $false
    foreach ($rel in @("exts\lightspeed.hydra.remix.core\deps\hdremix",
                       "exts\lightspeed.trex.schemas\deps\hdremix")) {
        $dir = Join-Path $root $rel
        if (-not (Test-Path -LiteralPath $dir)) { continue }
        $dlls = Get-ChildItem -LiteralPath $dir -Filter *.dll -File -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match 'HdRemix|d3d9|dxvk|GFSDK' }
        foreach ($d in $dlls) {
            $found = $true
            $fv = try { $d.VersionInfo.FileVersion } catch { "" }
            $pv = try { $d.VersionInfo.ProductVersion } catch { "" }
            Write-Output ("    {0,-34} {1,12:N0} bytes  {2}  fv={3} pv={4}" -f `
                $d.Name, $d.Length, $d.LastWriteTime.ToString('yyyy-MM-dd HH:mm'), $fv, $pv)
        }
        break
    }
    if (-not $found) { Write-Output "    (no HdRemix dlls found)" }

    # Extension versions that bear on the renderer and the viewport.
    Write-Output "  --- key extension versions"
    foreach ($name in @("lightspeed.hydra.remix.core", "lightspeed.hdremix.renderer_settings",
                        "lightspeed.trex.viewports.stagecraft", "lightspeed.trex.schemas",
                        "lightspeed.trex.app.resources")) {
        $dir = Join-Path $root "exts\$name"
        $toml = Join-Path $dir "config\extension.toml"
        if (-not (Test-Path -LiteralPath $toml)) { Write-Output ("    {0,-42} (absent)" -f $name); continue }
        $v = (Select-String -LiteralPath $toml -Pattern '^\s*version\s*=' | Select-Object -First 1)
        $ver = if ($v) { ($v.Line -split '=')[1].Trim().Trim('"') } else { "?" }
        Write-Output ("    {0,-42} {1}" -f $name, $ver)
    }
}

Show-Install $A "INSTALL A"
Show-Install $B "INSTALL B"

Write-Output ""
Write-Output "=============================================================="
Write-Output "HdRemix binary comparison"
$hA = Join-Path $A "exts\lightspeed.hydra.remix.core\deps\hdremix\HdRemix.dll"
$hB = Join-Path $B "exts\lightspeed.hydra.remix.core\deps\hdremix\HdRemix.dll"
# Compare the renderer binaries by hash. Guard every step: an earlier version of this compared two
# null hashes, found them equal, and reported the renderers identical when their sizes plainly
# differed. A comparison that cannot fail loudly is worse than no comparison.
foreach ($pair in @(
        @{ Name = "HdRemix.dll"; A = $hA; B = $hB },
        @{ Name = "d3d9.dll (the Remix runtime)"
           A = (Join-Path $A "exts\lightspeed.hydra.remix.core\deps\hdremix\d3d9.dll")
           B = (Join-Path $B "exts\lightspeed.hydra.remix.core\deps\hdremix\d3d9.dll") })) {

    Write-Output ("  --- {0}" -f $pair.Name)
    $missing = $false
    foreach ($side in @("A", "B")) {
        if (-not (Test-Path -LiteralPath $pair[$side])) {
            Write-Output ("    {0}: MISSING at {1}" -f $side, $pair[$side])
            $missing = $true
        }
    }
    if ($missing) { continue }

    $hashes = @{}
    foreach ($side in @("A", "B")) {
        try {
            $h = Get-FileHash -LiteralPath $pair[$side] -Algorithm SHA256 -ErrorAction Stop
            $hashes[$side] = $h.Hash
            Write-Output ("    {0}  {1}  {2,14:N0} bytes" -f $side, $h.Hash.Substring(0, 20),
                (Get-Item -LiteralPath $pair[$side]).Length)
        } catch {
            Write-Output ("    {0}: hash FAILED -- {1}" -f $side, $_.Exception.Message)
        }
    }
    if ($hashes.Count -ne 2) {
        Write-Output "    cannot compare: a hash could not be computed"
    } elseif ($hashes["A"] -eq $hashes["B"]) {
        Write-Output "    IDENTICAL"
    } else {
        Write-Output "    DIFFERENT -- this binary changed between the two builds"
    }
}
