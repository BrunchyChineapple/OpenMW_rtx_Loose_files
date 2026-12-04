"""Write the performance override layer, and measure what it removes.

Two deactivations, both found by measurement rather than taste, and both credited to the analysis in
BrunchyChineapple/Morrowind-RTX-Remix-source#2 (closed, because the engine half it needed was closed):

  * Four painted-scatter cattail groups. cattail_plant_3d_model.usd is 1,914,749 triangles over 38 meshes at
    126.5 MiB -- AI-generated geometry, "tripo" in every mesh name -- and the painted scatter places it four
    times in cell 2,9. Nothing about a cattail justifies two million triangles.
  * The Bald Cypress Clovers and BarkMossHair children. Ground clover and hair-card moss on a tree read as
    detail at arm's length and as cost everywhere else.

Deactivates the wrapper Xform that owns each cattail instancer, not the USD prototype underneath it. A
deactivated prototype leaves the PointInstancer pointing at an invalid target, which Remix logs as an error per
instancer and then skips; deactivating the wrapper removes the whole group cleanly and quietly.

The layer has to sublayer ahead of mge_scatter_baked.usda and morrowind_pack.usda, since those carry the
opinions being overridden and earlier sublayers win.

Run under usdpy.cmd. Pass --apply to write; the default measures and prints only.
"""

import argparse
import datetime
import shutil
from pathlib import Path

from pxr import Usd, UsdGeom

PROJECT = Path(r"C:\rtxgames\OpenMWRTX")
MOD = PROJECT / "mod.usda"
LAYER_NAME = "openmw_perf_overrides.usda"

CATTAILS = [
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_1F22A433",
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_2A05C615",
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_782FA153",
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_F6EC0973",
]

CYPRESS = "/RootNode/meshes/mesh_C4C05D2CF01AB815/BaldCypress_0"
CYPRESS_CHILDREN = ["Clovers", "BarkMossHair"]

# Mesh replacements that swap a vanilla mesh for a ~1.9 M triangle Tripo-generated cattail.
#
# Found on 2026-08-14 in the runtime's loaded-asset report, all five declared in morrowind_pack.usda. None
# appeared among the top eight primitive-ID contributors in a measured Seyda Neen / Pelagiad exterior, and at
# 1.9 M triangles a single instance would have ranked sixth -- so they are loaded and not drawn there, about
# 9.6 M triangles of memory for nothing.
MESH_REPLACEMENTS = [
    "/RootNode/meshes/mesh_F83F6B315785EA88",
    "/RootNode/meshes/mesh_20AB7D8EB7867CC0",
    "/RootNode/meshes/mesh_9F4725A097996455",
    "/RootNode/meshes/mesh_593E68001A24B202",
    "/RootNode/meshes/mesh_702E9CAE52A7F8F0",
]

LAYER = """#usda 1.0
(
    customLayerData = {{
        string lightspeed_game_name = "RTX Remix (OpenMW)"
        string lightspeed_layer_type = "replacement"
    }}
    timeCodesPerSecond = 24
    upAxis = "Z"
)

# Performance overrides: geometry whose cost is out of all proportion to what it contributes.
#
# Written by perflayer.py on {stamp}. Every figure below is measured from the composed stage, not
# estimated. Found by the analysis in BrunchyChineapple/Morrowind-RTX-Remix-source#2, which is closed because
# the terrain-anchor engine change it depended on was closed; these two findings stand on their own.
#
# Must sublayer ahead of mge_scatter_baked.usda and morrowind_pack.usda, which carry the opinions being
# overridden. Earlier sublayers win.

over "RootNode"
{{
    over "ScatterBrush"
    {{
        over "MgeBaked"
        {{
{cattails}        }}
    }}

    over "meshes"
    {{
        # Bald Cypress: {cypressTris} triangles of clover and hair-card moss.
        over "mesh_C4C05D2CF01AB815"
        {{
            over "BaldCypress_0"
            {{
{cypress}            }}
        }}

        # Tripo cattail mesh replacements: {replacementTris} triangles across {replacementCount} assets, none
        # of them placed in the measured exteriors. Declining the replacement draws the vanilla mesh instead.
{replacements}    }}
}}
"""

CATTAIL_BLOCK = """            # {tris} triangles, {meshes} meshes
            over "{name}" (
                active = false
            )
            {{
            }}
"""

# Mesh replacements, deactivated whole so the original Morrowind mesh is drawn instead.
#
# Distinct from the painted-scatter cattails above, which was the confusion that cost time on 2026-08-14. The
# scatter groups sit under RootNode/ScatterBrush and are already deactivated; these five sit under
# RootNode/meshes keyed by the ORIGINAL mesh hash they replace, are declared in morrowind_pack.usda, and were
# still live. Both use the same Tripo-generated cattail asset, so the runtime's loaded-asset report showed
# ~1.9 M triangles apiece and it read as the scatter overrides having failed. They had not.
#
# Deactivating the mesh_ prim declines the replacement, so the surface falls back to the vanilla reed --
# hundreds of triangles instead of nearly two million.
MESH_REPLACEMENT_BLOCK = """        # {tris} triangles, {meshes} meshes -- falls back to the original mesh
        over "{name}" (
            active = false
        )
        {{
        }}
"""

