"""Measure every scatter grass asset from its geometry: which way is up, and how big is it.

The generator currently treats the SM_Detail_Grass Nettle set as Y-up and rotates it 90 degrees about X,
while treating the Grass set as Z-up. That split came from folder convention, not measurement, and
FescueMedium reports upAxis Z with a bound that is wider than it is tall -- so the assumption needs checking
against the geometry before another run is spent on it.

Trusting the metadata is not an option: stage upAxis and metersPerUnit disagree with each other across this
kit, and a wrong guess here is invisible in the file and obvious in game, as grass lying on its side.

So this measures the points directly. The tall axis is whichever extent dominates for an upright plant, and
comparing that against the declared upAxis says whether a rotation is needed at all.
"""

from pathlib import Path

from pxr import Usd, UsdGeom, Gf

KIT = Path(r"C:\rtxgames\Vibe-Reverse-Engineering\ScatterKit\EManMorrowind_RTX")

ASSETS = [
    KIT / "assets/models/seyda/SM_Detail_Grass/NettleGroundCover.usd",
    KIT / "assets/models/seyda/SM_Detail_Grass/NettleTall.usd",
    KIT / "assets/models/seyda/SM_Detail_Grass/NettleMedium.usd",
    KIT / "02_meshes/03_vegetation/Grass/FescueMedium.usd",
    KIT / "02_meshes/03_vegetation/Grass/FescueShort.usd",
    KIT / "02_meshes/03_vegetation/Grass/SeedHeads.usd",
    KIT / "02_meshes/03_vegetation/Grass/FluffyFescueMedium.usd",
    KIT / "02_meshes/03_vegetation/Grass/FluffyFescueShort.usd",
]


def measure(path):
    """Bound of every mesh in the asset, in the asset's own space, from points."""
    stage = Usd.Stage.Open(str(path))
    if stage is None:
        return None

    rng = Gf.Range3d()
    points = 0
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        pts = mesh.GetPointsAttr().Get()
        if not pts:
            continue
        # Local-to-world inside the asset, so nested Xforms in the kit are respected.
        xf = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        for p in pts:
            rng.UnionWith(Gf.Vec3d(xf.Transform(Gf.Vec3d(p[0], p[1], p[2]))))
        points += len(pts)

    up = UsdGeom.GetStageUpAxis(stage)
    mpu = UsdGeom.GetStageMetersPerUnit(stage)
    return rng, points, up, mpu


def main():
    print(f"{'asset':26} {'up':>3} {'mpu':>6} {'points':>7}   "
          f"{'X':>7} {'Y':>7} {'Z':>7}   tall  {'floor':>8}")
    for path in ASSETS:
        got = measure(path)
        if got is None:
            print(f"{path.name:26} could not open")
            continue
        rng, points, up, mpu = got
        if rng.IsEmpty():
            print(f"{path.name:26} no points")
            continue
        size = rng.GetSize()
        dims = {"X": size[0], "Y": size[1], "Z": size[2]}
        tall = max(dims, key=dims.get)
        # Floor along the tall axis: how far the plant sits below its own origin.
        floor = rng.GetMin()["XYZ".index(tall)]
        print(f"{path.name:26} {up:>3} {mpu:6.3f} {points:7d}   "
              f"{size[0]:7.2f} {size[1]:7.2f} {size[2]:7.2f}   {tall:4}  {floor:8.2f}")

    print()
    print("A tall axis of Z with upAxis Z needs no rotation. A tall axis of Y needs the 90 degree X turn.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
