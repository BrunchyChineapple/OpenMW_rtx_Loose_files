@echo off
REM ===========================================================================
REM  THE launcher. If you are asking "what do I run", it is this file.
REM
REM    run.cmd                 OpenMW's own world, path traced by Remix.
REM    run.cmd testscene       Remix's built-in test scene instead: its own
REM                            camera, one lit quad, one sphere light. Renders
REM                            regardless of the engine, so it separates "can
REM                            Remix's pixels reach the screen" from "is OpenMW
REM                            feeding Remix correctly".
REM    run.cmd newgame         Skip the menu straight into a fresh default
REM                            character, which is what the plain run used to do.
REM    run.cmd lit             World lit only by submitted lights and the sky,
REM                            with the self-lit fallback material off. This is
REM                            what the lighting actually looks like; the default
REM                            adds a flat emissive term so nothing can hide in
REM                            the dark while lighting is still being brought up.
REM    run.cmd geohash         World, showing Remix's geometry-hash debug view:
REM                            every mesh in the acceleration structure gets its
REM                            own flat colour. Independent of materials,
REM                            lighting, emission and exposure, so it answers one
REM                            question only -- is the geometry in the BVH and
REM                            being hit by primary rays. Sky stays sky.
REM    run.cmd depth           Same idea with primary depth instead. Useful as a
REM                            second opinion, and shows shape rather than
REM                            identity.
REM    run.cmd albedo          Surface albedo at the primary hit. Only worth
REM                            looking at once geohash says the geometry is
REM                            there; it separates "wrong material" from
REM                            "no surface".
REM    run.cmd white           Replace Remix's image with a flat 1.0 white, so
REM                            the screen can be compared against a number
REM                            instead of against another image. OpenMW's own
REM                            interface still draws on top, by the ordinary
REM                            raster path into the same framebuffer and the same
REM                            present -- so the UI's white is a control that
REM                            sits right next to ours in the same frame.
REM    run.cmd grey            The same at 0.5.
REM    run.cmd wedge           Five bands, black to white, left to right. Uniform
REM                            dimness and a crushed range look identical in a
REM                            photograph but not in a wedge.
REM
REM  Double-clickable equivalents: run-white.cmd, run-grey.cmd, run-wedge.cmd.
REM
REM  The debug views need no rebuild: rtx.debugView.debugViewIdx already reads
REM  DXVK_RTX_DEBUG_VIEW_INDEX, and DebugView::dispatchRenderToOutput writes into
REM  m_finalOutput, which is the image this host copies. Note the debug view runs
REM  after the developer menu is drawn, so it paints over the menu -- pick the
REM  view here rather than in the menu.
REM
REM  Alt+X       toggle Remix's developer menu
REM  Alt+Delete  toggle the menu's mouse cursor
REM  Alt+Backspace toggle Remix's own input blocking
REM
REM  Do not turn raytracing off in the menu. The menu is drawn from inside the
REM  raytracing path, so switching it off takes the menu with it and there is no
REM  way back without restarting.
REM
REM  If the frame looks like ordinary rasterised OpenMW, that is the compositor
REM  standing down on purpose: it only overwrites OpenMW's frame when Remix
REM  actually submitted something, so an upstream failure shows the normal game
REM  rather than a black screen. The number that matters is in openmw.log:
REM    "Remix scene: handed over N instances"
REM  Read the log with:  powershell -File check-scene.ps1
REM ===========================================================================

setlocal
set "ROOT=%~dp0.."
set "LEGACY_CONFIG=D:\backups\Vibe-Reverse-Engineering\2026-12-03-consolidation\superseded-project-root"
REM Which build configuration to run. RelWithDebInfo is the default because it is
REM the one that produces usable stacks when Morrowind falls over, which it does.
REM Release differs only in inline expansion (/Ob2 against /Ob1) -- same /O2 --
REM so it is a frame-time experiment rather than a different build of the game.
REM Set by run-release.cmd; overridable directly.
if "%OPENMW_BUILD_CONFIG%"=="" set "OPENMW_BUILD_CONFIG=RelWithDebInfo"
set "EXE=%ROOT%\openmw\MSVC2022_64_Ninja\%OPENMW_BUILD_CONFIG%\openmw.exe"
if /i "%OPENMW_BUILD_CONFIG%"=="Release" set "EXE=D:\backups\Vibe-Reverse-Engineering\2026-12-03-consolidation\retired-playable-build\OpenMW-Release\openmw.exe"
set "OPENMW_REMIX=1"
set "OPENMW_REMIX_DLL=D:\backups\Vibe-Reverse-Engineering\2026-12-03-consolidation\retired-playable-build\Remix-original\d3d9.dll"

