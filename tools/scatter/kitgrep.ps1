# Grep the toolkit's Python extensions.
#
# The linchpin question: does the toolkit apply the capture's embedded remix_config to HdRemix? The
# toolkit renders through HdRemix, which is the Remix runtime, so if it does then this project's
# rtx.conf is configuring the toolkit's renderer and the config differences matter. If it does not,
# both captures render under the toolkit's own settings and the config is a dead end.
#
# Written as a file because long inline pipelines get mangled by this shell.

param(
    [Parameter(Mandatory = $true)][string]$Pattern,
    [string]$Root = "D:\backups\cleankit\exts",
    [int]$Max = 40,
    [string]$Include = "*.py"
)

if (-not (Test-Path -LiteralPath $Root)) { throw "no such root: $Root" }

$files = Get-ChildItem -LiteralPath $Root -Recurse -Include $Include -File -ErrorAction SilentlyContinue
Write-Output "scanning $($files.Count) files under $Root for /$Pattern/"
Write-Output ""

$shown = 0
foreach ($f in $files) {
    $hits = Select-String -LiteralPath $f.FullName -Pattern $Pattern -ErrorAction SilentlyContinue
    foreach ($h in $hits) {
        $rel = $f.FullName.Substring($Root.Length).TrimStart('\')
        Write-Output ("{0}:{1}: {2}" -f $rel, $h.LineNumber, $h.Line.Trim())
        $shown++
        if ($shown -ge $Max) { Write-Output "... (truncated at $Max)"; return }
    }
}
if ($shown -eq 0) { Write-Output "no matches" }
