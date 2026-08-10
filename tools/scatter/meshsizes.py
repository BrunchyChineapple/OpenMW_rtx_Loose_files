"""Per-mesh triangle counts in a capture, to tell captured game geometry from captured replacements.

The question this settles. For an interior, the capture's triangle count matched the engine's submitted
count exactly (250,829 both). For an exterior it does not: the engine hands over 3.4-5.9 million
triangles, and the capture contains 90,296,668 -- about eighteen times more. The prim count is right
(10,305 mesh prims against ~11,154 instances submitted), so the capture has the correct number of
objects but the wrong geometry in them.

Morrowind statics are a few hundred triangles each. High-poly replacement assets are tens or hundreds of
thousands. So the per-mesh distribution distinguishes the two directly: a capture of game geometry should
be dominated by small meshes, and one that has swallowed replacements will have a heavy tail.

Reports the distribution and names the largest contributors, since those are what to chase.
"""

import argparse
import collections
import os
import sys

from pxr import Usd, UsdGeom


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    stage = Usd.Stage.Open(os.path.abspath(args.stage))
    if not stage:
        raise SystemExit("could not open")

    rows = []
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        counts = mesh.GetFaceVertexCountsAttr().Get()
        points = mesh.GetPointsAttr().Get()
        tris = sum(max(0, c - 2) for c in counts) if counts else 0
        rows.append((tris, len(points) if points else 0, str(prim.GetPath())))

    if not rows:
        print("no meshes")
        return 1

    total_tris = sum(r[0] for r in rows)
    total_points = sum(r[1] for r in rows)
    print("%d Mesh prims, %s triangles, %s points"
          % (len(rows), "{:,}".format(total_tris), "{:,}".format(total_points)))
    print("mean %s triangles per mesh" % "{:,.0f}".format(total_tris / float(len(rows))))
    print()

    # Distribution by magnitude. Morrowind-native geometry should sit in the low buckets.
    buckets = [(0, 100), (100, 500), (500, 2000), (2000, 10000), (10000, 50000),
               (50000, 200000), (200000, 10 ** 9)]
    print("distribution by triangle count:")
    print("  %-22s %8s %14s %8s" % ("bucket", "meshes", "triangles", "share"))
    for low, high in buckets:
        subset = [r for r in rows if low <= r[0] < high]
        if not subset:
            continue
        tris = sum(r[0] for r in subset)
        label = "%s-%s" % ("{:,}".format(low), "{:,}".format(high) if high < 10 ** 9 else "inf")
        print("  %-22s %8d %14s %7.1f%%"
              % (label, len(subset), "{:,}".format(tris), 100.0 * tris / total_tris))
    print()

    rows.sort(reverse=True)
    print("largest %d meshes:" % args.top)
    for tris, points, path in rows[:args.top]:
        print("  %12s tris %10s pts  %s" % ("{:,}".format(tris), "{:,}".format(points), path[:88]))
    print()

    # Where the mass sits, by top-level group, so scatter/instancer content is separable from the
    # ordinary /RootNode/meshes and /RootNode/instances trees.
    by_group = collections.Counter()
    count_by_group = collections.Counter()
    for tris, _points, path in rows:
        parts = path.strip("/").split("/")
        group = "/".join(parts[:2]) if len(parts) >= 2 else path
        by_group[group] += tris
        count_by_group[group] += 1
    print("triangles by top-level group:")
    for group, tris in by_group.most_common(12):
        print("  %-46s %8d meshes %14s %7.1f%%"
              % (group, count_by_group[group], "{:,}".format(tris), 100.0 * tris / total_tris))
    return 0


if __name__ == "__main__":
    sys.exit(main())
