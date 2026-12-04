@echo off
rem ---------------------------------------------------------------------------
rem MEASUREMENT ONLY. Expect tearing or a half-drawn frame. Do not use to play.
rem
rem What this answers: how much of `present` is real GPU work and how much is the
rem readback serialising the pipeline.
rem
rem Every frame on the normal path does a GPU-to-CPU-to-GPU round trip of the 4K
rem image. That costs its own measured time -- readback lock + readback copy +
rem upload, about 9.4 ms indoors at 4K -- but it also stops the GPU from running
rem ahead of the CPU at all. The lost frame overlap has no timing line of its
rem own; it lands inside `present`, which is why present reads 27 ms indoors and
rem still reads 19 ms at the main menu with a single mesh in the scene.
rem
rem Until now that could not be measured, because readbackMode() and
rem syncPointless were wired together: switching the semaphore handshake off
rem switched the readback back on. OPENMW_REMIX_SYNC_NONE breaks that link and
rem runs with neither -- the shared image is sampled directly with nothing
rem ordering Remix's writes against the read.
rem
rem Read the frame cost line at the SAME spot you measured with run.cmd:
rem
rem   present drops a lot   -> the readback was serialising the pipeline, and
rem                            fixing the semaphore handshake properly is worth
rem                            far more than the 9.4 ms the readback lines show.
rem   present stays ~27 ms  -> the readback is worth only its own 9.4 ms, and the
rem                            remaining floor is genuine per-pixel GPU work that
rem                            needs a rendering-side answer instead.
rem
rem The readback lines will read ~0 either way; that is expected and is not the
rem result. `present` is the result.
rem
rem Semaphore safety: syncDisabled() feeds syncPointless, so the unsynchronised
rem copy entry point is used and Remix never signals copyComplete. Nothing is
rem left unconsumed, so this cannot unbalance the binary semaphore pair the way
rem OPENMW_REMIX_SYNC_RETRY did.
rem ---------------------------------------------------------------------------
setlocal
set "OPENMW_REMIX_READBACK=0"
set "OPENMW_REMIX_SYNC_NONE=1"
call "%~dp0run-legacy.cmd" %*
endlocal
