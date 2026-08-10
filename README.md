# OpenMW RTX — loose files

Configuration, replacement layers and tooling for running **OpenMW** under **RTX Remix** with full path
tracing. This repository holds only the text: no meshes, no textures, no captures.

The two programs live elsewhere:

- engine — [BrunchyChineapple/openmwrtx](https://github.com/BrunchyChineapple/openmwrtx), branch
  `feature/remix-api-backend`
- runtime — [BrunchyChineapple/dxvk-remix-remixplus_OpenMW](https://github.com/BrunchyChineapple/dxvk-remix-remixplus_OpenMW),
  branch `feature/openmw-numos3sync`

## What is here

| Path | What it is | Where it goes |
|---|---|---|
| `OpenMWRTX/` | USD replacement layers authored for this project | your Remix mod directory, e.g. `rtx-remix/mods/<YourMod>/` |
| `RTXremixOpenMW/` | `rtx.conf`, `dxvk.conf`, `user.conf` and the launcher scripts | the directory you launch from |
| `tools/scatter/` | generators, verifiers and diagnostics, plus `grasshashes.json` | anywhere; run them in place |

### The replacement layers

`openmw_grass.usda` replaces Morrowind's groundcover with grass from an RTX scatter kit — 45 replacements
covering about 2.6 million placements across Bitter Coast, the Ascadian Isles, Azura's Coast, the Grazelands,
West Gash, the Ashlands, Solstheim, two Tamriel Rebuilt regions and Skyrim: Home of the Nords.

`openmw_perf_overrides.usda` switches off two pieces of geometry whose cost is out of all proportion to what
they add: four AI-generated cattail placements at 1,914,749 triangles each, and a Bald Cypress replacement's
clover and hair-moss children at 2,282,108 and 2,100,976 triangles. Together, 12,042,080 triangles.

`mod.usda` is the layer index. **Read this before using it:** its `subLayers` list also names
`mge_scatter_baked.usda` and `morrowind_pack.usda`, which are not redistributed here because they are derived
from third-party asset packs. Either supply your own copies or delete those two lines. USD will warn about a
missing sublayer and carry on, so a partial set still loads.

## Getting the grass working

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

## Launchers

```
run.cmd                  RelWithDebInfo, composited      the debugging default
run-release.cmd          Release, composited             frame-time comparison
run-present.cmd          RelWithDebInfo, Remix presents  diagnosing the shipping path
run-release-present.cmd  Release, Remix presents         what an end user gets
```

Remix presenting to the screen itself is the only arrangement in which **DLSS Frame Generation** reaches the
display, and that is structural rather than a setting: interpolated frames are produced during Remix's present
and exist only inside its swapchain, so a host that displays the path tracer's output discards them. All the
launchers forward their arguments, so `run-release-present.cmd newgame` works.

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
