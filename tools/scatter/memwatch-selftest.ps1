# Confirm the per-process GPU memory counter resolves before relying on it for a real measurement.
#
# A counter path that silently returns nothing would produce a clean-looking run of NaNs, and given how
# many confounded numbers this investigation has already acted on, the instrument gets checked first.
$target = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -eq 'dwm' } |
          Select-Object -First 1
if (-not $target) { Write-Output "no dwm process to test against"; exit 1 }

Write-Output "testing against pid $($target.Id) (dwm)"
try {
    $samples = (Get-Counter "\GPU Process Memory(pid_$($target.Id)*)\Dedicated Usage" -ErrorAction Stop).CounterSamples
    Write-Output "counter resolved: $($samples.Count) instance(s)"
    $total = 0
    foreach ($s in $samples) {
        $total += $s.CookedValue
        Write-Output ("  {0,-56} {1,10:N2} MB" -f $s.InstanceName, ($s.CookedValue / 1MB))
    }
    Write-Output ("  TOTAL {0:N2} GB" -f ($total / 1GB))
    Write-Output ""
    Write-Output "instrument OK"
} catch {
    Write-Output "counter FAILED: $($_.Exception.Message)"
    Write-Output "memwatch.ps1 will report workingSet only; read VRAM from the viewport HUD instead."
}