REM Keep Remix's log out of OpenMW's, because the two were destroying each other.
REM
REM Remix's dxvk::Logger writes every line twice: once to its own file, and once to std::cerr. OpenMW
REM redirects std::cerr into openmw.log and its own Log class writes to std::cout with no lock of any
REM kind (components/debug/debuglog.hpp). Two unsynchronised writers on one stream from several threads
REM does what you would expect -- lines lose their opening characters ("RTX] Integrate Indirect Mode"),
REM and lines vanish outright. Most of Remix's output was simply not surviving, which is how an NRC
REM failure with a perfectly clear error message looked like silence.
REM
REM Remix's own log is the one to read for anything runtime-side:
REM    rtx-remix\logs\remix-dxvk.log      (next to this script; DXVK_LOG_PATH moves it)
set "DXVK_LOG_NO_DOUBLE_PRINT_STDERR=1"
set "DXVK_LOG_LEVEL=info"

REM No crash-report dialogs.
REM
REM Remix builds with REMIX_SENTRY_ENABLED=1, so a crash leaves a marker and the next launch asks
REM whether to send the report -- util_sentry.cpp showCrashReportDialogIfNeeded, and
REM promptGpuCrashConsent for the immediate GPU-crash case. Granting permission does not stop the
REM asking; it only swaps the Yes/No box for an OK box. isAutomationMode() is the one thing that
REM skips both, and this variable is all it reads.
REM
REM Worth knowing rather than discovering later: automation mode also calls
REM sentry_user_consent_give(), so crash reports will upload to NVIDIA's endpoint silently instead of
REM being held back. That is the trade for having no dialogs, and there is no environment variable
REM that gives neither -- the compile-time REMIX_SENTRY_ENABLED is the only full off switch. Say so
REM and it can be turned into a proper option in the fork.
set "RTX_AUTOMATION_DISABLE_BLOCKING_DIALOG_BOXES=1"

REM Where Remix keeps its settings.
REM
REM All three of its config files are named as bare filenames and resolved against the process working
REM directory (RtxOptionLayer::resolveConfigPaths). Launched from an elevated shell that directory is
REM C:\Windows\System32, which is where rtx.conf and user.conf were actually being written -- findable
REM only by searching the whole volume, shared with every other Remix title on the machine, and
REM writable only because the game was running as administrator.
REM
REM So pin them here, next to this script. rtx.conf has an environment override; user.conf and
REM dxvk.conf do not, so the working directory has to be set as well.
set "DXVK_RTX_CONFIG_FILE=%LEGACY_CONFIG%\rtx.conf"

REM Where an NVIDIA Aftermath GPU crash dump goes, when dxvk.conf turns Aftermath on.
REM
REM Aftermath is what turns "the GPU hung and the driver reset" into a fault type, an offending address
REM and the shader that was running. Without it the runtime logs VK_ERROR_DEVICE_LOST and a Sentry event
REM marked "(no dump)", which says a GPU crash happened and nothing about why -- and every explanation
REM after that point is inference. The integration is compiled into the shipping d3d9.dll and
REM GFSDK_Aftermath_Lib.x64.dll already ships in _output, so this costs a config line, not a rebuild.
REM
REM Forward slashes and a trailing one deliberately: dxvk_instance.cpp appends a separator only when the
REM last character is not '/', so a path ending in a backslash would produce "dir\openmw_..." with no
REM separator inserted and land the dump one directory up under a mangled name.
REM
REM Alongside the WER LocalDumps target, so both kinds of evidence for one run sit together. The
REM distinction matters: a WER minidump means the CPU faulted and has a stack, an Aftermath dump means
REM the GPU did, and a hang that produces neither is a third thing again.
set "DXVK_AFTERMATH_DUMP_PATH=%~dp0..\patches\RTXremixOpenMW\crashdumps/"