CYPRESS_BLOCK = """                # {tris} triangles
                over "{name}" (
                    active = false
                )
                {{
                }}
"""


def measure(prim):
    """Triangles and mesh count under a prim, walking overs as well as defs."""
    tris = 0
    meshes = 0
    for d in Usd.PrimRange(prim, Usd.PrimAllPrimsPredicate):
        if not d.IsA(UsdGeom.Mesh):
            continue
        counts = UsdGeom.Mesh(d).GetFaceVertexCountsAttr().Get() or []
        tris += sum(max(0, c - 2) for c in counts)
        meshes += 1
    return tris, meshes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write the layer and sublayer it")
    args = ap.parse_args()

    stage = Usd.Stage.Open(str(MOD))
    if stage is None:
        print("could not open the mod stage")
        return 1

    # Measure with this script's own layer muted.
    #
    # Otherwise the tool is not idempotent: once its output is sublayered, everything it deactivated measures
    # zero triangles, and a re-run would write "0 triangles" into the layer as though the entry removed
    # nothing -- destroying the figures that justify each one. Muting restores the pre-override composition, so
    # every number is what the geometry actually costs.
    #
    # Matched by identifier suffix rather than by constructing a path, because the identifier is whatever USD
    # resolved during composition and need not match a path built here.
    for layer in stage.GetUsedLayers():
        if Path(layer.identifier).name == LAYER_NAME:
            stage.MuteLayer(layer.identifier)
            print(f"measuring with {LAYER_NAME} muted, so figures are pre-override\n")
            break

    print(f"{'target':56} {'triangles':>11} {'meshes':>7}")
    print("-" * 78)

    cattailBlocks = []
    total = 0
    for path in CATTAILS:
        prim = stage.GetPrimAtPath(path)
        if not prim:
            print(f"{path:56} PRIM ABSENT -- refusing to author a no-op")
            return 1
        tris, meshes = measure(prim)
        total += tris
        print(f"{prim.GetName()[:56]:56} {tris:11,} {meshes:7d}")
        cattailBlocks.append(CATTAIL_BLOCK.format(name=prim.GetName(), tris=f"{tris:,}", meshes=meshes))

    cypressBlocks = []
    cypressTotal = 0
    for child in CYPRESS_CHILDREN:
        prim = stage.GetPrimAtPath(f"{CYPRESS}/{child}")
        if not prim:
            print(f"{CYPRESS}/{child}  PRIM ABSENT -- refusing to author a no-op")
            return 1
        tris, meshes = measure(prim)
        cypressTotal += tris
        total += tris
        print(f"{('BaldCypress_0/' + child):56} {tris:11,} {meshes:7d}")
        cypressBlocks.append(CYPRESS_BLOCK.format(name=child, tris=f"{tris:,}"))

    replacementBlocks = []
    replacementTotal = 0
    for path in MESH_REPLACEMENTS:
        prim = stage.GetPrimAtPath(path)
        if not prim:
            print(f"{path:56} PRIM ABSENT -- refusing to author a no-op")
            return 1
        tris, meshes = measure(prim)
        replacementTotal += tris
        total += tris
        print(f"{prim.GetName()[:56]:56} {tris:11,} {meshes:7d}")
        replacementBlocks.append(MESH_REPLACEMENT_BLOCK.format(
            name=prim.GetName(), tris=f"{tris:,}", meshes=meshes))

    print("-" * 78)
    print(f"{'total removed':56} {total:11,}")

    body = LAYER.format(stamp=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                        cattails="".join(cattailBlocks),
                        cypress="".join(cypressBlocks),
                        cypressTris=f"{cypressTotal:,}",
                        replacements="".join(replacementBlocks),
                        replacementTris=f"{replacementTotal:,}",
                        replacementCount=len(replacementBlocks))

    out = PROJECT / LAYER_NAME
    if not args.apply:
        print(f"\ndry run; would write {out} ({len(body)} bytes)")
        return 0

    if out.exists():
        shutil.copy2(out, out.with_suffix(f".usda.{datetime.datetime.now():%Y%m%d_%H%M%S}.bak"))
    out.write_text(body, encoding="utf-8")
    print(f"\nwrote {out}")

    text = MOD.read_text(encoding="utf-8")
    if LAYER_NAME in text:
        print("mod.usda already sublayers it; left alone")
        return 0

    backup = MOD.with_suffix(f".usda.{datetime.datetime.now():%Y%m%d_%H%M%S}.bak")
    shutil.copy2(MOD, backup)
    marker = "    subLayers = [\n"
    if marker not in text:
        print("could not find subLayers in mod.usda; add the layer by hand")
        return 1
    # First in the list, so it outranks both the scatter bake and the pack.
    MOD.write_text(text.replace(marker, marker + f"        @./{LAYER_NAME}@,\n", 1), encoding="utf-8")
    print(f"sublayered first in mod.usda (backup: {backup.name})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
