@echo off
rem ---------------------------------------------------------------------------
rem EXPERIMENT. Shows Remix's own present window, which is where DLSS-G's
rem generated frames actually go.
rem
rem The question this answers: do we already have working DLSS Frame Generation
rem that we are throwing away?
rem
rem rtx.frameGenerationType = 1 and rtx.dlfg.maxInterpolatedFrames = 1 are already
rem set in user.conf, and the runtime does initialise DLFG -- the log carries
rem DxvkDLFGCommandListArray and a live DLFG pacer. But interpolated frames exist
rem only in Remix's swapchain, produced during its present. We display
rem rtOutput.m_finalOutput, which is the path tracer's render target from *before*
rem presentation, so every generated frame is discarded. No configuration change
rem can alter that; it is a consequence of where we tap the pipeline.
rem
rem Showing Remix's window puts that swapchain on screen directly.
rem
rem WHAT YOU GET: two windows. Remix's own, path traced and presenting through
rem DLFG, with its developer menu drawn in -- and OpenMW's, which is what you
rem normally look at. Remix's window has no OpenMW GUI in it at all, so this is
rem not playable. It is a measurement.
rem
rem WHAT TO LOOK FOR:
rem   - Is Remix's window visibly smoother than OpenMW's? Doubling should be
rem     obvious rather than marginal.
rem   - Does the DLFG pacer stay quiet in rtx-remix\logs\remix-dxvk.log? The
rem     "fence timed out" warnings previously only ever appeared alongside a lost
rem     device, so their absence matters.
rem   - `present` in the frame cost line. Remix now has a real consumer for its
rem     swapchain, so its present may behave differently.
rem
rem WHY IT MATTERS: if that window is smooth, the architecture is settled and it
rem is not an interpolator. Remix's window becomes the visible one, OpenMW's GL
rem window stops being displayed, and the only real work left is getting OpenMW's
rem GUI into Remix's frame -- cleanly by allocating the overlay image on the
rem Vulkan side and importing it into GL, the mirror of what the composite does
rem today. That deletes the copy, the readback and the semaphore handshake, and
rem gets actual DLSS-G rather than an approximation of it.
rem
rem Readback is off here so the two paths are not competing for the same frame.
rem ---------------------------------------------------------------------------
setlocal
set "OPENMW_REMIX_WINDOW=1"
set "OPENMW_REMIX_READBACK=0"
call "%~dp0run-legacy.cmd" %*
endlocal