REM Create it, because nothing else does and its absence is silent.
REM
REM Neither Aftermath's dump writer nor the GPU crash state recorder makes the directory. On
REM 2026-08-18 15:26 a fence-timeout TDR produced this, and no evidence at all:
REM   err:  Aftermath detected a crash, writing dump to: ...crashdumps/openmw_..._aftermath.nv-gpudmp
REM   warn: Aftermath was trying to write a GPU dump, but it failed
REM   warn: GPU crash state recorder failed to open: ...crashdumps/openmw_..._gpucrash_state.log
REM   info: Sentry GPU crash event id: ... (no dump)
REM The crash was detected, reported and uploaded with nothing attached, so the one artefact that
REM names the faulting address and the acceleration structure that owned it was never written.
REM
REM patches\ is gitignored machine-local scratch, so it gets wiped periodically and a one-off mkdir
REM does not survive. Doing it here means it exists for every launch regardless.
if not exist "%~dp0..\patches\RTXremixOpenMW\crashdumps" mkdir "%~dp0..\patches\RTXremixOpenMW\crashdumps"

REM Names every mesh above the given triangle count, with the world position of each of its instances.
REM
REM Answers what the primitive-ID guard cannot. That guard reports a mesh costing triangles * instances,
REM but not whether those instances are separate objects or the same object placed twice. Positions
REM metres apart are distinct props and the cost is legitimate; two at the same coordinates are a
REM duplicated reference paying twice for one visible thing.
REM
REM Off by default because it walks every surface and prints a line per instance. Uncomment for a run
REM when a specific asset's placement count is in question.
REM
REM Known broken as of 2026-08-14: with this set to 500000 and rtx.fork.log.heavyAssets = True, a full
REM exterior run produced zero [heavy] lines while the NEE overflow report 70 lines below it in
REM rtx_accel_manager.cpp found a 2,041,115-primitive entry on the same m_reorderedSurfaces and the same
REM entry->buildRanges. Both gates were satisfied -- the manifest logged heavyAssets=on and currentFrame
REM is getCurrentFrameId() so the 300-frame interval is sound. So the census itself is at fault, not the
REM configuration. Fix it before trusting its silence as evidence of anything.
REM set "DXVK_RTX_LOG_HEAVY_INSTANCES=500000"

REM --resources is passed explicitly below for exactly one reason: its default is also relative to the
REM working directory, so pinning the directory above must not be allowed to change where OpenMW looks
REM for its own assets.
set "RESDIR=%ROOT%\openmw\MSVC2022_64_Ninja\%OPENMW_BUILD_CONFIG%\resources"

REM Display path: CPU readback, not the shared-image handshake.
REM
REM The shared image needs a cross-API semaphore handshake, and that handshake fails
REM (glWaitSemaphoreEXT -> GL_INVALID_OPERATION; four theories disproved, see HANDOFF.md). Readback
REM goes GetRenderTargetData -> LockRect -> glTexSubImage2D instead: a GPU-to-CPU round trip that
REM costs real frame time -- ~33 MB a frame at 4K -- but is defined behaviour and depends on none of
REM the synchronisation. It is the way to see Remix's output today.
REM
REM Now overridable, because the import had a second and much sillier blocker: Remix reports its shared
REM output as VK_FORMAT_R16G16B16A16_SFLOAT (97) and glinterop.cpp had no mapping for it, so the image
REM could never be imported regardless of the semaphores. Set this to 0 to try the zero-copy path --
REM readback costs about 13 ms a frame of the ~36 ms budget, all of it pure overhead.
if "%OPENMW_REMIX_READBACK%"=="" set "OPENMW_REMIX_READBACK=1"

