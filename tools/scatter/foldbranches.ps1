# Fold each sync branch into its feature branch.
#
# Both are fast-forwards: the feature branch still points at the commit its sync branch was created from and
# has not moved since. So this advances the branch pointer rather than merging, which avoids a merge commit
# that would record nothing, and avoids checking out the older tree on the way -- a checkout would rewrite
# file timestamps and send Ninja off to rebuild artifacts that are already correct.
#
# Refuses to move anything unless git confirms the feature branch is an ancestor of the sync branch, so a
# branch that has quietly gained its own commits fails loudly instead of losing them.

$repos = @(
    @{ Path = 'C:\rtxgames\Vibe-Reverse-Engineering\openmw'
       Feature = 'feature/remix-api-backend'
       Sync = 'sync/openmw-upstream-2026-08-08' }
    @{ Path = 'C:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix'
       Feature = 'feature/openmw-numos3sync'
       Sync = 'sync/nvidia-2026-08-08' }
)

foreach ($r in $repos) {
    Write-Output "################ $($r.Path)"
    Push-Location $r.Path
    try {
        $dirty = git status --porcelain
        if ($dirty) {
            Write-Output '  ABORT: working tree is not clean'
            $dirty | ForEach-Object { Write-Output "    $_" }
            continue
        }

        $before = (git rev-parse --short $r.Feature)
        $target = (git rev-parse --short $r.Sync)
        Write-Output "  $($r.Feature): $before"
        Write-Output "  $($r.Sync): $target"

        git merge-base --is-ancestor $r.Feature $r.Sync
        if ($LASTEXITCODE -ne 0) {
            Write-Output '  ABORT: not a fast-forward, the feature branch has commits of its own'
            continue
        }

        $count = (git rev-list --count "$($r.Feature)..$($r.Sync)")
        Write-Output "  fast-forward of $count commit(s)"

        git branch -f $r.Feature $r.Sync
        if ($LASTEXITCODE -ne 0) { Write-Output '  ABORT: branch move failed'; continue }

        git checkout --quiet $r.Feature
        Write-Output "  now on $(git branch --show-current) at $(git rev-parse --short HEAD)"

        git push myfork $r.Feature 2>&1 | ForEach-Object { Write-Output "    push: $_" }
        Write-Output "  myfork/$($r.Feature) -> $(git rev-parse --short "myfork/$($r.Feature)")"
    } finally { Pop-Location }
    Write-Output ''
}
