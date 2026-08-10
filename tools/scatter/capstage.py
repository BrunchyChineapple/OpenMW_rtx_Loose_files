"""What a Remix capture stage actually references, and what it would cost to render.

Run with the toolkit's own interpreter so that pxr is importable:

    "D:\\backups\\cleankit\\kit\\python.bat" capstage.py <stage.usd>

The question this answers: a capture directory accumulates assets across every capture ever taken,
because the stage file is overwritten each time while textures/, meshes/ and materials/ are only
ever added to. So "the capture is 2.8 GB on disk" and "this capture needs 2.8 GB" are different
claims, and only the second one bears on how much memory loading it takes. This walks the stage's
own reference closure and reports that, next to the folder totals, so the two can be told apart.

It also totals the geometry, because an acceleration structure is built per triangle and the
triangle count is not visible from file sizes.
"""

import argparse
import collections
import os
import sys

from pxr import Usd, UsdGeom, UsdShade, Sdf


def resolve(layer, path):
    """Absolute filesystem path for an asset path authored in a layer."""
    if not path:
        return None
    resolved = layer.ComputeAbsolutePath(path) if layer else path
    return os.path.normpath(resolved)


def collect(stage_path):
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        raise SystemExit("could not open %s" % stage_path)

    referenced = {}          # absolute path -> set of reasons
    prim_types = collections.Counter()
    total_points = 0
    total_faces = 0
    total_tris = 0
    mesh_prims = 0
    instanced_meshes = 0
    point_instancer_count = 0
    point_instances = 0
    xform_count = 0

    for prim in stage.TraverseAll():
        prim_types[prim.GetTypeName()] += 1

        # Composition arcs: references, payloads.
        for kind, lister in (("reference", prim.GetMetadata("references")),
                             ("payload", prim.GetMetadata("payload"))):
            if not lister:
                continue
            items = getattr(lister, "GetAddedOrExplicitItems", lambda: [])()
            for item in items:
                target = getattr(item, "assetPath", None)
                if target:
                    absolute = resolve(prim.GetPrimStack()[0].layer if prim.GetPrimStack() else None,
                                       target)
                    referenced.setdefault(absolute, set()).add(kind)

        if prim.IsA(UsdGeom.Mesh):
            mesh_prims += 1
            mesh = UsdGeom.Mesh(prim)
            points = mesh.GetPointsAttr().Get()
            counts = mesh.GetFaceVertexCountsAttr().Get()
            if points:
                total_points += len(points)
            if counts:
                total_faces += len(counts)
                # Triangulated cost: an n-gon becomes n-2 triangles.
                total_tris += sum(max(0, c - 2) for c in counts)

        if prim.IsA(UsdGeom.PointInstancer):
            point_instancer_count += 1
            pi = UsdGeom.PointInstancer(prim)
            positions = pi.GetPositionsAttr().Get()
            if positions:
                point_instances += len(positions)

        if prim.IsInstance() or prim.IsInstanceProxy():
            instanced_meshes += 1
        if prim.IsA(UsdGeom.Xform):
            xform_count += 1

        # Shader inputs carrying asset paths -- this is where the textures live.
        if prim.IsA(UsdShade.Shader):
            shader = UsdShade.Shader(prim)
            for shade_input in shader.GetInputs():
                value = shade_input.Get()
                if isinstance(value, Sdf.AssetPath):
                    target = value.resolvedPath or value.path
                    if target:
                        absolute = resolve(stage.GetRootLayer(), target)
                        referenced.setdefault(absolute, set()).add(
                            "shader:%s" % shade_input.GetBaseName())

    # Sublayers and every layer the stage pulled in.
    for layer in stage.GetUsedLayers():
        if layer.realPath:
            referenced.setdefault(os.path.normpath(layer.realPath), set()).add("layer")

    return {
        "stage": stage,
        "referenced": referenced,
        "prim_types": prim_types,
        "points": total_points,
        "faces": total_faces,
        "tris": total_tris,
        "meshes": mesh_prims,
        "instances": instanced_meshes,
        "point_instancers": point_instancer_count,
        "point_instances": point_instances,
        "xforms": xform_count,
    }


def folder_totals(capture_dir):
    """Files and bytes per subdirectory of the capture, as they sit on disk."""
    out = {}
    for entry in sorted(os.listdir(capture_dir)):
        full = os.path.join(capture_dir, entry)
        if not os.path.isdir(full):
            continue
        count = 0
        size = 0
        for root, _dirs, files in os.walk(full):
            for name in files:
                count += 1
                size += os.path.getsize(os.path.join(root, name))
        out[entry] = (count, size)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    capture_dir = os.path.dirname(stage_path)
    info = collect(stage_path)

    print("stage: %s" % stage_path)
    print()

    print("prims by type (top 15):")
    for name, count in info["prim_types"].most_common(15):
        print("  %-28s %7d" % (name or "(untyped)", count))
    print()

    print("geometry in the stage:")
    print("  %-28s %7d" % ("Mesh prims", info["meshes"]))
    print("  %-28s %7d" % ("instance/proxy prims", info["instances"]))
    print("  %-28s %7d" % ("PointInstancer prims", info["point_instancers"]))
    print("  %-28s %7d" % ("point instances", info["point_instances"]))
    print("  %-28s %7d" % ("Xform prims", info["xforms"]))
    print("  %-28s %s" % ("points", "{:,}".format(info["points"])))
    print("  %-28s %s" % ("faces", "{:,}".format(info["faces"])))
    print("  %-28s %s" % ("triangles", "{:,}".format(info["tris"])))
    print()

    # Split the referenced set by where it lives so textures and meshes can be told apart.
    by_bucket = collections.defaultdict(lambda: [0, 0])
    missing = []
    for path, reasons in info["referenced"].items():
        if path is None:
            continue
        if not os.path.exists(path):
            missing.append((path, reasons))
            continue
        bucket = os.path.basename(os.path.dirname(path))
        by_bucket[bucket][0] += 1
        by_bucket[bucket][1] += os.path.getsize(path)

    print("assets this stage references:")
    ref_total = 0
    for bucket in sorted(by_bucket, key=lambda b: -by_bucket[b][1]):
        count, size = by_bucket[bucket]
        ref_total += size
        print("  %-16s %6d files  %10.1f MiB" % (bucket, count, size / 1048576.0))
    print("  %-16s %6s        %10.1f MiB" % ("TOTAL", "", ref_total / 1048576.0))
    if missing:
        print("  %d referenced paths do not exist, e.g.:" % len(missing))
        for path, reasons in missing[:5]:
            print("    %s  (%s)" % (path, ",".join(sorted(reasons))))
    print()

    print("what is on disk in %s:" % capture_dir)
    disk_total = 0
    for name, (count, size) in folder_totals(capture_dir).items():
        disk_total += size
        print("  %-16s %6d files  %10.1f MiB" % (name, count, size / 1048576.0))
    print("  %-16s %6s        %10.1f MiB" % ("TOTAL", "", disk_total / 1048576.0))
    print()

    if ref_total and disk_total:
        print("this stage references %.1f%% of the bytes sitting in the capture directory"
              % (100.0 * ref_total / disk_total))
        print("unreferenced: %.1f MiB (assets left behind by earlier captures)"
              % ((disk_total - ref_total) / 1048576.0))


if __name__ == "__main__":
    sys.exit(main())