REM ===========================================================================
REM  BRIGHTNESS -- EDIT THE NUMBER ON THE LINE BELOW
REM
REM    2.2  full sRGB-shaped curve. Slightly hot indoors, washed out outside.
REM    2.0  try this
REM    1.8  and this
REM    1    off entirely, raw pass-through (same as run-nosrgb.cmd)
REM
REM  This is compensation for brightness lost somewhere past our framebuffer,
REM  not a colour-space conversion. The framebuffer contents measure correct
REM  WITHOUT it -- an external capture of them looks right at 1 and too bright
REM  at 2.2 -- so this writes deliberately wrong data to make the panel show
REM  the right picture. Whatever value looks correct is also the only
REM  measurement we have of how much is being lost, so it is worth noting.
REM
REM  The "if empty" test is deliberate: it lets run-nosrgb.cmd and the other
REM  wrappers set this before calling, without their value being overwritten.
REM ===========================================================================
REM Composite readback OFF. The runtime's terrain baker composites the layers on the GPU now.
REM
REM This is what the readback existed to work around, and the workaround had a real cost: a composite is one
REM texture stretched over a whole chunk, so near ground was limited by "composite map resolution" no matter
REM what, and reading it back to the CPU to hand over as an albedo was a lot of machinery besides.
REM
REM What replaced it: OpenMW now sends each terrain layer's coverage mask as a real texture, with the affine
REM that maps the submitted texcoord to the mask's own UV (remixapi_MaterialInfoOpaqueTerrainEXT), and
REM rtx.terrainBaker composites the layers into its cascade map. Cascades are camera-relative and get finer
REM towards the camera, so near ground is sharper than any single composite resolution could be.
REM
REM Readback ON, and it is complementary to the terrain baker rather than an alternative to it.
REM
REM Only chunks below Terrain/"composite map level" take the per-layer path the baker composites from -- 2
REM cells, since the setting is a power of two and is 1. That covers the ground you are standing on, which
REM is the part that has to blend. Chunks of 2 cells and up still go through OpenMW's own compositor, and
REM for those the readback is the right source: it is already every layer blended, so the baker resamples it
REM into the far cascades as a single opaque layer and the result is correct at that distance.
REM
REM Turning this off was tried and distant ground came back grey. There is a base-layer fallback for a
REM composited chunk with no readback (remixscene.cpp, CompositeMap::mBaseLayerPass) and it is populated
REM unconditionally, so grey is not explained yet -- do not switch this off again expecting hard edges, the
REM observed result was missing terrain.
if "%OPENMW_REMIX_TERRAIN_COMPOSITE%"=="" set "OPENMW_REMIX_TERRAIN_COMPOSITE=1"

REM Per-layer submission ON, which is also the code's own default. Was 0.
REM
REM Why it was off: the layers arrive with real coverage, but the coverage rides in the vertex alpha, and a
REM terrain chunk's vertex density is far below its blend map's. On a reduced-LOD multi-cell chunk that
REM samples a 130-square gradient at a handful of points, so neighbouring triangles come out fully covered
REM or not at all and the boundary is a hard crease along the shared edge.
REM
REM Why it is back on: that defect is worst on coarse, far chunks -- and composite softness is worst on
REM near ones, because a single baked texture stretched over a cell is 16 world units per texel against
REM vanilla's 2. The two failures do not overlap. Per-layer on fine near chunks, where vertex density is
REM highest, and composites at real distance, where softness cannot be seen, avoids both.
REM
REM That split is exactly what the composite block above says it was enabled for -- "with that level
REM raised... near chunks now take the per-layer path" -- but it was never actually configured: this stayed
REM at 0 and Terrain/"composite map level" stayed at -3, its minimum, which composites everything. The
REM result was the expensive corner of both options: no per-layer blending anywhere, so composites were
REM needed for the ground under your feet, at 1024 square each.
REM
REM The measurement that forced this back open: BC1 encoding those composites cost 435 ms inside a single
REM frame's scene submit, and composite encode accounted for 50-70% of every large submit in the run. With
REM composites confined to distance there are far fewer of them to encode.
REM
REM   set OPENMW_REMIX_TERRAIN_LAYERS=0    previous setting, composites everywhere
if "%OPENMW_REMIX_TERRAIN_LAYERS%"=="" set "OPENMW_REMIX_TERRAIN_LAYERS=1"

