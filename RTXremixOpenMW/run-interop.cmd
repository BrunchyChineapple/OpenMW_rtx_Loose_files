@echo off
REM Launches with the zero-copy GL interop path instead of the CPU readback round trip.
REM
REM Readback costs roughly 13 ms of a 36 ms frame -- a GPU-to-CPU-to-GPU trip of ~33 MB at 4K -- and
REM none of it buys any visual quality. It was the only way to see Remix's output while the shared
REM image could not be imported at all: Remix reports VK_FORMAT_R16G16B16A16_SFLOAT (97) and
REM glinterop.cpp had no mapping for it, so the import failed before the semaphores were even reached.
REM
REM Two outcomes are possible and both are safe. If the semaphore handshake works, the readback lines
REM in the frame-cost log go to zero. If glWaitSemaphoreEXT still fails, the composite sets its own
REM failure flag and falls back to readback by itself -- but for the frames before it notices, the
REM shared image is being read with no synchronisation, so tearing or a partially rendered frame is
REM possible. Nothing persists; run.cmd on its own goes back to the known-good path.
REM OPENMW_REMIX_SYNC_RETRY makes the composite retry a failed wait instead of latching the failure on the
REM first one. Without it the whole diagnosis rests on a single sample taken on the first armed frame, which
REM is exactly where a startup race would land -- a wait that fails once and then works means the signal had
REM simply not reached the GPU yet, and a wait that never works means the ordering is genuinely wrong. Those
REM need opposite fixes and the single sample cannot tell them apart.
REM
REM It carries a real risk, which is why it is not on by default: falling back releases the shared image,
REM because holding an unsynchronised alias of memory Remix writes every frame faulted the device once
REM already, and retrying keeps that alias alive for the retry window.
setlocal
set "OPENMW_REMIX_READBACK=0"
REM Left off after measuring. The retry did its job -- one failure, then success on the next frame, so the
REM 0x502 was a startup race and not the ordering fault it looked like. But succeeding put us on the real
REM zero-copy handshake for the first time, and it hangs: the GL wait is accepted and then never satisfied,
REM which stalls the pipeline and takes the process down with it. Turning this back on reproduces that hang.
set "OPENMW_REMIX_SYNC_RETRY=0"
call "%~dp0run-legacy.cmd" %*
endlocal
