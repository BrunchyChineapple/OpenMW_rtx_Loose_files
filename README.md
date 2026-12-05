# OpenMW RTX — loose files

OpenMW RTX is a standalone Windows x64 build of OpenMW with the RTX Remix renderer. Use your own
copy of **Morrowind** and choose your own mods. The installer creates a separate launcher and profile
for OpenMW RTX, so it can run alongside an existing OpenMW installation.

## Install the Windows preview

Use Windows x64 with an RTX-capable NVIDIA GPU and the
[Microsoft Visual C++ v14 x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
The preview was built from fresh Windows checkouts and tested through a base-game start in Seyda
Neen on Windows 11 with an RTX 4090. The test used a separate profile and Remix presentation.
The current preview was also tested with the Bethesda opening, the Morrowind title video, the
main menu, the New Game intro, and Remiros’ groundcover near Pelagiad.
The loading screen artwork was verified when exiting Arrille’s Tradehouse in Seyda Neen.
This preview was tested through repeated transitions in Seyda Neen and Pelagiad, including reuse of the previous RTX pipeline cache.
The skinned-normal runtime was tested on the Steam build with an existing save, NPC animation, and the Seyda Neen and Pelagiad transitions.
The DLSS-NR tonemapping shaders also passed a direct GPU test.
The procedural particle fix passed a direct GPU test and a live OpenMW save-and-weather smoke test.
Material texture transforms passed the runtime unit tests and a live Seyda Neen comparison with scrolling, static, and rotated materials beside the existing water.

1. Download and extract [`openmw-rtx-setup-win-x64.zip`](https://github.com/BrunchyChineapple/OpenMW_rtx_Loose_files/releases/download/standalone-preview-2026-12-05.8/openmw-rtx-setup-win-x64.zip).
2. Run **Install OpenMW RTX.cmd** and select your installed Morrowind folder or its `Data Files` directory.
   Setup checks for `Morrowind.esm` and `Morrowind.bsa`, then downloads and verifies the engine, Remix
   runtime, and animated water texture pinned in the release manifest.
3. Choose whether to create a desktop shortcut, download the optional grass pack, or enable
   experimental OpenPBR shading. Each defaults to **No**. Run setup again to opt in later.
4. Open **OpenMW RTX Launcher** on your desktop or in `%LOCALAPPDATA%\Programs\OpenMW-RTX` to set
   up mods and play. **OpenMW RTX.cmd** in the installation folder starts the game directly.

When running setup from PowerShell, pass `-WithDesktopShortcut` to create the desktop shortcut
or `-WithOpenPBR` to enable experimental OpenPBR shading. Setup preserves your current OpenPBR
settings unless you opt in. To disable the opaque preview after opting in, set
`rtx.opaqueMaterial.enableOpenPbrOpaqueBase` and `rtx.opaqueMaterial.enableOpenPbrLayeredDiffuse`
to `False` in `Profile\rtx.conf`.
For offline setup, download the [complete bundle](https://github.com/BrunchyChineapple/OpenMW_rtx_Loose_files/releases/download/standalone-preview-2026-12-05.8/openmw-rtx-setup-offline-win-x64.zip). Extract the entire ZIP to one folder and run the same installer. Setup verifies the bundled archives.

The new profile enables only `Morrowind.esm`. It keeps OpenMW settings, saves, and screenshots in
`Profile`, and Remix settings and mods in `Profile\rtx.conf` and `Profile\rtx-remix\mods`.
Both entry points use that profile, including when you select **Play** from the RTX launcher.
Updates keep the existing RTX profile and saves. Terrain compositing defaults to on for this
profile, which blends landscape textures before they are submitted to Remix.
weather, including the difference between Clear and Foggy. The defaults use neutral sunlight,
a 0.82-degree solar disk, and a finer volumetric fog grid. Setup updates matching presets from the previous
preview and preserves customized presets. It generates Masser and Secunda's surface maps in
`Profile\rtx-remix\nightsky` from your copy of `Morrowind.bsa`.

Add your chosen OpenMW mods with `data=` and `content=` entries in `Profile\openmw.cfg`. Enable
groundcover plugins with `groundcover=` where the mod's instructions call for it. Vanilla Morrowind
replacers and OpenMW mods can be used through their usual data paths; how a particular PBR material
looks depends on what the renderer supports. Remix USD replacements are an additional option.
[OpenMW's guide to data paths and profiles](https://openmw.readthedocs.io/en/stable/reference/modding/paths.html)

### Experimental OpenPBR

The preview includes opaque material controls, coat and fuzz, thin-film iridescence, and
clear, rough, and scattering transmission. The same build includes GPU point-instancer
updates and retained scene lights for OpenMW. MaterialX loading supports authored constants
and selected direct image inputs. See the renderer's [OpenPBR authoring guide](https://github.com/BrunchyChineapple/dxvk-remix-remixplus_OpenMW/blob/1f3cdb51eec4aa1de30abfce674e3ecfe7e293b8/documentation/OpenPbrOpaqueBase.md)
for supported inputs and renderer limits.

### Uninstall

Run **Uninstall OpenMW RTX.cmd** from the same folder as the RTX launcher. It removes the standalone
engine, runtime, and shortcuts created by setup. It keeps your `Profile`, including saves, settings,
and mods. Reinstall in the same folder to use that profile again.

To remove the profile as well, close OpenMW RTX, open PowerShell in the installation directory, and run
`.\Uninstall-OpenMW-RTX.ps1 -InstallRoot (Get-Location).Path -RemoveProfile`. Setup also includes
this PowerShell script if you want to provide the installation path explicitly.

## Build from source

Use the snapshots below for this preview. The commit pins keep the source fixed when the branches advance.

| Component | Branch | Tested source |
|---|---|---|
| OpenMW engine | [`codex/standalone-water-2026-12-04`](https://github.com/BrunchyChineapple/openmwrtx/tree/codex/standalone-water-2026-12-04) | [`15600fe5a739`](https://github.com/BrunchyChineapple/openmwrtx/tree/15600fe5a73953e35c64ae3f381e5444ca7eb2c1) |
| Remix runtime | [`codex/standalone-grass-2026-12-04`](https://github.com/BrunchyChineapple/dxvk-remix-remixplus_OpenMW/tree/codex/standalone-grass-2026-12-04) | [`1f3cdb51eec4`](https://github.com/BrunchyChineapple/dxvk-remix-remixplus_OpenMW/tree/1f3cdb51eec4aa1de30abfce674e3ecfe7e293b8) |

Use a fresh directory whose path contains no spaces for the source builds. Install Visual Studio 2022
with Desktop development with C++, the Windows SDK, Git for Windows, 7-Zip, CMake, Ninja, Meson, and
the Vulkan SDK. Add Git Bash, 7-Zip and `vswhere.exe` to PATH for the OpenMW dependency script.
The engine uses the pinned vcpkg and Qt packages from OpenMW's dependency bootstrap. The Remix
script sets up MSVC and downloads its pinned Packman dependencies.

Run the following in PowerShell from your new build directory.

```powershell
$workspace = (Get-Location).Path
git clone https://github.com/BrunchyChineapple/OpenMW_rtx_Loose_files.git Setup
git clone --branch codex/standalone-water-2026-12-04 https://github.com/BrunchyChineapple/openmwrtx.git OpenMW
git -C OpenMW switch --detach 15600fe5a73953e35c64ae3f381e5444ca7eb2c1
git clone --branch codex/standalone-grass-2026-12-04 --recurse-submodules https://github.com/BrunchyChineapple/dxvk-remix-remixplus_OpenMW.git Remix
git -C Remix switch --detach 1f3cdb51eec4aa1de30abfce674e3ecfe7e293b8
git -C Remix submodule update --init --recursive

$env:Path = 'C:\Program Files\7-Zip;C:\Program Files\Git\bin;C:\Program Files (x86)\Microsoft Visual Studio\Installer;' + $env:Path
Push-Location OpenMW
bash CI/before_script.msvc.sh -v 2022 -p Win64 -N -c Release -V
Set-Location MSVC2022_64_Ninja
. .\ActivateMSVC.ps1
cmake --build . --config RelWithDebInfo --parallel 12
cmake --install . --config RelWithDebInfo --prefix "$workspace/Engine-stage"
Pop-Location

Push-Location Remix
$env:PM_PACKAGES_ROOT = "$workspace/packman-cache"
.\scripts\build.ps1 -Flavor release -Jobs 4 -MesonArgs '-Denable_d3d11=true','-Denable_dxgi=true'
Pop-Location
```

Enable both Remix options shown above. The unified runtime exports D3D11 and DXGI entry points from
`d3d9.dll`, so the default options on this snapshot leave those symbols unresolved at link time.

The engine payload is `Engine-stage` and the Remix payload is `Remix\_output`. Keep the full Remix
payload together so the engine can load the runtime DLL and its dependencies. The
[`New-ReleaseBundle.ps1`](installer/New-ReleaseBundle.ps1) script produces both ZIPs and the installer ZIP.
For a local test, use the generated `release-offline.json` and a separate installation directory.

```powershell
& "$workspace/Setup/installer/New-ReleaseBundle.ps1" `
  -EngineDirectory "$workspace/Engine-stage" -EngineSource "$workspace/OpenMW" `
  -RemixDirectory "$workspace/Remix/_output" -RemixSource "$workspace/Remix" `
  -EngineCommit 15600fe5a73953e35c64ae3f381e5444ca7eb2c1 `
  -RemixCommit 1f3cdb51eec4aa1de30abfce674e3ecfe7e293b8 `
  -LegacyDisplayApi -Tag local-preview -OutputDirectory "$workspace/Release-files"
& "$workspace/Setup/installer/Install-OpenMW-RTX.ps1" `
  -Morrowind 'C:\Games\Morrowind' -InstallRoot "$workspace/Installed-RTX-Test" `
  -ManifestPath "$workspace/Release-files/release-offline.json"
```

## What is here

| Path | What it is | Where it goes |
|---|---|---|
| `OpenMWRTX/` | USD replacement layers authored for this project | your Remix mod directory, e.g. `rtx-remix/mods/<YourMod>/` |
| `RTXremixOpenMW/` | `rtx.conf`, `dxvk.conf`, `user.conf` and the launcher scripts | the directory you launch from |
| `tools/scatter/` | generators, verifiers and diagnostics, plus `grasshashes.json` | anywhere; run them in place |

### The replacement layers

`openmw_grass.usda` replaces Morrowind's groundcover with grass from an RTX scatter kit — 45 replacements
covering about 2.6 million placements across Bitter Coast, the Ascadian Isles, Azura's Coast, the Grazelands,
West Gash, the Ashlands, Solstheim, parts of Tamriel Rebuilt and Skyrim: Home of the Nords.

`openmw_perf_overrides.usda` switches off two pieces of geometry whose cost is out of all proportion to what
they add: four AI-generated cattail placements at 1,914,749 triangles each, and a Bald Cypress replacement's
clover and hair-moss children at 2,282,108 and 2,100,976 triangles. Together, 12,042,080 triangles.

`mod.usda` is the layer index. **Read this before using it:** its `subLayers` list also names
`mge_scatter_baked.usda` and `morrowind_pack.usda`, which are not redistributed here because they are derived
from third-party asset packs. Either supply your own copies or delete those two lines. USD will warn about a
missing sublayer and carry on, so a partial set still loads.

## Water

Setup installs E-Man's animated normal map in `Profile\rtx-remix\water`. The Remix water material
applies it to OpenMW's water geometry with the base game data. E-Man's texture is included with
permission.

## Optional grass

Choose **Yes** at the end of setup to install the pack, or add `-WithGrass` when running
`Install-OpenMW-RTX.ps1` from PowerShell. The layer goes in
`Profile\rtx-remix\mods\OpenMWGrass\mod.usda`. Setup updates the stock pack from earlier previews
and keeps customized grass layers.
You can also [download the pack separately](https://github.com/BrunchyChineapple/OpenMW_rtx_Loose_files/releases/download/standalone-preview-2026-12-04.7/openmw-rtx-grass-addon.zip)
and extract it to `Profile\rtx-remix\mods`. The ZIP contains this project's placement layer and mesh
hashes, plus E-Man's ten grass prototypes and their dependencies, included with permission.

In `Profile\settings.cfg`, set `enabled = true` under `[Groundcover]`. Choose your own
`groundcover=` plugins in `Profile\openmw.cfg`. Existing replacements apply when the mesh hashes match.
Regenerate the layer for different meshes.
Players who already have the compatible asset pack can also use the setup ZIP's
`Enable-OpenMWRTXGrass.ps1` helper with their existing `-AssetPack` path.

### Which groundcover mods match?

The shipped layer matches meshes used by [Remiros' Groundcover](https://www.nexusmods.com/morrowind/mods/46733)
and the optional grass plugin included with [Skyrim: Home of the Nords](https://www.nexusmods.com/morrowind/mods/44921).
Choose the regions you play and install those mods with their usual dependencies. For a quick
Vvardenfell test, enable `groundcover=Rem_BC.esp` and visit Seyda Neen.

| Groundcover pack | Area | Plugin with matching meshes |
|---|---|---|
| Remiros' Groundcover | Azura's Coast | `Rem_AC.esp` or `Rem_AC_TR.esp` |
| Remiros' Groundcover | Ascadian Isles | `Rem_AI.esp` or `Rem_AI_TR.esp` |
| Remiros' Groundcover | Ashlands | `Rem_AL.esp` or `Rem_AL_TR.esp` |
| Remiros' Groundcover | Bitter Coast | `Rem_BC.esp` or `Rem_BC_TR.esp` |
| Remiros' Groundcover | Grazelands | `Rem_GL.esp` or `Rem_GL_TR.esp` |
| Remiros' Groundcover | West Gash | `Rem_WG.esp` or `Rem_WG_TR.esp` |
| Remiros' Groundcover | Solstheim | `Rem_Solstheim.esp` |
| Remiros' Groundcover | Aanthirin (Tamriel Rebuilt) | `Rem_AT_TR.esp` |
| Remiros' Groundcover | Roth Roryn (Tamriel Rebuilt) | `Rem_RR_TR.esp` |
| Remiros' Groundcover | Velothi Mountains (Tamriel Rebuilt) | `Rem_VM_TR.esp` |
| Skyrim: Home of the Nords | Skyrim mainland | `Sky_Main_Grass.esp` |

Where a row lists two variants, pick one for that region. The regular and `_TR` variants share
cells, so enabling both can duplicate placements. Add the grass plugins as `groundcover=`
entries in your RTX profile. `Rem_BC.esp` was tested in-game near Seyda Neen. The other entries
were checked by matching the models used by the plugins against the shipped replacement layer's
mesh manifest. A different version or a replacer that changes the grass meshes can need a
regenerated layer.

### Regenerate the grass layer

Replacements bind to the **mesh hash** the engine computes for each groundcover model, so the layer only works
if your hashes match. They will if you use the same grass mods; otherwise regenerate.

The engine logs each model's hash the first time it submits it, and `openmw.log` is rewritten every launch, so
coverage is accumulated rather than captured in one go:

```
python tools/scatter/grassharvest.py --apply     # merge this run's log into grasshashes.json
usdpy.cmd tools/scatter/grasslayer.py --apply    # regenerate openmw_grass.usda from the manifest
usdpy.cmd tools/scatter/grassextent.py           # verify: planted, upright, covering, sharing one prototype
usdpy.cmd tools/scatter/grassresolve.py          # verify: every asset reference resolves
```

`grasslayer.py` measures the scatter assets through USD every time it runs and derives scale, instance counts
and placement from that plus the harvested figures. Nothing is hand-typed, so adding a region means walking
through it and running the two commands again.

Two numbers in there were measured rather than chosen, and both matter if you adapt this:

- **The ground plane is local z −23.00.** Taken from the groundcover plugins: a placement's Z against the LAND
  height beneath it gives the pivot's height above ground, median 23.00 across 600–1800 samples per model. The
  blade's own minimum z is *not* the ground and is wrong by up to 12.9 units on some models.
- **One `PointInstancer` per patch, never sibling `Xform`s.** The runtime keys cached geometry on the prim
  path, so N sibling references to one asset become N geometries, N acceleration structures and N opacity
  micromap arrays. That alone kept an OMM request near a gigabyte, and an OMM budget of zero makes every grass
  blade cost a full transparency hit on every ray.

## Older development launchers

```
run.cmd                  RelWithDebInfo, composited      the debugging default
run-release.cmd          Release, composited             frame-time comparison
run-present.cmd          RelWithDebInfo, Remix presents  diagnosing the shipping path
run-release-present.cmd  Release, Remix presents         what an end user gets
```

Remix presenting to the screen itself is the only arrangement in which **DLSS Frame Generation** reaches the
display: interpolated frames are produced during Remix's present and exist inside its swapchain. The
standalone launcher uses Remix presentation and supplies the isolated profile paths at startup.

## Diagnostics

Off by default, because both cost frame time. Re-arm only when hunting something.

- `rtx.enableGpuCrashState` in `rtx.conf` records per-frame acceleration-structure state beside any crash dump.
  `tools/scatter/crashmatch.py` then attributes a GPU page-fault address to the structure or buffer that owned
  it; `tools/scatter/aftermath_decode.py` decodes the dump itself using the SDK the runtime already ships.
- `OPENMW_REMIX_STALL_STACK_MS` in `run.cmd` captures the frame thread's stack on any long frame, and
  `OPENMW_REMIX_HANG_STACK_MS` adds every other thread's stack once a stall becomes a hang.

## Caveats

The tools were written for one machine and still hardcode absolute paths to the repositories, the Morrowind
install and the scatter kit. Home directories have been made portable; the rest you will have to point at your
own layout. They are working instruments rather than a finished product, and several are one-off investigations
kept because their measurements are recorded in their own comments.
