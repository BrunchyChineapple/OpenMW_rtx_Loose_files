# Find the out-of-memory report across every Omniverse log, not one file with one pattern.
#
# Written after reporting "no out-of-memory error at all" on the strength of a single log and a narrow
# pattern list, when the user had seen the message on screen. An absence found by one grep is not an
# absence. This searches every log written today, with the vocabulary these stacks actually use, and
# reports which file each hit came from so the right session can be read in full.

param(
    [string]$Root = "$env:USERPROFILE\.nvidia-omniverse\logs",
    [int]$SinceHours = 12
)

$cutoff = (Get-Date).AddHours(-$SinceHours)
$files = Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue |
         Where-Object { $_.LastWriteTime -ge $cutoff }

Write-Output "scanning $($files.Count) log files written since $($cutoff.ToString('yyyy-MM-dd HH:mm'))"
Write-Output ""

# Vulkan, CUDA, Windows, C++ and Omniverse all phrase this differently.
$patterns = @(
    'out of memory', 'out-of-memory', 'OutOfMemory', 'OUT_OF_MEMORY', 'oom',
    'bad_alloc', 'std::bad_alloc', 'allocation failed', 'failed to allocate', 'cannot allocate',
    'insufficient memory', 'not enough memory', 'memory exhausted', 'exhausted',
    'ERROR_OUT_OF_DEVICE_MEMORY', 'ERROR_OUT_OF_HOST_MEMORY', 'ERROR_OUT_OF_POOL_MEMORY',
    'CUDA_ERROR_OUT_OF_MEMORY', 'cudaErrorMemoryAllocation',
    'device memory', 'host memory', 'vidmem', 'VRAM',
    'budget exceeded', 'over budget', 'heap', 'reserve failed',
    'terminate', 'abort', 'unhandled exception', 'access violation'
)

$hits = @{}
foreach ($f in $files) {
    foreach ($p in $patterns) {
        $found = Select-String -LiteralPath $f.FullName -Pattern $p -SimpleMatch -ErrorAction SilentlyContinue
        foreach ($h in $found) {
            $line = ($h.Line -replace '^\d{4}-\d{2}-\d{2}T?[\d:.\s]*Z? ?\[[\d,]+ms\] ?', '').Trim()
            if ($line.Length -gt 220) { $line = $line.Substring(0, 217) + '...' }
            $key = "$($f.Name)|$line"
            if (-not $hits.ContainsKey($key)) {
                $hits[$key] = [pscustomobject]@{
                    File = $f.Name; Time = $f.LastWriteTime; Line = $line; Pattern = $p
                }
            }
        }
    }
}

if ($hits.Count -eq 0) {
    Write-Output "no matches in any log. The message may have been a dialog rather than a logged line,"
    Write-Output "or written by the driver rather than the application. Check:"
    Write-Output "  Windows Event Viewer > Application, around the time of the load"
    Write-Output "  $env:LOCALAPPDATA\ov\data\Kit\RTX Remix\1.5\crash_*.txt"
    exit 0
}

Write-Output "$($hits.Count) distinct matching lines:"
Write-Output ""
foreach ($h in ($hits.Values | Sort-Object File, Line)) {
    Write-Output ("[{0}]  {1}" -f $h.File, $h.Line)
}

Write-Output ""
Write-Output "=== crash reports written today"
$crashDir = "$env:LOCALAPPDATA\ov\data\Kit\RTX Remix\1.5"
Get-ChildItem -LiteralPath $crashDir -Filter "crash_*" -File -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -ge $cutoff } |
    ForEach-Object { Write-Output ("  {0}  {1}  {2:N0} bytes" -f $_.Name, $_.LastWriteTime, $_.Length) }