REM Frustum culling for the scene submission, and the margin it keeps around the view.
REM
REM Without it the traversal handed over every instance in the loaded world every frame -- about 12,000
REM outdoors against 860 indoors -- which cost CPU here and again on the GPU as instances the runtime had to
REM build and trace. With it, roughly half of them are rejected before any work is done on them.
REM
REM The margin is added to every object's bounding radius before the test, which is arithmetically the same
REM as pushing all four frustum planes outward by that distance. It is not slack for its own sake: a path
REM tracer legitimately needs geometry that is not directly visible, because it casts shadows into view and
REM appears in reflections, and a strict frustum test would take those with it. Everything behind the camera
REM still goes, which is where most of the saving is.
REM
REM 2048 is a quarter of a cell. Lower culls harder and buys frames; if shadows or reflections start losing
REM contributors at the edge of the screen, that is this being too tight.
REM   set OPENMW_REMIX_CULL_MARGIN=512    cull harder
REM   set OPENMW_REMIX_CULL_MARGIN=8192   near enough to no culling, as a control
REM   set OPENMW_REMIX_CULL=0             switch the test off entirely
if "%OPENMW_REMIX_CULL%"=="" set "OPENMW_REMIX_CULL=1"
if "%OPENMW_REMIX_CULL_MARGIN%"=="" set "OPENMW_REMIX_CULL_MARGIN=3072"

REM Sample the frame-cost breakdown every 120 frames rather than every 300. At 25 fps a 300-frame window
REM is twelve seconds of standing still before a single line appears, so a short visit to a room produced
REM no in-game telemetry at all and left the readback's share of the frame a matter of arithmetic.
REM
REM Drop this to 15 when chasing something that ends in a crash. At 120 the Remix VRAM and scene lines
REM sample about every four seconds, which is too coarse to tell a ramp from a step across a run that
REM only lasts a minute; 15 costs a longer log and nothing else. Back at 120 for normal use.
if "%OPENMW_REMIX_SCENE_LOG_FRAMES%"=="" set "OPENMW_REMIX_SCENE_LOG_FRAMES=120"
if "%OPENMW_REMIX_GAMMA%"=="" set "OPENMW_REMIX_GAMMA=1"

REM ---------------------------------------------------------------------------------------------------
REM Stall stack capture -- OFF. Leave it at 0 unless a stall appears that nothing else can name.
REM
REM Captures the frame thread's call stack whenever a frame overruns this many milliseconds and writes it
REM to openmw.log as "Remix stall stack". It named the AI cell scan, the door's terrain wait, NPC voice
REM loading and the settings menu batch. Off because it works by suspending the frame thread, which can
REM deadlock against any lock that thread is holding -- it hung a shutdown exactly that way before the
REM disarm was added, and a hang needs a force-kill.
REM
REM Turned off now that it has nothing left to find here. The two stutters still open are the Lua worker
REM wait (108-346 ms) and RemixScene::submit (88-168 ms), and both are below the useful threshold for this
REM -- they are now reported directly, with per-script and per-half attribution, by "Lua update held the
REM frame thread" and "worst submit since the last report". Its last two captures also truncated at two and
REM five frames inside MyGUI and a stream read, so raising the threshold would not have helped either.
REM
REM One earlier note here has been withdrawn: the 845 ms stall it was left on for was not a recursive
REM teardown of OSG nodes. That reading came from a stack truncated at 48 frames, where mid-teardown
REM symbols had been folded together by identical COMDAT folding. It was NPC voice loading, and an
REM antivirus exclusion for the Morrowind folder fixed it -- zero occurrences since.
REM
REM   set OPENMW_REMIX_STALL_STACK_MS=250   catch the smaller hitches too, at the cost of a busier log
REM   set OPENMW_REMIX_STALL_STACK_MS=750   only the multi-second freezes
REM   set OPENMW_REMIX_HANG_STACK_MS=4000  every thread's stack once a stall passes this (needs the above)
REM
REM Off for a clean baseline. The watcher polls cheaply every 100 ms, but a capture suspends the frame
REM thread and unwinds up to 192 frames, so each stall it reports also costs a hitch of its own. Worth it
REM while hunting something, pure noise while measuring.
set "OPENMW_REMIX_STALL_STACK_MS=0"

