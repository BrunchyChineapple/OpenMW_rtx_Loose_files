# True workspace sizes, not following reparse points.
#
# The first survey followed a link cycle and inflated everything:
#   RTXremixOpenMW\rtx-remix\mods\OpenMWRTX -> C:\rtxgames\OpenMWRTX
#   C:\rtxgames\OpenMWRTX\deps              -> RTXremixOpenMW\rtx-remix
# Each link is intentional -- the runtime finds the project through the first, the project finds the
# capture output through the second -- but together they close a loop, so a recursive walk revisits the
# same directories indefinitely. It reported the same 30 dump files, 268.6 MiB, once per level.
#
# This walk skips any directory carrying the ReparsePoint attribute, so each real byte is counted once.
# EnumerateDirectories/EnumerateFiles rather than Get-Item per entry, because the latter is far too slow
# across ~100k files.

$root = 'c:\rtxgames\Vibe-Reverse-Engineering'

function Measure-Tree([string]$Path) {
    $bytes = [long]0
    $files = 0
    $links = 0
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($Path)

    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        try {
            $di = New-Object System.IO.DirectoryInfo $dir
            foreach ($sub in $di.EnumerateDirectories()) {
                if ($sub.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { $links++; continue }
                $stack.Push($sub.FullName)
            }
            foreach ($f in $di.EnumerateFiles()) {
                if ($f.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { $links++; continue }
                $bytes += $f.Length
                $files++
            }
        } catch { }
    }
    return [pscustomobject]@{ Bytes = $bytes; Files = $files; Links = $links }
}

Write-Output "=== true top-level sizes (reparse points not followed)"
$rows = New-Object System.Collections.Generic.List[object]
foreach ($e in Get-ChildItem -LiteralPath $root -Force -ErrorAction SilentlyContinue) {
    if ($e.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        $rows.Add([pscustomobject]@{ Name = $e.Name + ' [LINK]'; MiB = 0.0; Files = 0; Links = 1 })
        continue
    }
    if ($e.PSIsContainer) {
        $m = Measure-Tree $e.FullName
        $rows.Add([pscustomobject]@{ Name = $e.Name + '\'; MiB = [math]::Round($m.Bytes / 1MB, 1); Files = $m.Files; Links = $m.Links })
    } else {
        $rows.Add([pscustomobject]@{ Name = $e.Name; MiB = [math]::Round($e.Length / 1MB, 1); Files = 1; Links = 0 })
    }
}

$rows | Sort-Object MiB -Descending | Where-Object { $_.MiB -ge 1 -or $_.Links -gt 0 } | ForEach-Object {
    Write-Output ("  {0,10:N1} MiB  {1,8:N0} files  {2,4} links  {3}" -f $_.MiB, $_.Files, $_.Links, $_.Name)
}
$total = ($rows | Measure-Object -Property MiB -Sum).Sum
Write-Output ("  {0,10:N1} MiB  TOTAL ({1:N2} GiB)" -f $total, ($total / 1024))
Write-Output ""

Write-Output "=== every reparse point in the workspace, with its target"
$found = 0
$stack = New-Object System.Collections.Generic.Stack[string]
$stack.Push($root)
while ($stack.Count -gt 0) {
    $dir = $stack.Pop()
    try {
        $di = New-Object System.IO.DirectoryInfo $dir
        foreach ($sub in $di.EnumerateDirectories()) {
            if ($sub.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                $item = Get-Item -LiteralPath $sub.FullName -Force -ErrorAction SilentlyContinue
                $tgt = if ($item) { $item.Target } else { '?' }
                $kind = if ($item) { $item.LinkType } else { '?' }
                Write-Output ("  {0,-14} {1}" -f $kind, $sub.FullName.Substring($root.Length + 1))
                Write-Output ("                 -> {0}" -f $tgt)
                $found++
                continue
            }
            $stack.Push($sub.FullName)
        }
    } catch { }
}
if ($found -eq 0) { Write-Output "  none" }
