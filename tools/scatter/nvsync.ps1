# Compare our dxvk-remix fork against NVIDIA's own upstream.
#
# Our remotes only cover RemixProjGroup (origin) and Kim2091 (upstream). NVIDIA's repository is the
# actual root of this lineage and was never configured, so nothing here has ever been measured against
# it directly -- the claim that the fork "carries NVIDIA commits through late July" came from reading
# commit messages, not from a merge-base.
#
# Adds a remote named 'nvidia' for fetch. Reversible with: git remote remove nvidia
#
# Beyond raw divergence this reports what NVIDIA changed in the specific files this project has been
# working in, because that is what decides whether syncing is worth the disruption.

$repo = 'c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix'
$url = 'https://github.com/NVIDIAGameWorks/dxvk-remix.git'
$branch = 'feature/openmw-numos3sync'

# Files this project has actually modified or investigated in depth.
$hot = @(
    'src/dxvk/rtx_render/rtx_scene_manager.cpp',
    'src/dxvk/rtx_render/rtx_asset_replacer.cpp',
    'src/dxvk/rtx_render/rtx_draw_call_tracker.cpp',
    'src/dxvk/rtx_render/rtx_accel_manager.cpp',
    'src/dxvk/rtx_render/rtx_options.h',
    'src/dxvk/rtx_render/rtx_types.h',
    'src/dxvk/rtx_render/rtx_texture_manager.cpp',
    'src/dxvk/rtx_render/rtx_game_capturer.cpp',
    'src/dxvk/rtx_render/rtx_mod_usd.cpp',
    'src/util/util_fastops.cpp'
)

Push-Location $repo

$null = git remote get-url nvidia 2>$null
if ($LASTEXITCODE -ne 0) {
    git remote add nvidia $url
    Write-Output "added remote 'nvidia' -> $url"
} else {
    Write-Output "remote 'nvidia' already present"
}

Write-Output "fetching (this is a large repository, allow time)..."
git fetch nvidia --quiet 2>&1 | Select-Object -First 5

$refs = @(git branch -r --list 'nvidia/*' --format='%(refname:short)')
Write-Output ""
Write-Output "=== nvidia branches available: $($refs.Count)"
$refs | Select-Object -First 12 | ForEach-Object { Write-Output "    $_" }

$base = 'nvidia/main'
$null = git rev-parse --verify --quiet $base
if ($LASTEXITCODE -ne 0) {
    Write-Output "nvidia/main not found; cannot compare"
    Pop-Location
    return
}

$mb = (git merge-base $branch $base).Trim()
$counts = (git rev-list --left-right --count "$base...$branch").Trim() -split '\s+'

Write-Output ""
Write-Output "=== our branch vs $base"
Write-Output "     merge-base   $($mb.Substring(0,12))  $((git show -s --format='%cd' --date=short $mb).Trim())"
Write-Output "     merge-base subject: $((git show -s --format='%s' $mb).Trim())"
Write-Output "     their tip    $((git log --oneline -1 $base).Trim())  ($((git show -s --format='%cd' --date=short $base).Trim()))"
Write-Output "     NVIDIA ahead by $($counts[0]);  we carry $($counts[1])"

$theirFiles = @(git diff --name-only "$mb..$base")
$ourFiles = @(git diff --name-only "$mb..$branch")
$both = @($theirFiles | Where-Object { $ourFiles -contains $_ })
Write-Output "     files they touched: $($theirFiles.Count);  files we touched: $($ourFiles.Count);  overlap: $($both.Count)"

Write-Output ""
Write-Output "=== what NVIDIA changed since the merge-base, in files this project works in"
foreach ($f in $hot) {
    $n = @(git log --oneline "$mb..$base" -- $f).Count
    $mine = @(git log --oneline "$mb..$branch" -- $f).Count
    if ($n -eq 0 -and $mine -eq 0) { continue }
    Write-Output ("    nvidia {0,4}   ours {1,4}   {2}" -f $n, $mine, $f)
}

Write-Output ""
Write-Output "=== newest 20 NVIDIA commits we do not have"
git log --oneline --no-merges "$mb..$base" | Select-Object -First 20 | ForEach-Object { Write-Output "    $_" }

Pop-Location
