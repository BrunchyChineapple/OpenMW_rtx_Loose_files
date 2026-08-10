"""Measure the grass assets worth using, including triangle cost.

The replacements are sparse because one tuft stands where a 175-unit multi-blade patch used to be. The painted
scatter gets its look from many small tufts at roughly native scale, so the fix is a cluster -- and a cluster
multiplies triangle count by however many copies it holds, against 161,270 placements for the busiest model.
So cost has to be measured alongside size, not after the fact.

Measures the assets the painted scatter actually leans on, plus the grass_patch_* set, which by name looks
built for exactly this job and would need fewer copies than single tufts.

Height is read along each asset's own up axis, since the kit mixes Y-up and Z-up and the largest extent is
usually horizontal for a fan of blades.
"""

from pathlib import Path

from pxr import Usd, UsdGeom, Gf

GRASS = Path(r"C:\rtxgames\OpenMWRTX\EManMorrowind_RTX\02_meshes\03_vegetation\Grass")

CANDIDATES = [
    # What the painted scatter uses most, in its own order of preference.
    "GroundCover", "FescueMedium", "FescueWithFlowers", "FescueDryTall", "FescueShort",
    "CloversPackSparse", "CloversPackSmallTuft", "SeedHeads",
    # Purpose-built patches, which would cover ground with fewer copies.
    "grass_patch_32a", "grass_patch_32b", "grass_patch_32c",
    "grass_patch_64a", "grass_patch_64b", "grass_patch_64c",
    # Currently in use, for comparison.
    "NettleGroundCover", "NettleMedium", "NettleTall",
    "FluffyFescueMedium", "FluffyFescueShort",
]


def measure(path):
    stage = Usd.Stage.Open(str(path))
    if stage is None:
        return None

    rng = Gf.Range3d()
    points = 0
    faces = 0
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        pts = mesh.GetPointsAttr().Get()
        if not pts:
            continue
        counts = mesh.GetFaceVertexCountsAttr().Get() or []
        # Triangles, so the cost figure is comparable across quad and triangle meshes.
        faces += sum(max(0, c - 2) for c in counts)
        points += len(pts)
        xf = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        for p in pts:
            rng.UnionWith(Gf.Vec3d(xf.Transform(Gf.Vec3d(p[0], p[1], p[2]))))

    if rng.IsEmpty():
        return None

    up = UsdGeom.GetStageUpAxis(stage)
    axis = 1 if up == UsdGeom.Tokens.y else 2
    size = rng.GetSize()
    horizontal = max(size[i] for i in range(3) if i != axis)
    return size[axis], rng.GetMin()[axis], horizontal, up, points, faces


def main():
    print(f"{'asset':26} {'up':>2} {'height':>7} {'floor':>7} {'foot':>7} {'points':>7} {'tris':>7}")
    print("-" * 74)
    rows = []
    for name in CANDIDATES:
        path = GRASS / f"{name}.usd"
        if not path.exists():
            print(f"{name:26} not present")
            continue
        got = measure(path)
        if got is None:
            print(f"{name:26} no geometry")
            continue
        height, floor, foot, up, points, faces = got
        rows.append((name, height, foot, faces))
        print(f"{name:26} {str(up):>2} {height:7.2f} {floor:7.2f} {foot:7.2f} {points:7d} {faces:7d}")

    print()
    print("Cost of covering one 175x175 patch, at a spacing that reads as dense:")
    print(f"{'asset':26} {'copies':>7} {'tris/patch':>11} {'x161k placements':>18}")
    for name, height, foot, faces in rows:
        if foot <= 0 or faces <= 0:
            continue
        # Copies needed so the asset's own footprint tiles the patch, which is what "covered" means.
        perSide = max(1, int(round(175.0 / foot)))
        copies = perSide * perSide
        print(f"{name:26} {copies:7d} {copies * faces:11d} {copies * faces * 161270 / 1e9:15.1f} G")

    print()
    print("The billions column is the reason density cannot simply be raised: the replacement geometry is")
    print("instanced once per placement, so triangles multiply by 161,270 for the busiest model.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
