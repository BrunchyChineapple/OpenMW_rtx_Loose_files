# What a toolkit session opened, and what it said about memory.
#
# The capture's own assets total 592 MiB and it still costs 17 GB, so the interesting question is no
# longer "how big is the capture" but "what else did the toolkit pull in". Replacement mods are the
# obvious candidate: the project layer can carry sublayers pointing at asset libraries that are far
# larger than any capture, and matched replacements are loaded on open.
#
# Prints, in order: every layer/stage the session opened, every reference to an asset root outside the
# capture directory, and anything the session logged about memory or texture budgets.

param(
    [Parameter(Mandatory = $true)][string]$LogPath
)

if (-not (Test-Path -LiteralPath $LogPath)) { throw "no such log: $LogPath" }

function Show($title, $patterns, $limit) {
    Write-Output ""
    Write-Output "=== $title"
    $hits = Select-String -LiteralPath $LogPath -Pattern $patterns
    if (-not $hits) { Write-Output "  (nothing)"; return }
    $seen = @{}
    $n = 0
    foreach ($h in $hits) {
        $line = $h.Line -replace '^\d{4}-\d{2}-\d{2}T[\d:.]+Z \[[\d,]+ms\] ', ''
        $key = $line -replace '[0-9A-F]{16}', '<hash>' -replace '\d+', '<n>'
        if ($seen.ContainsKey($key)) { $seen[$key]++; continue }
        $seen[$key] = 1
        Write-Output ("  " + $line.Trim())
        $n++
        if ($n -ge $limit) { Write-Output "  ... (+$($hits.Count - $n) more lines)"; break }
    }
}

Show "stages and layers opened" @('Opening stage', 'open_stage', 'OpenStage', 'sublayer', 'subLayer', 'Loading layer', 'stage opened', 'SetStage') 30
Show "asset roots referenced outside the capture" @('NVdemo', 'NVMorrowind', 'EManMorrowind', 'David_Morrowind', 'rtx-remix/mods', 'rtx-remix\\mods', 'mod\.usda', 'mods/') 30
Show "memory, budgets and texture streaming" @('VRAM', 'video memory', 'budget', 'out of memory', 'OutOfMemory', 'memory pool', 'texture cache', 'Dedicated', 'heap') 30
Show "texture loading complaints" @('mipmap', 'mip level', 'not have mip', 'compressed', 'DDS', 'texture format') 25
Show "errors" @('\[Error\]', '\[Fatal\]') 25