REM ---------------------------------------------------------------------------------------------------

REM Terrain composites upload BC1 with a full gamma-correct mip chain rather than RGBA8 single-mip.
REM Six times smaller including the mips, so "composite map resolution" can go back up rather than down.
REM Restricted to composites because the upload hash is a texture's public identity -- rtx.conf tags and
REM replacement packs are keyed on it -- and composites are the one class with no file behind them.
REM   set OPENMW_REMIX_COMPOSITE_COMPRESS=0    old RGBA8 single-mip upload, for an A/B
if "%OPENMW_REMIX_COMPOSITE_COMPRESS%"=="" set "OPENMW_REMIX_COMPOSITE_COMPRESS=1"

REM Admits instances to the triangle budget nearest-first instead of in traversal order, so a binding
REM budget drops the far field rather than an arbitrary sector. Inert while the budget does not bind,
REM which it currently never does -- every instrumented run ended with "0 instances turned away".
REM
REM Cleared of the two things it was suspected of. It did not hide geometry: that was envUInt clamping
REM the triangle budget to 20000, fixed on the engine side. And it did not cause the GPU hang: that was
REM BLAS lifetime in the runtime, and it reproduced identically with this at 0 and at 1.
REM
REM One real trade-off remains, and it belongs to the performance work rather than to stability. This
REM reorders submissions every frame as the camera moves, and AccelManager's merged-BLAS topology hash
REM covers the ordered per-geometry sequence -- a mismatch forces a full acceleration structure rebuild
REM instead of an update. Quadtree traversal order is spatially stable frame to frame; distance order is
REM not. So while chasing the per-frame full rebuild, 0 is the value that removes this as a variable.
if "%OPENMW_REMIX_BUDGET_NEAREST_FIRST%"=="" set "OPENMW_REMIX_BUDGET_NEAREST_FIRST=1"

REM Per-frame triangle ceiling before instances are turned away, tunable so values can be tried without
REM a rebuild. 56M was NOT a safe value historically: it was chosen against the 67,108,863 the runtime
REM logged, while the field that really constrained the count was the NEE cache's 24-bit prefix-sum ID at
REM 16,777,214. That changed on 2026-08-18 -- the runtime's primitive index and NEE prefix-sum ID are both
REM 27 bits now and derive from one constant, so the ceiling it logs is the real one: 134,217,726, which
REM 56M sits comfortably under. Measured peaks of 34.2M, 5.0M and 2.4M submitted, so this is still not the
REM binding constraint.
if "%OPENMW_REMIX_PRIMITIVE_BUDGET%"=="" set "OPENMW_REMIX_PRIMITIVE_BUDGET=56000000"

REM Menu closed at startup, deliberately: while it is open the host hands the pointer over and stops
REM feeding OpenMW input, and starting in that state means the game never gets either back.
REM   set OPENMW_REMIX_UI=2   to open it at startup anyway
if "%OPENMW_REMIX_UI%"=="" set "OPENMW_REMIX_UI=0"

REM Remix renders at OpenMW's window resolution. Forcing it lower makes the readback cheaper but
REM breaks the developer menu: the runtime draws the menu into the render target while ImGui measures
REM itself against OpenMW's window, and a mismatch scissors the menu's contents away. The engine warns
REM if you override it.
REM   set OPENMW_REMIX_WINDOW_SIZE=1920x1080   cheaper render, unusable menu

