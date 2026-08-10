"""Measure what the baked world scatter costs the toolkit when a project is opened.

The project OpenMWRTX.usda sublayers mod.usda, which sublayers mge_scatter_baked.usda.
That file carries ~2052 reference statements across ~34 assets. Those references are
anchored in world space rather than hung off captured mesh prims, so they compose into
the stage no matter which capture is the active sublayer -- an exterior capture and an
interior capture both pay for all of it.

This reports, per referenced asset: how many instances point at it, the asset's own
triangle count, and the resulting composed triangle total. Run against the mod layer,
not the capture, because the capture knows nothing about any of this.

Usage:
    usdpy.cmd scattercost.py [path\\to\\mge_scatter_baked.usda]
"""

import collections
import os
import sys

from pxr import Usd, UsdGeom, Sdf


def triangles_of_mesh(prim):
    """Triangle count from faceVertexCounts, treating each face as (n - 2) triangles."""
    mesh = UsdGeom.Mesh(prim)
    if not mesh:
        return 0
    counts = mesh.GetFaceVertexCountsAttr().Get()
    if not counts:
        return 0
    return sum(max(0, int(c) - 2) for c in counts)


def triangles_of_layer(path, cache):
    """Total triangles authored in a single asset file, opened in isolation."""
    path = os.path.normpath(path)
    if path in cache:
        return cache[path]
    total = 0
    if os.path.isfile(path):
        try:
            stage = Usd.Stage.Open(path)
            if stage:
                for prim in stage.TraverseAll():
                    if prim.IsA(UsdGeom.Mesh):
                        total += triangles_of_mesh(prim)
        except Exception as exc:  # a malformed asset should not abort the survey
            print("    ! could not open %s: %s" % (os.path.basename(path), exc))
    cache[path] = total
    return total


def collect_references(layer):
    """Every asset path referenced or payloaded anywhere in a layer, with a use count."""
    uses = collections.Counter()

    def walk(prim_spec):
        for item in prim_spec.referenceList.GetAppliedItems():
            if item.assetPath:
                uses[item.assetPath] += 1
        for item in prim_spec.payloadList.GetAppliedItems():
            if item.assetPath:
                uses[item.assetPath] += 1
        for child in prim_spec.nameChildren:
            walk(child)

    if layer.pseudoRoot:
        for child in layer.pseudoRoot.nameChildren:
            walk(child)
    return uses


def main():
    default = r"C:\rtxgames\OpenMWRTX\mge_scatter_baked.usda"
    target = sys.argv[1] if len(sys.argv) > 1 else default
    if not os.path.isfile(target):
        print("no such layer: %s" % target)
        return 1

    layer = Sdf.Layer.FindOrOpen(target)
    if layer is None:
        print("could not open layer: %s" % target)
        return 1

    print("layer: %s" % target)
    print("  %.1f MiB on disk" % (os.path.getsize(target) / 1048576.0))
    print("")

    uses = collect_references(layer)
    if not uses:
        print("no references found. The layer may reference via variants or a class hierarchy.")
        return 0

    base = os.path.dirname(os.path.abspath(target))
    cache = {}
    rows = []
    for asset_path, count in uses.items():
        resolved = asset_path
        if not os.path.isabs(resolved):
            resolved = os.path.join(base, asset_path.lstrip("./"))
        tris = triangles_of_layer(resolved, cache)
        size = os.path.getsize(resolved) if os.path.isfile(resolved) else 0
        rows.append((count * tris, count, tris, size, asset_path))

    rows.sort(reverse=True)

    total_instances = sum(r[1] for r in rows)
    total_composed = sum(r[0] for r in rows)
    total_unique = sum(r[2] for r in rows)
    total_bytes = sum(r[3] for r in rows)

    print("=== per referenced asset")
    print("  %11s %7s %11s %10s  %s" % ("composed", "insts", "tris/asset", "file", "asset"))
    for composed, count, tris, size, asset_path in rows:
        print("  %11s %7d %11s %9.1fM  %s" % (
            "{:,}".format(composed), count, "{:,}".format(tris),
            size / 1048576.0, asset_path))

    print("")
    print("=== totals")
    print("  distinct assets            %d" % len(rows))
    print("  reference statements       %s" % "{:,}".format(total_instances))
    print("  unique triangles           %s" % "{:,}".format(total_unique))
    print("  COMPOSED triangles         %s" % "{:,}".format(total_composed))
    print("  asset bytes on disk        %.1f MiB" % (total_bytes / 1048576.0))
    print("")
    print("  For comparison, the deduplicated exterior capture composes 11,953,340 triangles")
    print("  and the engine submits 5.0-5.6M per frame in that same location.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
