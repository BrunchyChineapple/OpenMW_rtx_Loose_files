@echo off
REM Double-clickable wrapper for "run.cmd white".
REM
REM Replaces Remix's image with a flat 1.0 white so the screen can be compared against a value rather
REM than against another image. Every reference image this project has used turned out to record
REM something other than the screen: OpenMW's own screenshot samples one render stage before the
REM composite and captures the raster frame, and Game Bar applies its own tone map on an HDR desktop.
REM
REM Load a save. The composite only runs once Remix has raytraced something, and Remix only raytraces
REM once it has a valid camera, so the main menu shows nothing either way.
REM
REM Then open the inventory or journal and compare our white against the white in OpenMW's own
REM interface. MyGUI draws at POST_RENDER 5 and this composite at POST_RENDER 1, so the UI is painted
REM by the ordinary raster path into the same framebuffer, in the same frame, through the same present.
REM That makes it a control with no capture tool in the way.
call "%~dp0run-legacy.cmd" white
