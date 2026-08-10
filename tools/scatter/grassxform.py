"""Reproduce the exact transform the runtime will use for each grass replacement.

The replacements render small and floating, while the authored numbers say they should match the blade they
replace. One of those is wrong, and guessing between them costs a run each time. So instead of measuring what
I intended, this measures what the runtime will actually compute.

From rtx_mod_usd.cpp, UsdMod::Impl::processPrim:

    localToRoot = args.xformCache.ComputeRelativeTransform(prim, args.rootPrim.GetParent(), &unused)

where prim is the geometry prim and rootPrim is the mesh_<hash> prim, so the ancestor is /RootNode/meshes.
That matrix becomes AssetReplacement's replacementToObject, applied to the geometry in the space of the mesh
being replaced. Reproducing that call exactly -- same function, same ancestor -- is the only way to know
whether our xformOps survive the over chain, since UsdGeomXformCache reads xformOps through UsdGeomXformable
and the ancestors here are untyped overs.

Compares the result against the blade extents the engine logged, which is the space the replacement lands in.
"""

from pxr import Usd, UsdGeom, Gf

MOD = r"c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\mods\OpenMWRTX\mod.usda"

# From the engine's own [Remix grass] log lines: hash -> (name, extentX, extentY, height, base z)
BLADES = {
    "86EFCBA62B6667B8": ("rem_bc_grass_01", 175.311, 175.311, 53.468, -24.7699),
    "3B853C24319FBE59": ("rem_bc_grass_02", 20.2506, 19.53, 38.3398, -27.7311),
    "992D685B3CD118FC": ("rem_bc_grass_03", 110.142, 115.912, 106.148, -31.5047),
    "D9DB0F62DAE9BC80": ("rem_ai_grass_01", 190.47, 194.373, 47.9783, -22.1201),
    "B18573DEFD3C212A": ("rem_ai_grass_01b", 181.4, 185.117, 45.6937, -22.0096),
    "78DEF2A699DD90E0": ("rem_ai_grass_01b/2", 20.9442, 18.4178, 33.5232, -23.8311),
    "B835B2CC1637FFB8": ("rem_ai_grass_01c", 181.4, 185.117, 45.6937, -22.0096),
    "C0F3FD7BBDD79264": ("rem_wg_grass_03", 34.0, 43.0, 27.2477, -35.4379),
    "A2970D350CA43C2F": ("rem_wg_grass_04", 58.0, 62.0, 29.6491, -35.892),
}


def main():
    stage = Usd.Stage.Open(MOD)
    if stage is None:
        print("could not open the mod stage")
        return 1

    cache = UsdGeom.XformCache(Usd.TimeCode.Default())

    print(f"{'asset':20} {'height':>7} {'want':>7} {'base z':>8} {'want':>8} "
          f"{'footX':>7} {'want':>7}  verdict")
    for h, (name, wx, wy, wh, wb) in BLADES.items():
        root = stage.GetPrimAtPath(f"/RootNode/meshes/mesh_{h}")
        if not root:
            print(f"{name:20} mesh prim absent")
            continue
        ancestor = root.GetParent()

        rng = Gf.Range3d()
        found = 0
        for d in Usd.PrimRange(root, Usd.PrimAllPrimsPredicate):
            if not d.IsA(UsdGeom.Mesh):
                continue
            pts = UsdGeom.Mesh(d).GetPointsAttr().Get()
            if not pts:
                continue
            found += 1
            # The runtime's own call, on the geometry prim, relative to /RootNode/meshes.
            m = cache.ComputeRelativeTransform(d, ancestor)[0]
            for p in pts:
                rng.UnionWith(Gf.Vec3d(m.Transform(Gf.Vec3d(p[0], p[1], p[2]))))

        if found == 0 or rng.IsEmpty():
            print(f"{name:20} no geometry reachable")
            continue

        size = rng.GetSize()
        height, base, footX = size[2], rng.GetMin()[2], size[0]

        notes = []
        if height < wh * 0.5:
            notes.append("TOO SHORT")
        if height > wh * 1.6:
            notes.append("TOO TALL")
        if abs(base - wb) > 6.0:
            notes.append("FLOATING" if base > wb else "BURIED")
        verdict = ", ".join(notes) if notes else "matches the blade"

        print(f"{name:20} {height:7.2f} {wh:7.2f} {base:8.2f} {wb:8.2f} "
              f"{footX:7.1f} {wx:7.1f}  {verdict}")

    print()
    print("This is the transform the runtime applies. If these match the blade and the game still disagrees,")
    print("the fault is not in the transform and the blade figures themselves need re-checking.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
