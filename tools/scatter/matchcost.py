"""Measure the replacement geometry a capture pulls into the toolkit.

The toolkit composes the replacement pack on top of the capture, keyed on captured mesh identity. So
the cost of opening a capture is not the capture's own geometry -- it is the sum of every replacement
asset whose hash appears in that capture, multiplied by how many times the capture instances it.

This is what separates a capture that opens from one that exhausts system memory: two captures of
similar size can pull in wildly different replacement geometry depending on which objects happen to
be in view. A single multi-million-triangle asset instanced a dozen times dominates everything else.

Reports per replacement asset: instance count, triangles in the asset, and the composed product.

Usage:
    usdpy.cmd matchcost.py <capture.usd> [--top N]
"""

import collections
import os
import re
import sys

from pxr import Usd, UsdGeom, Sdf

# Layers the project composes as replacements. OpenMWRTX.usda sublayers mod.usda and scatter.usda;
# mod.usda in turn sublayers mge_scatter_baked.usda and morrowind_pack.usda.
PROJECT_DIR = r"C:\rtxgames\OpenMWRTX"
REPLACEMENT_LAYERS = [
    "mod.usda",
    "morrowind_pack.usda",
    "mge_scatter_baked.usda",
    "NV_MWRTX_demo.usda",
]

MESH_RE = re.compile(r"^mesh_([0-9A-F]{16})$")
INST_RE = re.compile(r"^inst_([0-9A-F]{16})_\d+$")


def triangles_of_mesh(prim):
    mesh = UsdGeom.Mesh(prim)
    if not mesh:
        return 0
    counts = mesh.GetFaceVertexCountsAttr().Get()
    if not counts:
        return 0
    return sum(max(0, int(c) - 2) for c in counts)


def triangles_of_asset(path, cache):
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
        except Exception as exc:
            print("    ! %s: %s" % (os.path.basename(path), exc))
    cache[path] = total
    return total


def capture_hashes(target):
    """Return (mesh hashes present, Counter of instance counts per hash)."""
    layer = Sdf.Layer.FindOrOpen(target)
    if layer is None:
        return set(), collections.Counter()

    meshes = set()
    instances = collections.Counter()

    root = layer.GetPrimAtPath("/RootNode/meshes")
    if root:
        for child in root.nameChildren:
            m = MESH_RE.match(child.name)
            if m:
                meshes.add(m.group(1))

    insts = layer.GetPrimAtPath("/RootNode/instances")
    if insts:
        for child in insts.nameChildren:
            m = INST_RE.match(child.name)
            if m:
                instances[m.group(1)] += 1

    return meshes, instances


def replacement_index():
    """hash -> list of referenced asset paths, from the project's replacement layers."""
    index = collections.defaultdict(list)
    for name in REPLACEMENT_LAYERS:
        path = os.path.join(PROJECT_DIR, name)
        if not os.path.isfile(path):
            continue
        layer = Sdf.Layer.FindOrOpen(path)
        if layer is None:
            continue
        base = os.path.dirname(os.path.abspath(path))
        root = layer.GetPrimAtPath("/RootNode/meshes")
        if not root:
            continue
        for child in root.nameChildren:
            m = MESH_RE.match(child.name)
            if not m:
                continue
            mesh_hash = m.group(1)

            def collect(spec):
                for item in spec.referenceList.GetAppliedItems():
                    if item.assetPath:
                        p = item.assetPath
                        if not os.path.isabs(p):
                            p = os.path.join(base, p.lstrip("./"))
                        index[mesh_hash].append(p)
                for item in spec.payloadList.GetAppliedItems():
                    if item.assetPath:
                        p = item.assetPath
                        if not os.path.isabs(p):
                            p = os.path.join(base, p.lstrip("./"))
                        index[mesh_hash].append(p)
                for sub in spec.nameChildren:
                    collect(sub)

            collect(child)
    return index


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    target = sys.argv[1]
    top = 12
    if "--top" in sys.argv:
        top = int(sys.argv[sys.argv.index("--top") + 1])

    meshes, instances = capture_hashes(target)
    print("capture: %s" % target)
    print("  distinct mesh hashes   %s" % "{:,}".format(len(meshes)))
    print("  instance prims         %s" % "{:,}".format(sum(instances.values())))

    index = replacement_index()
    print("  replacement hashes in project layers: %s" % "{:,}".format(len(index)))

    matched = sorted(h for h in meshes if h in index)
    print("  matched by a replacement %s" % "{:,}".format(len(matched)))
    print("")

    cache = {}
    rows = []
    for mesh_hash in matched:
        # A captured mesh is drawn once per instance prim; with no instance prims it still draws once.
        uses = max(1, instances.get(mesh_hash, 0))
        for asset in index[mesh_hash]:
            tris = triangles_of_asset(asset, cache)
            if tris == 0:
                continue
            rows.append((uses * tris, uses, tris, mesh_hash, asset))

    rows.sort(reverse=True)
    total = sum(r[0] for r in rows)

    print("=== replacement geometry composed over this capture")
    print("  %13s %6s %12s  %s" % ("composed", "uses", "tris/asset", "asset"))
    for composed, uses, tris, mesh_hash, asset in rows[:top]:
        rel = asset
        if rel.upper().startswith(PROJECT_DIR.upper()):
            rel = rel[len(PROJECT_DIR):].lstrip("\\/")
        print("  %13s %6d %12s  mesh_%s  %s" % (
            "{:,}".format(composed), uses, "{:,}".format(tris), mesh_hash, rel))

    print("")
    print("  TOTAL composed replacement triangles: %s" % "{:,}".format(total))
    print("  (the capture's own geometry, for comparison, is reported by capcost.py)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
