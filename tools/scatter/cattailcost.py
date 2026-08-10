"""What does the cattail actually cost, and how many of them are placed?

PR #2 disables four cattail children as "pathological 1.915M-triangle" geometry. That claim is worth checking
independently, because the same asset is referenced by this project's own painted scatter -- mge_scatter_baked
references cattail_plant_3d_model.usd directly -- so if the number is right, we are already paying it in Seyda
Neen regardless of what happens to that PR.

The texture names carry "tripo", so this is AI-generated geometry, which is a plausible source of a
million-triangle plant. Measuring rather than trusting either the filename or the PR's figure.

Reports per-mesh triangles so it is clear whether the cost is one dense child or spread across many, since
that decides whether disabling a few children is a real fix or just trimming.
"""

from pathlib import Path

from pxr import Usd, UsdGeom

ASSET = Path(r"C:\rtxgames\OpenMWRTX\assets\brush_Assets\brush_Assets"
             r"\cattail_plant_3d_model\cattail_plant_3d_model.usd")
BAKED = Path(r"C:\rtxgames\OpenMWRTX\mge_scatter_baked.usda")


def main():
    stage = Usd.Stage.Open(str(ASSET))
    if stage is None:
        print("could not open the cattail asset")
        return 1

    rows = []
    total = 0
    points = 0
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        counts = mesh.GetFaceVertexCountsAttr().Get() or []
        tris = sum(max(0, c - 2) for c in counts)
        pts = mesh.GetPointsAttr().Get()
        n = len(pts) if pts else 0
        total += tris
        points += n
        rows.append((prim.GetName(), tris, n))

    rows.sort(key=lambda r: -r[1])
    print(f"{'mesh':44} {'triangles':>11} {'points':>10}")
    for name, tris, n in rows[:12]:
        print(f"{name[:44]:44} {tris:11,} {n:10,}")
    if len(rows) > 12:
        print(f"  ... and {len(rows) - 12} more meshes")
    print()
    print(f"meshes: {len(rows)}   triangles: {total:,}   points: {points:,}")
    print(f"asset on disk: {ASSET.stat().st_size / 1024 / 1024:.1f} MiB")

    # How many the painted scatter actually places, since cost is per instance.
    instances = 0
    text = BAKED.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        if "cattail_plant_3d_model" in line and "prepend references" in line:
            instances += 1
    print()
    print(f"painted-scatter prototypes referencing it: {instances}")
    print(f"triangles per placed prototype: {total:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
