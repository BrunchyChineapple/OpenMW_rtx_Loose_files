@echo off
REM Launches exactly as run-present.cmd does, with the D3D9 identity emulation switched off.
REM
REM With OPENMW_REMIX_PACK_MATCH=0 the engine stops reproducing Remix's D3D9 hashes -- both the mesh
REM identity (geometry hash XOR albedo hash) and the texture identity (XXH3 over mip 0 alone). Nothing
REM authored against a Morrowind capture can bind, so the OpenMWRTX pack contributes nothing.
REM
REM Everything else is untouched: Remix still renders, rtx.enableReplacementAssets stays on, replacement
REM assets still load, and the mod layer is still consulted. Only the identity a surface is offered under
REM changes.
REM
REM This is the A/B control. Run the same cell through run-present.cmd and through this, and compare:
REM   openmw.log        textures resident N MiB (peak M MiB)
REM   openmw.log        N triangles submitted of 56000000 budgeted
REM   remix-dxvk.log    total primitive count (N)
REM   Toolkit           VRAM on a capture taken in each mode
REM
REM openmw.log records which mode a session ran in, so two captures stay comparable. Look for:
REM   "Remix scene: identities use ..."
REM
REM It is also the mode a converted pack must bind in -- see
REM patches\RTXremixOpenMW\HANDOFF-MOD-CONVERSION.md.

set "OPENMW_REMIX_PACK_MATCH=0"
call "%~dp0run-present-legacy.cmd" %*
