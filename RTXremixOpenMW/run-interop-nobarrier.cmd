@echo off
REM Diagnostic only. Interop path, with the texture barrier dropped from the semaphore wait.
REM
REM glWaitSemaphoreEXT is given both a semaphore and a list of textures to barrier, and it returned
REM GL_INVALID_OPERATION (0x502) with both a valid semaphore and a valid texture. Dropping the barrier
REM separates the two possible culprits:
REM
REM   wait succeeds  -> the semaphore is fine and the texture barrier is what the driver rejects,
REM                     most likely the GL_LAYOUT_GENERAL_EXT layout we claim for the shared image
REM   wait still fails -> the semaphore itself is unacceptable, and the barrier is irrelevant
REM
REM NOT a fix and not shippable: without the barrier the driver is not told to make Remix's write
REM visible to the texture, so the sampled image may be stale or wrongly laid out. It answers one
REM question and nothing more.
setlocal
set "OPENMW_REMIX_READBACK=0"
set "OPENMW_REMIX_SYNC_NO_TEXBARRIER=1"
call "%~dp0run-legacy.cmd" %*
endlocal