REM Bring-up switches:
REM   OPENMW_REMIX_EMISSIVE=0  turns off the flat emissive term on the shared debug material, leaving
REM                            geometry lit only by submitted lights and the sky. On by default while
REM                            lighting is still being brought up, because unlit and unsubmitted look
REM                            identical and only one of them is a bug. Same as "run.cmd lit".
REM   OPENMW_REMIX_TERRAIN=0   stops the scene traversal declaring itself an intersection visitor. That
REM                            declaration is what makes Terrain::QuadTreeWorld cooperate, and so what
REM                            makes terrain and paged statics -- every building -- reachable at all. It
REM                            is also the one change that can take exteriors down with it, because that
REM                            machinery is not built to be driven from outside the cull traversal. Set
REM                            this to 0 for exteriors that run but have no ground or architecture.
REM
REM Light tuning. These are host-side because Remix's own light options cannot reach these lights:
REM rtx.lightConversionSphereLightFixedRadius applies only to lights the runtime converts from legacy
REM D3D9, and this integration creates sphere lights directly through the API. Setting it in rtx.conf
REM has no effect here, which is exactly the sort of thing that wastes an afternoon.
REM
REM Both of the two below are now live in the developer menu as well, under Rendering -> Light
REM Translation -> "External (API) Light settings" -- these two variables just set the starting values.
REM Tune there while looking at the scene rather than restarting to try a number. Note the "Light Radius"
REM and "Intensity Factor" sliders directly above that block are the legacy-conversion pair and still do
REM nothing for this integration; the panel says so on screen.
REM   OPENMW_REMIX_LIGHT_RADIUS  emitter radius in OpenMW units. Default 0.6435, matching Morrowind
REM                            Remix's 0.45 * sceneScale 1.43. Larger emitters are volumes, so one
REM                            placed against a wall has part of itself on the far side and leaks light
REM                            into the next room.
REM   OPENMW_REMIX_LIGHT_POWER   radiance * radius^2, so brightness stays put when the radius changes.
REM                            Raise it for brighter lights, not the radius.
REM   OPENMW_REMIX_GAMMA        display compensation exponent, default 2.2. Set 1 to turn it off.
REM                            This raises the composite output through a power curve to make up for
REM                            brightness lost somewhere past our framebuffer. It is COMPENSATION, not a
REM                            fix: the framebuffer contents measure correct without it, and an external
REM                            capture of the framebuffer looks right without it and too bright with it.
REM                            2.2 came out slightly hot indoors and washed out in exteriors, so tune it
REM                            down -- 2.0, then 1.8 -- and the value that looks right is also the only
REM                            measurement we have of how much is being lost. Use run-nosrgb.cmd for
REM                            the off comparison.
REM   OPENMW_REMIX_TESTPATTERN   replaces Remix's image with a value the shader chose: 1 = white 1.0,
REM                            2 = grey 0.5, 3 = a five-step wedge. Use the `white`, `grey` and `wedge`
REM                            arguments below. This exists because no reference image in this project
REM                            has turned out to record what is actually on screen -- OpenMW's own
REM                            screenshot samples one render stage before the composite and captures the
REM                            raster frame, and Game Bar applies its own tone map on an HDR desktop.
REM                            Comparing our white against a white desktop window needs neither.
REM   OPENMW_REMIX_PROBE_QUAD=1  re-enables the camera-relative magenta bisect quad. Off by default: it
REM                            proved the mesh/material/instance path and the camera were correct,
REM                            which localised the invisible-geometry fault to the material's alpha
REM                            test, and it is a strong enough emitter to tint the whole scene.
REM Straight to OpenMW's main menu, so a save can be loaded. It used to skip to a new game, which was
REM the right default only while there was no save worth loading and the interface was not yet
REM rendering. Both of those have changed.
REM
REM --skip-menu=0 is passed rather than simply omitted, because openmw.cfg carries skip-menu=1 from the
REM launcher's "skip menu" checkbox. Dropping the argument therefore changed nothing: the config still
REM skipped the menu and dropped straight into a default character alone in the Ashlands. The command
REM line overrides the config, so the value has to be stated, not left out.
set "OPENMW_REMIX_TESTSCENE="
set "ARGS=--skip-menu=0"
set "SCENE=world (OpenMW's own geometry), starting at the main menu"
set "DIAG=self-lit fallback material ON"

REM One condition per line, no parenthesised blocks: batch expands variables when it parses a whole
REM block, which makes set-then-read inside one quietly unreliable.
if /I "%~1"=="testscene" set "OPENMW_REMIX_TESTSCENE=1"
if /I "%~1"=="testscene" set "ARGS="
if /I "%~1"=="testscene" set "SCENE=built-in test scene"

if /I "%~1"=="newgame" set "ARGS=--skip-menu=1 --new-game=1"
if /I "%~1"=="newgame" set "SCENE=world, skipping the menu into a fresh default character"

