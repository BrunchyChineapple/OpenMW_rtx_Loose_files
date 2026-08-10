# NVIDIA commits inside the toolkit's VRAM regression window, ranked by whether they can allocate.
#
# The window comes from two toolkit installs the user compared directly:
#   works   1.5.2-0+main.25506.3c8036ff.gl   d3d9.dll built 2026-06-29
#   broken  1.5.2-0+main.27053.48a2b7eb.gl   d3d9.dll built 2026-07-31
# Same capture, same GPU, ~5.7 GB against ~15.6 GB.
#
# Both toolkit d3d9.dll files are builds of dxvk-remix, which is the component this project also
# builds. Our fork is a fork of a community fork rather than of NVIDIA directly, but it carries
# NVIDIA's history, and its newest NVIDIA commits are dated 2026-07-28 -- inside the window. So the
# regressing change is very likely present in our game runtime as well, and it is enumerable from our
# own clone without needing NVIDIA's repository.
#
# Ranking is by file touched rather than by commit message, because a memory regression rarely
# announces itself in its subject line.

param(
    [string]$Repo = "c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix",
    [string]$Since = "2026-06-28",
    [string]$Until = "2026-08-01",
    [switch]$AllCommits
)

Push-Location $Repo
try {
    # Paths whose contents size an allocation. A change under any of these is a candidate.
    $hotPaths = @(
        'rtx_texture_manager', 'rtx_resources', 'rtx_context', 'rtx_scene_manager',
        'rtx_accel_manager', 'rtx_instance_manager', 'rtx_global_volumetrics',
        'rtx_neural_radiance_cache', 'nrc', 'rtx_restir', 'rtx_nee_cache',
        'rtx_opacity_micromap', 'rtx_denoise', 'rtx_dlss', 'rtx_ngx', 'rtx_render_target',
        'dxvk_memory', 'dxvk_image', 'dxvk_buffer', 'dxvk_device', 'dxvk_adapter',
        'rtx_options', 'rtx_option', 'rtx_terrain_baker', 'rtx_texture', 'rtx_bindless',
        'rtx_ray_reconstruction', 'rtx_sparse'
    )

    $range = "--since=$Since --until=$Until"
    $raw = git log HEAD --no-merges --date=short --pretty=format:"%H|%ad|%ae|%s" --since=$Since --until=$Until
    if (-not $raw) { Write-Output "no commits in $Since..$Until"; return }

    $rows = @()
    foreach ($line in $raw) {
        $parts = $line -split '\|', 4
        if ($parts.Count -lt 4) { continue }
        $sha = $parts[0]; $date = $parts[1]; $email = $parts[2]; $subject = $parts[3]
        $files = git show --stat=200 --name-only --pretty=format:"" $sha 2>$null | Where-Object { $_ -ne "" }
        $hits = @()
        foreach ($p in $hotPaths) {
            if ($files -match [regex]::Escape($p)) { $hits += $p }
        }
        $rows += [pscustomobject]@{
            Sha = $sha.Substring(0, 8)
            Date = $date
            Nvidia = ($email -like "*nvidia.com")
            Email = $email
            Subject = $subject
            FileCount = ($files | Measure-Object).Count
            Hot = ($hits | Select-Object -Unique)
        }
    }

    Write-Output ("$($rows.Count) non-merge commits between $Since and $Until")
    Write-Output ("  of which NVIDIA-authored: {0}" -f (($rows | Where-Object { $_.Nvidia }) | Measure-Object).Count)
    Write-Output ""

    $hot = $rows | Where-Object { $_.Hot.Count -gt 0 }
    Write-Output "=============================================================================="
    Write-Output "COMMITS TOUCHING ALLOCATION-RELEVANT CODE ($($hot.Count))"
    Write-Output "=============================================================================="
    foreach ($r in ($hot | Sort-Object Date)) {
        $tag = if ($r.Nvidia) { "NV" } else { "  " }
        Write-Output ("{0} {1} {2}  {3}" -f $tag, $r.Date, $r.Sha, $r.Subject)
        Write-Output ("      files={0}  areas: {1}" -f $r.FileCount, ($r.Hot -join ", "))
    }

    if ($AllCommits) {
        Write-Output ""
        Write-Output "=============================================================================="
        Write-Output "EVERY COMMIT IN THE WINDOW"
        Write-Output "=============================================================================="
        foreach ($r in ($rows | Sort-Object Date)) {
            $tag = if ($r.Nvidia) { "NV" } else { "  " }
            Write-Output ("{0} {1} {2}  {3}" -f $tag, $r.Date, $r.Sha, $r.Subject)
        }
    }
} finally {
    Pop-Location
}
