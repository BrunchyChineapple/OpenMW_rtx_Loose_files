"""Verify every grass instancer as the runtime will resolve it: planted, upright, covering, sharing geometry.

Reads the same harvested manifest the generator does, so verification cannot drift out of step with generation
by checking a stale hand-written list. Reproduces the runtime's own composition rather than the generator's
arithmetic, so a mistake in either shows up. From rtx_mod_usd.cpp, UsdMod::Impl::processPointInstancer:

    instancerToObject = xformCache.ComputeRelativeTransform(instancer, rootPrim)
    instanceToObject  = scale * rotate * translate * instancerToObject
    instancesToObject[i] = instanceToObject[i] * replacementToObject

with rootPrim the mesh_<hash> prim, and replacementToObject from processPrim as the geometry prim's transform
relative to args.rootPrim.GetParent() -- the Prototypes scope, since rootPrim is swapped to the prototype during
the recursion. Those are Gf matrices in the runtime too, so the ordering here matches rather than resembles.

Bounds come from points by hand, not UsdGeom.BBoxCache: /RootNode is an over, USD reports a prim as undefined
when any ancestor lacks a defining specifier, and BBoxCache traverses with a predicate that requires IsDefined.
It therefore calls healthy geometry empty. Remix filters on IsActive alone and sees it.
"""

import json
from pathlib import Path

from pxr import Usd, UsdGeom, Gf

MOD = r"c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\mods\OpenMWRTX\mod.usda"
MANIFEST = Path(__file__).with_name("grasshashes.json")

# Measured from the groundcover plugins against LAND heights. See grassground.py.
GROUND_Z = -23.00


def instance_matrices(cache, instancer, root):
    api = UsdGeom.PointInstancer(instancer)
    positions = api.GetPositionsAttr().Get() or []
    scales = api.GetScalesAttr().Get() or []
    orientations = api.GetOrientationsAttr().Get() or []
    instancerToObject = Gf.Matrix4d(cache.ComputeRelativeTransform(instancer, root)[0])

    mats = []
    for i, p in enumerate(positions):
        S = Gf.Matrix4d(1.0)
        if i < len(scales):
            S.SetScale(Gf.Vec3d(scales[i][0], scales[i][1], scales[i][2]))
        R = Gf.Matrix4d(1.0)
        if i < len(orientations):
            q = orientations[i]
            im = q.GetImaginary()
            R.SetRotate(Gf.Quatd(float(q.GetReal()),
                                 Gf.Vec3d(float(im[0]), float(im[1]), float(im[2]))))
        T = Gf.Matrix4d(1.0)
        T.SetTranslate(Gf.Vec3d(p[0], p[1], p[2]))
        mats.append(S * R * T * instancerToObject)
    return mats


def main():
    stage = Usd.Stage.Open(MOD)
    if stage is None:
        print("could not open the mod stage")
        return 1

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())

    print(f"{'model':24} {'region':16} {'inst':>5} {'geom':>6} {'floor':>7} {'height':>7} "
            f"{'want':>7} {'foot':>6} {'patch':>6}  verdict")
    checked = bad = absent = 0
    sharedTris = 0

    for h, entry in sorted(manifest.items(), key=lambda kv: -kv[1].get("placements", 0)):
        root = stage.GetPrimAtPath(f"/RootNode/meshes/mesh_{h}")
        if not root:
            # Deliberately unpaired models (a rock, a deferred region) simply have no override.
            absent += 1
            continue

        instancer = stage.GetPrimAtPath(root.GetPath().AppendChild("instances"))
        if not instancer or not instancer.IsA(UsdGeom.PointInstancer):
            print(f"{entry['model'][:24]:24} {entry['region'][:16]:16} no PointInstancer -- "
                  f"geometry would not be shared")
            bad += 1
            continue

        mats = instance_matrices(cache, instancer, root)
        protoScope = stage.GetPrimAtPath(instancer.GetPath().AppendChild("Prototypes"))
        rng = Gf.Range3d()
        tris = 0
        for d in Usd.PrimRange(protoScope, Usd.PrimAllPrimsPredicate):
            if not d.IsA(UsdGeom.Mesh):
                continue
            mesh = UsdGeom.Mesh(d)
            pts = mesh.GetPointsAttr().Get()
            if not pts:
                continue
            tris += sum(max(0, c - 2) for c in (mesh.GetFaceVertexCountsAttr().Get() or []))
            toProto = Gf.Matrix4d(cache.ComputeRelativeTransform(d, protoScope)[0])
            for m in mats:
                full = toProto * m
                for p in pts:
                    rng.UnionWith(Gf.Vec3d(full.Transform(Gf.Vec3d(p[0], p[1], p[2]))))

        checked += 1
        if rng.IsEmpty():
            print(f"{entry['model'][:24]:24} {entry['region'][:16]:16} {len(mats):5d} "
                  f"no geometry reachable")
            bad += 1
            continue

        sharedTris += tris
        size = rng.GetSize()
        floor, height, foot = rng.GetMin()[2], size[2], max(size[0], size[1])
        patchFoot = max(entry["extentX"], entry["extentY"])
        wantHeight = entry["baseZ"] + entry["height"] - GROUND_Z

        notes = []
        if abs(floor - GROUND_Z) > 4.0:
            notes.append("FLOATING" if floor > GROUND_Z else "BURIED")
        if height < 8.0:
            notes.append("FLAT")
        # Well short of the original reads as mown; this is what height-aware asset choice is for.
        if height < wantHeight * 0.5:
            notes.append("TOO SHORT")
        if foot < patchFoot * 0.55 and patchFoot > 40.0:
            notes.append("SPARSE")
        verdict = ", ".join(notes) if notes else "ok"
        if notes:
            bad += 1

        print(f"{entry['model'][:24]:24} {entry['region'][:16]:16} {len(mats):5d} {tris:6d} "
              f"{floor:7.2f} {height:7.1f} {wantHeight:7.1f} {foot:6.0f} {patchFoot:6.0f}  {verdict}")

    print()
    print(f"{checked - bad} of {checked} planted, upright, covering and sharing one prototype; "
          f"{sharedTris:,} triangles of geometry")
    if absent:
        # Expected for anything grasslayer.py deliberately skips -- currently just rem_al_rock, which is a
        # boulder rather than a plant.
        print(f"{absent} harvested model(s) have no override, which is expected for whatever the generator "
              f"deliberately skips")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
