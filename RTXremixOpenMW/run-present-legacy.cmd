@echo off
REM Remix presents to the screen itself. OpenMW stops moving Remix's image entirely.
REM
REM This is the only arrangement in which DLSS Frame Generation can reach the screen, and the reason is
REM structural rather than a setting we have wrong. Interpolated frames are produced during Remix's
REM present and exist only inside its swapchain. Every host path we have used until now displays
REM rtOutput.m_finalOutput -- the path tracer's target, sampled before presentation -- so an interpolated
REM frame has nowhere to appear and is discarded the moment it is made.
REM
REM It is worse than discarding them. DLFG is never brought up at all in a host that does not present:
REM src/dxvk/rtx_render/rtx_fork_upscaler_ui.cpp records that plainly, having crashed the runtime with an
REM access violation the instant the developer menu was opened, because the menu reached for a DLFG
REM device pointer that a non-presenting host never creates. That comment is our own fork's, written
REM after someone hit exactly this.
REM
REM So the dev menu reporting "Status: active - DLSS Frame Generation, 2x." in the composited paths says
REM nothing. It is assembled from the configuration and from hardware support, not from work performed.
REM
REM What this mode changes, all of it in the host:
REM   - Remix's present window is created visible instead of offscreen, and is the only place its image
REM     appears. It is shown with SW_SHOWNOACTIVATE, so OpenMW keeps keyboard focus: play in OpenMW's
REM     window, watch this one. Click it only when you want the Remix menu.
REM   - No copy of Remix's output, on either the interop or the readback path.
REM   - No composite, so OpenMW's window shows OpenMW's own rasterised frame.
REM
REM That last point makes the two windows genuinely useful rather than a mess: rasterised and path traced,
REM the same scene, side by side. It is also the difference between this and the earlier attempt, which
REM was unusable -- that one had Remix presenting for real while we still copied from its render target
REM unsynchronised, so two configurations fought over one surface. The static image with scanline tearing
REM and the crash on cell load both came from that, not from Remix presenting.
REM
REM What to look for, in this order:
REM   1. Does the Remix window show a moving path-traced scene? A window still at RGB(40,0,60) dark purple
REM      has never been presented into, which is an observation rather than a guess.
REM   2. Is it visibly smoother than the frame-cost log's frame time implies? That is frame generation
REM      doing its job, and it is the whole point of the exercise.
REM   3. remix-dxvk.log for "DLFG" lines. Previously the only ones that ever appeared came alongside a
REM      lost device.
REM
REM Nothing here persists. run.cmd on its own goes back to the composited path.
setlocal
set "OPENMW_REMIX_PRESENT=1"

REM Keep the overlay layers out of the present path.
REM
REM Remix's own crash report tags this machine has_steam_overlay=true and has_any_overlay=true, and the
REM loader offers GOG Galaxy, Epic EOS, OBS, Rockstar Social Club and Steam overlay layers alongside the
REM Steam fossilize layer. Every one of them wraps vkQueuePresentKHR.
REM
REM That matters much more with frame generation than without it. DLFG does not present on the calling
REM thread: DxvkDLFGPresenter spawns a present thread and a pacer thread, and presentation happens there
REM while the game thread carries on. An overlay that assumes presents arrive from one thread, or that
REM keeps unguarded per-swapchain state, now has two writers and no idea.
REM
REM ~implicit~ disables only the layers the loader injects on its own, which is exactly this set; layers a
REM program explicitly asks for are untouched. Supported by loader 1.3.234 and newer, and this machine
REM reports 1.4.341.
REM
REM This is an experiment, not a diagnosis. The crash produced no dump and no error line -- the log simply
REM stops -- which fits an unhandled exception or a fault on a thread the crash catcher does not cover, and
REM DLFG's pacer thread throws DxvkError outright on a failed timestamp query. Overlays are the cheapest
REM candidate to eliminate and the one with the most prior form. Remove this line to put them back.
set "VK_LOADER_LAYERS_DISABLE=~implicit~"

REM Nothing reads Remix's output back in this mode, so do not pay for it or let it change behaviour.
REM
REM The engine already skips the read itself, but the readback flag is also what ImportOperation consults
REM before importing at all -- and with it on, OpenMW's interface overlay was never imported and so never
REM drawn, with only an info line to say so. That guard has since been narrowed to the direction it was
REM written for, but leaving readback on here would still be claiming something untrue about the frame.
set "OPENMW_REMIX_READBACK=0"

call "%~dp0run-legacy.cmd" %*
endlocal
