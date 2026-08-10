# Backport the newer toolkit's capture-camera restore into the older build.
#
# Symptom: opening the project in C:\rtxgames\test comes up extremely zoomed in, and switching to a
# different capture and back restores a sane view. The same project in D:\backups\cleankit is fine.
#
# Those two installs are different toolkit builds (main.25506 vs main.27053), not merely one with two
# extra extensions, and EventCapturePerspToPerspCore.core -- the code that copies a capture's camera onto
# /OmniverseKit_Persp -- differs between them. The older version copies with Sdf.CopySpec onto whatever
# session spec already exists, so stale camera attributes survive the copy. The newer version clears the
# game-camera overrides and the perspective session spec first, then copies, then frames the
# pseudo-orthographic cameras. A leftover focal length matters here: the pseudo-orthographic cameras use
# 1000.0, and that value on the perspective camera looks exactly like being zoomed in.
#
# Backports two files only:
#   lightspeed.trex.utils.common/.../camera.py                 (new module, absent in the old build)
#   lightspeed.event.capture_persp_to_persp/.../core.py         (rewritten to use it)
#
# extension.toml is deliberately NOT copied: the newer one declares kit_sdk_version = "110.*" and this
# build is Kit 106.5, so copying it risks the extension being refused outright.
#
# camera.py imports only math, typing, carb, lightspeed.common.constants and pxr, all of which the old
# build has, and the newer core.py adds no dependency the old manifest lacks.

param([switch]$Revert)

$old = 'C:\rtxgames\test\exts'
$new = 'D:\backups\cleankit\exts'
$backups = 'c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\backups'

$files = @(
    @{ Rel = 'lightspeed.trex.utils.common\lightspeed\trex\utils\common\camera.py'; New = $true },
    @{ Rel = 'lightspeed.event.capture_persp_to_persp\lightspeed\event\capture_persp_to_persp\core.py'; New = $false }
)

if (-not (Test-Path -LiteralPath $backups)) { New-Item -ItemType Directory -Path $backups -Force | Out-Null }

if ($Revert) {
    Write-Output "=== reverting"
    # camera.py did not exist before, so removing it restores the original state.
    $cam = Join-Path $old $files[0].Rel
    if (Test-Path -LiteralPath $cam) { Remove-Item -LiteralPath $cam -Force; Write-Output "  removed camera.py" }
    $bak = Get-ChildItem -LiteralPath $backups -Filter 'core.py.*.bak' -ErrorAction SilentlyContinue |
           Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($bak) {
        Copy-Item -LiteralPath $bak.FullName -Destination (Join-Path $old $files[1].Rel) -Force
        Write-Output "  restored core.py from $($bak.Name)"
    } else {
        Write-Output "  NO BACKUP FOUND for core.py - restore manually from the clean toolkit or a fresh install"
    }
    return
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
Write-Output "=== backporting"

foreach ($f in $files) {
    $src = Join-Path $new $f.Rel
    $dst = Join-Path $old $f.Rel

    if (-not (Test-Path -LiteralPath $src)) { Write-Output "  MISSING SOURCE: $($f.Rel)"; continue }

    if (Test-Path -LiteralPath $dst) {
        $bak = Join-Path $backups ("{0}.{1}.bak" -f (Split-Path -Leaf $dst), $stamp)
        Copy-Item -LiteralPath $dst -Destination $bak -Force
        Write-Output ("  backed up {0} -> {1}" -f (Split-Path -Leaf $dst), (Split-Path -Leaf $bak))
    } elseif (-not $f.New) {
        Write-Output "  expected an existing file at $($f.Rel), not found"
    }

    Copy-Item -LiteralPath $src -Destination $dst -Force
    $ok = (Get-FileHash -LiteralPath $src).Hash -eq (Get-FileHash -LiteralPath $dst).Hash
    Write-Output ("  installed {0,-12} verified={1}" -f (Split-Path -Leaf $dst), $ok)
}

Write-Output ""
Write-Output "=== manifest left alone (old kit_sdk_version preserved)"
Select-String -LiteralPath (Join-Path $old 'lightspeed.event.capture_persp_to_persp\config\extension.toml') -Pattern '^version|kit_sdk_version' |
    ForEach-Object { Write-Output "  $($_.Line.Trim())" }
