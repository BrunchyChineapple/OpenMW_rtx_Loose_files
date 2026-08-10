# Is our game runtime shipping the same NRC/CUDA stack as the regressed toolkit build?
#
# The DLL swap failed because the two toolkit builds are an entire platform apart: different USD
# library naming, Python 3.10 vs 3.11, TBB vs TBB12, and CUDA 12 vs CUDA 13. That failure is more
# informative than the test would have been, because CUDA and NVRTC are in that folder for one reason
# -- the neural radiance cache -- and NRC_Vulkan.dll changed size across the window while NVRTC more
# than doubled.
#
# It also matches the one bucket in our own measurements that nothing inside the capture could
# explain: 4,475 MiB reported as "outside the allocator", which our engine's own comment attributes to
# "DLSS and NGX working memory, raytracing pipeline state, bindless descriptor pools, NRC". NRC's CUDA
# allocations are invisible to Remix's allocator by construction.
#
# So: compare by content hash, not by size, whether our game ships the pre- or post-regression NRC.

$targets = @("NRC_Vulkan.dll", "cudart64_13.dll", "cudart64_12.dll", "nvrtc64_130_0.dll",
    "nvrtc64_120_0.dll", "nvrtc-builtins64_133.dll", "nvrtc-builtins64_125.dll", "NRD.dll")

$locations = [ordered]@{
    "OUR GAME       " = "c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\_output"
    "TOOLKIT broken " = "D:\backups\cleankit\exts\lightspeed.hydra.remix.core\deps\hdremix"
    "TOOLKIT working" = "C:\rtxgames\test\exts\lightspeed.hydra.remix.core\deps\hdremix"
}

foreach ($t in $targets) {
    Write-Output "=== $t"
    $hashes = @{}
    foreach ($label in $locations.Keys) {
        $p = Join-Path $locations[$label] $t
        if (-not (Test-Path -LiteralPath $p)) {
            Write-Output ("  {0}  -- absent --" -f $label)
            continue
        }
        $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash
        $hashes[$label] = $h
        Write-Output ("  {0}  {1}  {2,14:N0} bytes" -f $label, $h.Substring(0, 20),
            (Get-Item -LiteralPath $p).Length)
    }
    # State the verdict rather than leaving it to be eyeballed.
    $game = $hashes["OUR GAME       "]
    $bad = $hashes["TOOLKIT broken "]
    $good = $hashes["TOOLKIT working"]
    if ($game -and $bad -and $game -eq $bad) {
        Write-Output "  VERDICT: our game matches the REGRESSED toolkit build"
    } elseif ($game -and $good -and $game -eq $good) {
        Write-Output "  VERDICT: our game matches the WORKING toolkit build"
    } elseif ($game) {
        Write-Output "  VERDICT: our game matches neither toolkit build"
    }
    Write-Output ""
}
