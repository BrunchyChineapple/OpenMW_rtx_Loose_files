# Branch state for both repos, written to a file because interactive git output through this shell keeps
# getting mangled by the prompt echo.
#
# The question being answered: what is on each sync branch that the feature branch does not have, and has
# the feature branch moved on independently since the sync branch left it. The second half decides whether
# folding is a fast-forward or a real merge.

function Show-Repo([string]$path, [string]$feature, [string]$sync) {
    Write-Output "################ $path"
    Push-Location $path
    try {
        Write-Output "current: $(git branch --show-current)"
        Write-Output ''
        Write-Output '--- local branches'
        git branch --format='%(refname:short)  ->  %(objectname:short)  %(subject)' | ForEach-Object { "  $_" }
        Write-Output ''
        Write-Output "--- merge base of $feature and $sync"
        $base = (git merge-base $feature $sync 2>$null)
        if ($LASTEXITCODE -ne 0 -or -not $base) { Write-Output '  (one of the branches does not exist)'; return }
        Write-Output "  $base  $(git log --oneline -1 $base)"
        Write-Output ''
        Write-Output "--- on $sync but not $feature"
        git log --oneline "$feature..$sync" | ForEach-Object { "  $_" }
        Write-Output ''
        Write-Output "--- on $feature but not $sync (would make this a real merge)"
        git log --oneline "$sync..$feature" | ForEach-Object { "  $_" }
        Write-Output ''
        Write-Output '--- working tree'
        $st = git status --short
        if ($st) { $st | ForEach-Object { "  $_" } } else { Write-Output '  clean' }
        Write-Output ''
    } finally { Pop-Location }
}

Show-Repo 'C:\rtxgames\Vibe-Reverse-Engineering\openmw' 'feature/openmw-numos3sync' 'sync/openmw-upstream-2026-08-08'
Show-Repo 'C:\rtxgames\Vibe-Reverse-Engineering\dxvk-remix' 'feature/remix-api-backend' 'sync/nvidia-2026-08-08'
