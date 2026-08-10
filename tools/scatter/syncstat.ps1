# Report how far each fork has drifted from upstream, and how much a rebase would actually hurt.
#
# Divergence counts alone do not predict rebase pain. What matters is whether upstream touched the same
# files we did since the merge-base: 95 commits that never go near our files rebase cleanly, while 5
# that land in the files we rewrote do not. So this reports the file-level intersection as well.
#
# Written to a file rather than run inline because a foreach loop calling git inline gets mangled by the
# shell here.

$repos = @(
    [pscustomobject]@{
        Name   = 'openmw'
        Path   = 'c:\rtxgames\Vibe-Reverse-Engineering\openmw'
        Branch = 'feature/remix-api-backend'
        Bases  = @('origin/master')
    },
    [pscustomobject]@{
        Name   = 'dxvk-remix'
        Path   = 'c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix'
        Branch = 'feature/openmw-numos3sync'
        Bases  = @('origin/main', 'origin/numos3', 'upstream/main')
    }
)

foreach ($r in $repos) {
    Write-Output "################ $($r.Name)  [$($r.Branch)]"
    Push-Location $r.Path

    foreach ($base in $r.Bases) {
        $null = git rev-parse --verify --quiet $base
        if ($LASTEXITCODE -ne 0) { Write-Output "  $base : not present"; continue }

        $mb = (git merge-base $r.Branch $base).Trim()
        $counts = (git rev-list --left-right --count "$base...$($r.Branch)").Trim() -split '\s+'
        $theirs = [int]$counts[0]
        $ours = [int]$counts[1]

        $mbDate = (git show -s --format=%cd --date=short $mb).Trim()
        $tipDate = (git show -s --format=%cd --date=short $base).Trim()
        $tipMsg = (git log --oneline -1 $base).Trim()

        Write-Output ""
        Write-Output "  === vs $base"
        Write-Output "     merge-base   $($mb.Substring(0,10))  $mbDate"
        Write-Output "     their tip    $tipMsg  ($tipDate)"
        Write-Output "     they are ahead by $theirs;  we carry $ours commit(s)"

        $theirFiles = @(git diff --name-only "$mb..$base")
        $ourFiles = @(git diff --name-only "$mb..$($r.Branch)")
        $both = @($theirFiles | Where-Object { $ourFiles -contains $_ })

        Write-Output "     files they touched: $($theirFiles.Count);  files we touched: $($ourFiles.Count)"
        Write-Output "     OVERLAP (rebase conflict risk): $($both.Count)"
        if ($both.Count -gt 0) {
            $both | Select-Object -First 15 | ForEach-Object { Write-Output "        $_" }
            if ($both.Count -gt 15) { Write-Output "        ... and $($both.Count - 15) more" }
        }
    }

    Pop-Location
    Write-Output ""
}
