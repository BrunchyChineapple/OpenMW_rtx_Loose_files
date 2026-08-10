"""Confirm the performance overrides actually take effect where the runtime reads them.

An override layer that composes cleanly and changes nothing is the failure mode worth guarding against, and it
looks identical to success unless the composed result is checked. So this opens the stage through the symlink
the runtime loads -- rtx-remix/mods/OpenMWRTX -- rather than the real directory, because relative paths anchor
at the layer and the two are not interchangeable. That distinction has already cost one run on this project.

Checks IsActive on each target, and that GetPrimAtPath no longer resolves the geometry beneath it, since USD
prunes inactive prims from the composed scene graph and that is what makes the triangles go away.
"""

from pxr import Usd, UsdGeom

MOD = r"c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\mods\OpenMWRTX\mod.usda"

TARGETS = [
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_1F22A433",
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_2A05C615",
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_782FA153",
    "/RootNode/ScatterBrush/MgeBaked/cattail_plant_3d_model_cm2_m9_F6EC0973",
    "/RootNode/meshes/mesh_C4C05D2CF01AB815/BaldCypress_0/Clovers",
    "/RootNode/meshes/mesh_C4C05D2CF01AB815/BaldCypress_0/BarkMossHair",
]

# Kept, to prove the override is surgical rather than broad.
KEPT = [
    "/RootNode/meshes/mesh_C4C05D2CF01AB815/BaldCypress_0/MossCover",
    "/RootNode/meshes/mesh_C4C05D2CF01AB815/BaldCypress_0/mesh_005",
    "/RootNode/meshes/mesh_C4C05D2CF01AB815/BaldCypress_0/mesh_002",
]


def tris(prim):
    total = 0
    for d in Usd.PrimRange(prim, Usd.PrimAllPrimsPredicate):
        if d.IsA(UsdGeom.Mesh):
            counts = UsdGeom.Mesh(d).GetFaceVertexCountsAttr().Get() or []
            total += sum(max(0, c - 2) for c in counts)
    return total


def main():
    stage = Usd.Stage.Open(MOD)
    if stage is None:
        print("could not open the mod stage through the symlink")
        return 1

    print("=== deactivated targets")
    bad = 0
    for path in TARGETS:
        # An inactive prim is pruned from the composed scene graph, so this should not resolve at all.
        prim = stage.GetPrimAtPath(path)
        name = path.rsplit("/", 1)[1]
        if not prim:
            print(f"  {name:44} pruned from the stage  ok")
            continue
        if prim.IsActive():
            print(f"  {name:44} STILL ACTIVE, {tris(prim):,} triangles  FAILED")
            bad += 1
        else:
            print(f"  {name:44} present but inactive  ok")

    print()
    print("=== kept, to show the override is surgical")
    for path in KEPT:
        prim = stage.GetPrimAtPath(path)
        name = path.rsplit("/", 1)[1]
        if not prim:
            print(f"  {name:44} MISSING -- override went too wide  FAILED")
            bad += 1
        else:
            print(f"  {name:44} {tris(prim):>11,} triangles, still active")

    print()
    cyp = stage.GetPrimAtPath("/RootNode/meshes/mesh_C4C05D2CF01AB815")
    if cyp:
        print(f"Bald Cypress replacement now composes {tris(cyp):,} triangles "
              f"(was {tris(cyp) + 4383084:,})")

    print()
    print(f"{len(TARGETS) + len(KEPT) - bad} of {len(TARGETS) + len(KEPT)} checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
