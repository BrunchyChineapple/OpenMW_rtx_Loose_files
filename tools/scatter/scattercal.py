"""Calibrate against the painted scatter, which already looks the way the user wants.

The replacement grass reads as tiny isolated stalks while the painted scatter reads as a dense mat. Per-tuft
size alone does not explain that, because the replacements are scaled to the height of the patch they
replace. Density is the likely difference, and the painted scatter is the one authored artefact in this
project known to look correct -- so its numbers are the specification, not my judgement of what looks right.

What is needed to author a cluster that matches:
  * how large one painted tuft actually is in world units, which sets per-copy scale
  * how many tufts per unit of ground area, which sets how many copies a 175x175 patch needs
  * how the painted instances sit relative to the ground, which is the floating question

Reads the PointInstancer data rather than the prototype bounds alone, since the instancer's own scales and
positions are what decide the rendered size.
"""

import collections
from pathlib import Path

from pxr import Usd, UsdGeom, Gf

BAKED = Path(r"C:\rtxgames\OpenMWRTX\mge_scatter_baked.usda")


def protoBound(prim):
    """Bound of a prototype's geometry, in the prototype's own space, from points."""
    rng = Gf.Range3d()
    for d in Usd.PrimRange(prim, Usd.PrimAllPrimsPredicate):
        if not d.IsA(UsdGeom.Mesh):
            continue
        pts = UsdGeom.Mesh(d).GetPointsAttr().Get()
        if not pts:
            continue
        xf = UsdGeom.Xformable(d).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        for p in pts:
            rng.UnionWith(Gf.Vec3d(xf.Transform(Gf.Vec3d(p[0], p[1], p[2]))))
    return rng


def main():
    stage = Usd.Stage.Open(str(BAKED))
    if stage is None:
        print("could not open the baked scatter")
        return 1

    rows = []
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        if not prim.IsA(UsdGeom.PointInstancer):
            continue
        inst = UsdGeom.PointInstancer(prim)

        positions = inst.GetPositionsAttr().Get() or []
        scales = inst.GetScalesAttr().Get()
        indices = inst.GetProtoIndicesAttr().Get() or []
        targets = inst.GetPrototypesRel().GetTargets()
        if not positions or not targets:
            continue

        # Only interested in grass, which is what is being replaced.
        name = prim.GetParent().GetName()
        if "rass" not in name and "escue" not in name and "eed" not in name and "lover" not in name:
            continue

        # Prototype height, so per-instance scale can be turned into a world height.
        protoHeights = []
        for t in targets:
            p = stage.GetPrimAtPath(t)
            if not p:
                protoHeights.append(0.0)
                continue
            r = protoBound(p)
            protoHeights.append(0.0 if r.IsEmpty() else r.GetSize()[2])

        # Mean scale, and the spread of instance positions, which together give density.
        sc = 1.0
        if scales:
            sc = sum(s[2] for s in scales) / float(len(scales))

        xs = [p[0] for p in positions]
        ys = [p[1] for p in positions]
        zs = [p[2] for p in positions]
        area = max(1.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))

        meanProto = sum(protoHeights) / float(len(protoHeights)) if protoHeights else 0.0
        rows.append((name, len(positions), meanProto, sc, meanProto * sc, area,
                     len(positions) / area * 175.0 * 175.0, max(zs) - min(zs)))

    if not rows:
        print("found no grass point instancers")
        return 1

    rows.sort(key=lambda r: -r[1])
    print(f"{'prototype group':34} {'inst':>6} {'protoH':>7} {'scale':>6} {'worldH':>7} "
          f"{'per 175sq':>9}")
    for name, n, ph, sc, wh, area, per175, zspread in rows[:18]:
        print(f"{name[:34]:34} {n:6d} {ph:7.2f} {sc:6.3f} {wh:7.2f} {per175:9.1f}")

    tot = sum(r[1] for r in rows)
    wh = [r[4] for r in rows if r[4] > 0]
    per = [r[6] for r in rows]
    print()
    print(f"grass instancers: {len(rows)}, instances: {tot}")
    if wh:
        print(f"world height of one painted tuft: min {min(wh):.1f}, mean {sum(wh)/len(wh):.1f}, "
              f"max {max(wh):.1f} units")
    if per:
        print(f"instances per 175x175 patch of ground: min {min(per):.1f}, "
              f"mean {sum(per)/len(per):.1f}, max {max(per):.1f}")
    print()
    print("The per-patch figure is what a replacement needs to reproduce: one tuft in a 175x175 patch is")
    print("the sparse look; that many tufts is the painted look.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
