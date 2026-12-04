"""Bake MGE-XE's mesh-anchored scatter into the two world-anchored layers OpenMW needs.

WHY THIS EXISTS
---------------
MGE-XE's scatter is authored by the ScatterKit brush as a `scatterImpl` variant nested under the
captured mesh it was painted on:

    /RootNode/meshes/mesh_<HASH>/PaintTool{scatterImpl=pi}/<asset>/instances   <- PointInstancer
    /RootNode/meshes/mesh_<HASH>/PaintTool{scatterImpl=xform}/...              <- selectable clumps

Both representations need that `mesh_<HASH>` anchor to be a mesh the game actually draws, and the
positions in the `pi` variant are in that mesh's object space. 405 of the 408 anchors are captured
Morrowind *terrain* draws (ScatterKit's own handoff names mesh_576C0863AE06AB4B as a terrain test
mesh). OpenMW builds its terrain itself -- different tessellation, different LOD, different index
layout -- so it never produces those hashes and not one clump can bind. Measured: the full 24.6 MB
scatter.usda composed into the OpenMW mod rendered nothing at all.

Only the `xform` clumps carry a world-space position, as `scatterWorldPos` customData (the brush
stores it so erase can find a clump again). That is the one piece of data that survives the move to
a different engine, and this script is built on it.

WHAT IT EMITS
-------------
Two derived layers, because the runtime and the toolkit cannot consume the same representation:

  mge_scatter_baked.usda    UsdGeomPointInstancers, grouped per (anchor mesh, asset, cell).
                            Sublayered by mod.usda -> read by the OpenMW runtime, which gets shared
                            BLAS and instancer culling.

  mge_scatter_toolkit.usda  The same placements as individual Xform clumps.
                            Sublayered only by the toolkit workfile. HdRemix renders clean-path
                            PointInstancers unreliably and is unstable with many of them
                            (docs/HANDOFF_scatter-cleanpath-PI-blocker.md), so the toolkit is never
                            shown a PI -- it gets ordinary referenced geometry it can draw and pick.

Splitting by consumer rather than using a `scatterImpl` variant is deliberate: a variant needs its
selection kept correct in whichever layer each consumer reads, and the brush already carries a
self-healing override precisely because that selection drifted.

THE CELL TAG -- why grouping includes it
----------------------------------------
A world position alone is ambiguous. Morrowind interiors and the exterior share one numeric
coordinate space, so a clump painted on Seyda Neen's ground is numerically "inside" any interior
that overlaps those coordinates -- that is the floating-rocks-in-the-trade-house bug. The scatter
also spans roughly 13 cells (Pelagiad and Seyda Neen both painted), so even ignoring interiors,
untagged world positions would draw Pelagiad's groundcover in Seyda Neen.

So each instancer records the space it belongs to and the runtime draws it when that space is
active. Two independent facts are stamped, because they cover different cases:

  scatterAnchorMesh  the captured mesh hash it was painted on. Anything painted on a *static* --
                     interior floors, rocks, crates -- has a hash OpenMW does reproduce, since
                     statics come from the same NIF data. The runtime can gate on "was this mesh
                     drawn this frame", which is exact and needs no cell knowledge at all.

  scatterCell        the exterior cell the clump sits in. This is the fallback for the terrain case,
                     where the anchor hash can never appear in OpenMW. The host knows which cells
                     are loaded and whether it is in an interior, so it can publish that
                     authoritatively rather than the runtime guessing from coordinates.

Neither is a location ban: paint anywhere, and each clump renders only in the space it was painted
in. Grouping by cell as well as anchor keeps the tag exact -- a group never spans two cells, so the
runtime never has to draw part of one.

Usage:
    python bake_openmw_scatter.py [--source <scatter.usda>] [--dest <mod dir>]
                                  [--toolkit-assets NAME[,NAME...]]
                                  [--exclude-assets NAME[,NAME...]]

`--toolkit-assets` limits the toolkit layer to named asset groups, for checking that HdRemix draws
Xform clumps at a clean path before committing all 20k to it. The runtime layer is always complete.
`--exclude-assets` drops assets from both layers and defaults to EXCLUDED_ASSETS, which is how assets
struck from the mod for cost stay struck across a re-bake.
Defaults read NVdemo and write OpenMWRTX. NVdemo is opened read-only and never written: it is
MGE-XE's live mod through a symlink, and the toolkit authors into it.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import OrderedDict

from pxr import Gf, Sdf, Tf, Usd, UsdGeom, Vt

# Morrowind's exterior cell size in world units. Cell indices are floor(world / this), which is the
# same convention the ESM and OpenMW use, so a tag computed here means the same thing the host means.
CELL_SIZE = 8192.0

DEFAULT_SOURCE = r"C:\rtxgames\NVdemo\scatter.usda"
DEFAULT_DEST = r"C:\rtxgames\OpenMWRTX"

RUNTIME_LAYER = "mge_scatter_baked.usda"
TOOLKIT_LAYER = "mge_scatter_toolkit.usda"

SCATTER_ROOT = "/RootNode/ScatterBrush"
RUNTIME_SCOPE = SCATTER_ROOT + "/MgeBaked"
TOOLKIT_SCOPE = SCATTER_ROOT + "/MgeToolkitView"

# Assets struck from the mod for cost, excluded here as well because this layer is generated: deleting the
# prims from mge_scatter_baked.usda alone would last exactly until the next bake. cattail_plant_3d_model is
# 1,914,749 triangles for a reed, and the source is MGE-XE's live mod, which we do not edit.
EXCLUDED_ASSETS = ("cattail_plant_3d_model",)

_ANCHOR_RE = re.compile(r"/RootNode/meshes/mesh_([0-9A-Fa-f]{16})/")


def _cell_of(pos: Gf.Vec3d) -> tuple[int, int]:
    return (int(pos[0] // CELL_SIZE), int(pos[1] // CELL_SIZE))


def _asset_label(asset: str, asset_prim: str) -> str:
    """The bare asset name the --*-assets filters and EXCLUDED_ASSETS match against."""
    return os.path.splitext(os.path.basename((asset or asset_prim).replace("\\", "/")))[0]


def collect(source: str, excluded: frozenset[str] = frozenset()):
    """Read every brush clump out of the mesh-anchored source.

    Returns OrderedDict keyed (anchor_hash, cell, asset, prim_path) -> list of (worldPos, orient, scale).

    The `xform` variant is selected in the *session* layer so the source file on disk is never
    touched -- only that variant carries scatterWorldPos, and NVdemo is MGE-XE's live mod.
    """
    stage = Usd.Stage.Open(source)
    stage.SetEditTarget(stage.GetSessionLayer())
    for prim in stage.Traverse(Usd.PrimAllPrimsPredicate):
        variant_sets = prim.GetVariantSets()
        if "scatterImpl" in variant_sets.GetNames():
            variant_sets.GetVariantSet("scatterImpl").SetVariantSelection("xform")

    groups: "OrderedDict[tuple, list]" = OrderedDict()
    skipped_no_anchor = 0
    skipped_excluded = 0

    for prim in stage.Traverse(Usd.PrimAllPrimsPredicate):
        world_pos = prim.GetCustomData().get("scatterWorldPos")
        if world_pos is None:
            continue  # only real brush clumps carry it

        anchor_match = _ANCHOR_RE.search(prim.GetPath().pathString)
        if anchor_match is None:
            # Without an anchor there is no way to gate it, and drawing it unconditionally is the
            # interior-bleed bug. Count and report rather than silently placing it.
            skipped_no_anchor += 1
            continue

        reference = prim.GetMetadata("references")
        asset, asset_prim = "", ""
        if reference is not None:
            items = (
                list(reference.prependedItems)
                or list(reference.explicitItems)
                or list(reference.appendedItems)
            )
            if items:
                asset = items[0].assetPath or ""
                asset_prim = items[0].primPath.pathString if items[0].primPath else ""

        # Excluded here rather than in the writers so the read count, both layers and verify() all agree on
        # one number. A filtered writer would report a loss that is really the filter working.
        if _asset_label(asset, asset_prim) in excluded:
            skipped_excluded += 1
            continue

        orient_attr = prim.GetAttribute("xformOp:orient")
        scale_attr = prim.GetAttribute("xformOp:scale")
        orient = orient_attr.Get() if orient_attr else None
        scale = scale_attr.Get() if scale_attr else None
        if orient is None:
            orient = Gf.Quath(1.0, 0.0, 0.0, 0.0)
        if scale is None:
            scale = Gf.Vec3f(1.0, 1.0, 1.0)

        pos = Gf.Vec3d(world_pos)
        key = (anchor_match.group(1).upper(), _cell_of(pos), asset, asset_prim)
        groups.setdefault(key, []).append((pos, orient, scale))

    return groups, skipped_no_anchor, skipped_excluded


def _cell_token(value: int) -> str:
    """Cell index as a USD-legal identifier fragment.

    Cell coordinates are routinely negative and '-' is not legal in a prim name. Encoding the sign as
    'm' rather than letting MakeValidIdentifier turn it into '_' keeps -1 and 1 distinct, which
    matters here: collapsing them would put two different cells under names that only differ by a
    dedupe suffix, and these names exist to be read when something draws in the wrong cell.
    """
    return ("m%d" % -value) if value < 0 else str(value)


def _group_name(asset: str, asset_prim: str, anchor: str, cell: tuple[int, int], used: set) -> str:
    if asset:
        raw = os.path.splitext(os.path.basename(asset.replace("\\", "/")))[0]
    elif asset_prim:
        raw = asset_prim.rstrip("/").rsplit("/", 1)[-1]
    else:
        raw = "asset"
    # Anchor and cell are in the name as well as the metadata so a prim path is self-describing when
    # something renders in the wrong place -- that is the failure this whole tagging scheme exists for.
    base = "%s_c%s_%s_%s" % (
        Tf.MakeValidIdentifier(raw or "asset"),
        _cell_token(cell[0]),
        _cell_token(cell[1]),
        anchor[:8],
    )
    name, n = base, 0
    while name in used:
        n += 1
        name = "%s_%d" % (base, n)
    used.add(name)
    return name


def _new_layer(path: str) -> Sdf.Layer:
    if os.path.exists(path):
        os.remove(path)  # rewrite wholesale: this is a derived artifact, never hand-edited
    return Sdf.Layer.CreateNew(path)


def _def_prim(layer: Sdf.Layer, path: str, type_name: str) -> Sdf.PrimSpec:
    spec = Sdf.CreatePrimInLayer(layer, Sdf.Path(path))
    spec.specifier = Sdf.SpecifierDef
    spec.typeName = type_name
    return spec


def _scaffold(layer: Sdf.Layer, scope: str) -> None:
    # /RootNode stays an `over`: it is defined by the capture in the composed mod, and defining it
    # here would fight that. Everything we own below it is a real def.
    Sdf.CreatePrimInLayer(layer, Sdf.Path("/RootNode"))
    _def_prim(layer, SCATTER_ROOT, "Scope")
    _def_prim(layer, scope, "Scope")


def write_runtime(dest: str, groups, only_assets: set | None = None) -> tuple[int, int]:
    """PointInstancer per (anchor, cell, asset), tagged with both gate keys."""
    path = os.path.join(dest, RUNTIME_LAYER)
    layer = _new_layer(path)
    used: set = set()
    total = 0
    written = 0

    with Sdf.ChangeBlock():
        _scaffold(layer, RUNTIME_SCOPE)
        for (anchor, cell, asset, asset_prim), clumps in groups.items():
            if only_assets is not None and _asset_label(asset, asset_prim) not in only_assets:
                continue
            written += 1
            name = _group_name(asset, asset_prim, anchor, cell, used)
            group_path = "%s/%s" % (RUNTIME_SCOPE, name)
            group = _def_prim(layer, group_path, "Xform")
            # What the runtime gate reads. Strings/ints only -- these have to survive a USD round
            # trip and be cheap to read per frame.
            group.SetInfo(
                "customData",
                {
                    "scatterAnchorMesh": anchor,
                    "scatterCellX": cell[0],
                    "scatterCellY": cell[1],
                    "scatterSourceAsset": asset or asset_prim,
                },
            )

            # There is no original draw call to preserve, so say so.
            #
            # UsdMod::preserveGameObject decides this per prim: it short-circuits on this attribute if
            # present, and otherwise infers it from whether a capture reference was removed. These groups
            # have no capture reference at all -- they are not a replacement *for* anything, they place
            # themselves -- and the inference comes out true, which makes the loader emit a leading
            # replacement flagged includeOriginal. That entry submits the *input* draw call's geometry
            # verbatim, and a world-anchored group's synthetic draw call carries none, so it reaches
            # processGeometryInfo empty ("no position data on input detected") and takes the frame with it.
            #
            # Authoring it explicitly rather than filtering the entry out in the runtime, because the
            # statement is simply true and belongs with the data. Typed int to match the reader.
            Sdf.AttributeSpec(
                group, "preserveOriginalDrawCall", Sdf.ValueTypeNames.Int
            ).default = 0

            instancer_path = group_path + "/instances"
            instancer = _def_prim(layer, instancer_path, "PointInstancer")

            protos_path = instancer_path + "/Prototypes"
            _def_prim(layer, protos_path, "Scope")
            proto_path = protos_path + "/proto_0"
            proto = _def_prim(layer, proto_path, "Xform")
            proto.kind = "component"
            if asset:
                proto.referenceList.prependedItems.append(Sdf.Reference(assetPath=asset))
            elif asset_prim:
                proto.referenceList.prependedItems.append(
                    Sdf.Reference(assetPath="", primPath=Sdf.Path(asset_prim))
                )

            positions = Vt.Vec3fArray([Gf.Vec3f(*[float(v) for v in p]) for p, _o, _s in clumps])
            orients = Vt.QuathArray([Gf.Quath(o) for _p, o, _s in clumps])
            scales = Vt.Vec3fArray([Gf.Vec3f(*[float(v) for v in s]) for _p, _o, s in clumps])
            indices = Vt.IntArray([0] * len(clumps))

            for attr_name, type_name, value in (
                ("positions", Sdf.ValueTypeNames.Point3fArray, positions),
                ("orientations", Sdf.ValueTypeNames.QuathArray, orients),
                ("scales", Sdf.ValueTypeNames.Float3Array, scales),
                ("protoIndices", Sdf.ValueTypeNames.IntArray, indices),
            ):
                Sdf.AttributeSpec(instancer, attr_name, type_name).default = value

            rel = Sdf.RelationshipSpec(instancer, "prototypes")
            rel.targetPathList.explicitItems[:] = [Sdf.Path(proto_path)]
            total += len(clumps)

    layer.Save()
    return written, total


def write_toolkit(dest: str, groups, only_assets: set | None) -> tuple[int, int]:
    """Individual world-space Xform clumps, for HdRemix. No PointInstancer anywhere in this layer."""
    path = os.path.join(dest, TOOLKIT_LAYER)
    layer = _new_layer(path)
    used: set = set()
    total = 0
    written_groups = 0

    with Sdf.ChangeBlock():
        _scaffold(layer, TOOLKIT_SCOPE)
        for (anchor, cell, asset, asset_prim), clumps in groups.items():
            if only_assets is not None and _asset_label(asset, asset_prim) not in only_assets:
                continue

            name = _group_name(asset, asset_prim, anchor, cell, used)
            group_path = "%s/%s" % (TOOLKIT_SCOPE, name)
            _def_prim(layer, group_path, "Xform")
            written_groups += 1

            for i, (pos, orient, scale) in enumerate(clumps):
                inst = _def_prim(layer, "%s/inst_%d" % (group_path, i), "Xform")
                inst.kind = "component"
                if asset:
                    inst.referenceList.prependedItems.append(Sdf.Reference(assetPath=asset))
                elif asset_prim:
                    inst.referenceList.prependedItems.append(
                        Sdf.Reference(assetPath="", primPath=Sdf.Path(asset_prim))
                    )
                # World space, so translate is the position verbatim -- no anchor inverse to apply,
                # which is the whole point of baking from scatterWorldPos.
                Sdf.AttributeSpec(
                    inst, "xformOp:translate", Sdf.ValueTypeNames.Double3
                ).default = Gf.Vec3d(pos)
                Sdf.AttributeSpec(
                    inst, "xformOp:orient", Sdf.ValueTypeNames.Quatf
                ).default = Gf.Quatf(orient)
                Sdf.AttributeSpec(
                    inst, "xformOp:scale", Sdf.ValueTypeNames.Float3
                ).default = Gf.Vec3f(scale)
                Sdf.AttributeSpec(
                    inst, "xformOpOrder", Sdf.ValueTypeNames.TokenArray
                ).default = Vt.TokenArray(["xformOp:translate", "xformOp:orient", "xformOp:scale"])
                total += 1

    layer.Save()
    return written_groups, total


def verify(dest: str, expect_instances: int) -> None:
    """Compose each layer standalone and check what a consumer would actually get.

    Traversal uses PrimAllPrimsPredicate throughout: standalone, /RootNode is only an `over`, so the
    default defined-only predicate reports zero children and every reference looks broken. That
    reads as a real failure and is not one.
    """
    all_prims = Usd.PrimAllPrimsPredicate

    runtime = Usd.Stage.Open(os.path.join(dest, RUNTIME_LAYER))
    instancers = [p for p in runtime.Traverse(all_prims) if p.IsA(UsdGeom.PointInstancer)]
    instances = 0
    resolved = 0
    tagged = 0
    for prim in instancers:
        pi = UsdGeom.PointInstancer(prim)
        counts = {
            len(pi.GetPositionsAttr().Get() or []),
            len(pi.GetOrientationsAttr().Get() or []),
            len(pi.GetScalesAttr().Get() or []),
            len(pi.GetProtoIndicesAttr().Get() or []),
        }
        assert len(counts) == 1, "array length mismatch at %s" % prim.GetPath()
        instances += counts.pop()
        data = prim.GetParent().GetCustomData()
        if "scatterAnchorMesh" in data and "scatterCellX" in data:
            tagged += 1
        for target in pi.GetPrototypesRel().GetForwardedTargets():
            proto = runtime.GetPrimAtPath(target)
            if proto and proto.IsValid():
                if any(d.IsA(UsdGeom.Gprim) for d in Usd.PrimRange(proto, all_prims)):
                    resolved += 1

    print("  runtime layer : %d instancers, %d instances" % (len(instancers), instances))
    print("                  %d/%d prototypes resolve to geometry" % (resolved, len(instancers)))
    print("                  %d/%d instancers carry anchor+cell tags" % (tagged, len(instancers)))
    assert instances == expect_instances, "runtime lost placements: %d vs %d" % (
        instances,
        expect_instances,
    )
    assert resolved == len(instancers), "some prototypes reference nothing"
    assert tagged == len(instancers), "some instancers are untagged and could not be gated"

    toolkit = Usd.Stage.Open(os.path.join(dest, TOOLKIT_LAYER))
    assert not [p for p in toolkit.Traverse(all_prims) if p.IsA(UsdGeom.PointInstancer)], (
        "toolkit layer contains a PointInstancer -- that is the HdRemix blocker"
    )
    clumps = [
        p
        for p in toolkit.Traverse(all_prims)
        if p.GetName().startswith("inst_") and p.GetTypeName() == "Xform"
    ]
    with_geom = sum(
        1
        for p in clumps
        if any(d.IsA(UsdGeom.Gprim) for d in Usd.PrimRange(p, all_prims))
    )
    print("  toolkit layer : %d clumps, %d resolve to geometry, 0 PointInstancers" % (
        len(clumps),
        with_geom,
    ))
    assert with_geom == len(clumps), "some toolkit clumps reference nothing"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--dest", default=DEFAULT_DEST)
    ap.add_argument(
        "--toolkit-assets",
        default=None,
        help="comma-separated asset names to include in the toolkit layer (default: all)",
    )
    ap.add_argument(
        "--runtime-assets",
        default=None,
        help="comma-separated asset names to include in the runtime layer (default: all). Use to bring "
             "placement up on one cheap asset -- the full set pulls in ~37M triangles of photogrammetry.",
    )
    ap.add_argument(
        "--exclude-assets",
        default=",".join(EXCLUDED_ASSETS),
        help="comma-separated asset names to leave out of both layers (default: %(default)s). "
             "Pass an empty string to bake everything the source contains.",
    )
    args = ap.parse_args()

    only = None
    if args.toolkit_assets:
        only = {s.strip() for s in args.toolkit_assets.split(",") if s.strip()}
    only_runtime = None
    if args.runtime_assets:
        only_runtime = {s.strip() for s in args.runtime_assets.split(",") if s.strip()}
    excluded = frozenset(s.strip() for s in args.exclude_assets.split(",") if s.strip())

    print("source: %s (read-only)" % args.source)
    if excluded:
        print("excluding: %s" % ", ".join(sorted(excluded)))
    groups, skipped, excluded_count = collect(args.source, excluded)
    total = sum(len(v) for v in groups.values())
    anchors = {k[0] for k in groups}
    cells = {k[1] for k in groups}
    print(
        "read %d clumps in %d groups across %d anchor meshes and %d cells"
        % (total, len(groups), len(anchors), len(cells))
    )
    if excluded_count:
        print("  left out %d clumps of excluded assets" % excluded_count)
    if skipped:
        print("  WARNING: %d clumps had no recoverable anchor and were left out" % skipped)

    n_groups, n_inst = write_runtime(args.dest, groups, only_runtime)
    print(
        "wrote %s: %d instancers, %d instances%s"
        % (RUNTIME_LAYER, n_groups, n_inst, " (filtered)" if only_runtime else "")
    )
    t_groups, t_inst = write_toolkit(args.dest, groups, only)
    print(
        "wrote %s: %d groups, %d clumps%s"
        % (TOOLKIT_LAYER, t_groups, t_inst, " (filtered)" if only else "")
    )

    print("verifying:")
    # Against what was actually written, not the full read, so a filtered bring-up bake still verifies
    # rather than reporting a loss that is really the filter doing its job.
    verify(args.dest, n_inst)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