if /I "%~1"=="lit" set "OPENMW_REMIX_EMISSIVE=0"
if /I "%~1"=="lit" set "DIAG=lights and sky only, no emissive fallback"

REM Absolute-value display tests. These need a loaded save, not the main menu: the composite only runs
REM once Remix has raytraced something, and Remix only raytraces once there is a valid camera.
if /I "%~1"=="white" set "OPENMW_REMIX_TESTPATTERN=1"
if /I "%~1"=="white" set "DIAG=test pattern: full-screen white 1.0 (compare against a white desktop window)"
if /I "%~1"=="grey" set "OPENMW_REMIX_TESTPATTERN=2"
if /I "%~1"=="grey" set "DIAG=test pattern: full-screen mid grey 0.5"
if /I "%~1"=="wedge" set "OPENMW_REMIX_TESTPATTERN=3"
if /I "%~1"=="wedge" set "DIAG=test pattern: five-step wedge, black to white, left to right"

REM Indices from src/dxvk/shaders/rtx/utility/debug_view_indices.h.
if /I "%~1"=="geohash" set "DXVK_RTX_DEBUG_VIEW_INDEX=277"
if /I "%~1"=="geohash" set "DIAG=debug view: geometry hash (277)"
if /I "%~1"=="depth" set "DXVK_RTX_DEBUG_VIEW_INDEX=271"
if /I "%~1"=="depth" set "DIAG=debug view: primary depth (271)"
if /I "%~1"=="albedo" set "DXVK_RTX_DEBUG_VIEW_INDEX=23"
if /I "%~1"=="albedo" set "DIAG=debug view: albedo (23)"

if not exist "%EXE%" echo Error: %EXE% not found -- run build-openmw.cmd %OPENMW_BUILD_CONFIG% & exit /b 1

REM Staleness guard. Two build configurations exist and nothing inside the game says which one is running,
REM so a test can silently exercise an executable older than the change being tested. Warns rather than
REM blocks, because running a stale build deliberately is sometimes exactly what an A/B needs.
REM
REM Kept in a .ps1 rather than inline: the first attempt embedded PowerShell in a for /f command string,
REM where pipes need escaping and the line continuations get re-parsed, and it silently swallowed the rest
REM of this file including the launch. A script file has none of that ambiguity, and any failure inside it
REM prints nothing rather than stopping the game from starting.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check-build-fresh.ps1" "%EXE%" "%OPENMW_BUILD_CONFIG%" 2>nul
if not exist "%OPENMW_REMIX_DLL%" echo Error: Remix runtime not found -- run build-remix.cmd release _Comp64Release & exit /b 1

echo Remix path tracing, readback display
echo   build       : %OPENMW_BUILD_CONFIG%
echo   scene       : %SCENE%
echo   diagnostics : %DIAG%
echo   brightness  : gamma %OPENMW_REMIX_GAMMA%   (compensation; edit near the top of run.cmd)
echo   openmw args : %ARGS%
echo   menu        : closed at startup (Alt+X)
echo   resolution  : %OPENMW_REMIX_WINDOW_SIZE%   (empty means OpenMW's window size)
echo   runtime     : %OPENMW_REMIX_DLL%
echo   settings    : %LEGACY_CONFIG%\rtx.conf and user.conf
echo   logs        : openmw.log (engine) and %LEGACY_CONFIG%\rtx-remix\logs\remix-dxvk.log (runtime)
echo.
echo A cold shader cache skips raytracing while shaders compile. Give it time before drawing
echo conclusions from a black or rasterised frame.
echo.

REM Working directory pinned here so Remix's user.conf and dxvk.conf, which have no environment
REM override, land next to this script instead of in System32. --resources is passed because its
REM default is relative to this same directory.
cd /d "%LEGACY_CONFIG%" || exit /b 1
REM OPENMW_LAUNCH_PREFIX lets a wrapper put a debugger in front of the exe without duplicating any of the
REM environment above. Empty in normal use, so this line is unchanged for every existing run script.
%OPENMW_LAUNCH_PREFIX% "%EXE%" %ARGS% --resources "%RESDIR%"
