# Current memory footprint of the toolkit and the game, plus per-adapter VRAM from the performance
# counters. Written as a file because long inline pipelines get mangled by this shell.
$rows = @()
foreach ($p in Get-Process) {
    if ($p.ProcessName -notmatch 'kit|omni|remix|openmw|dxvk') { continue }
    $rows += [pscustomobject]@{
        Name    = $p.ProcessName
        Id      = $p.Id
        WS_GB   = [math]::Round($p.WorkingSet64 / 1GB, 2)
        Priv_GB = [math]::Round($p.PrivateMemorySize64 / 1GB, 2)
    }
}
if ($rows.Count -eq 0) {
    Write-Output "no toolkit or game process running"
} else {
    $rows | Sort-Object WS_GB -Descending | Format-Table -AutoSize | Out-String -Width 200
}

Write-Output "--- GPU dedicated memory by process (GPU Engine counters) ---"
try {
    $c = Get-Counter '\GPU Process Memory(*)\Dedicated Usage' -ErrorAction Stop
    $agg = @{}
    foreach ($s in $c.CounterSamples) {
        if ($s.CookedValue -lt 104857600) { continue }   # ignore anything under 100 MB
        # $PID is a read-only automatic variable in PowerShell, hence the different name.
        if ($s.InstanceName -match 'pid_(\d+)') {
            $owner = $matches[1]
            if (-not $agg.ContainsKey($owner)) { $agg[$owner] = 0 }
            $agg[$owner] += $s.CookedValue
        }
    }
    foreach ($k in ($agg.Keys | Sort-Object { -$agg[$_] })) {
        $nm = try { (Get-Process -Id $k -ErrorAction Stop).ProcessName } catch { '(exited)' }
        Write-Output ("  pid {0,-8} {1,-22} {2,8:N2} GB dedicated" -f $k, $nm, ($agg[$k] / 1GB))
    }
    if ($agg.Count -eq 0) { Write-Output "  nothing above 100 MB" }
} catch {
    Write-Output "  GPU counters unavailable: $($_.Exception.Message)"
}

Write-Output "--- system memory ---"
$os = Get-CimInstance Win32_OperatingSystem
$totGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$freeGB = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
Write-Output ("  {0} GB total, {1} GB free, {2} GB in use" -f $totGB, $freeGB, [math]::Round($totGB - $freeGB, 1))
