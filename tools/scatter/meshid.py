"""Identify what a captured mesh actually is, from its geometry rather than by inference.

Needed because a coincidence nearly sent this investigation the wrong way: the capture's largest mesh has
2,282,108 triangles and a replacement asset in the mod pack has exactly the same count, which looked like
proof that captures were swallowing replacements. They are not -- rtx_game_capturer.cpp refuses to begin a
capture while replacements are loaded.

So the question stands open: what is a 2.28-million-triangle mesh doing in a capture of a game whose
largest statics are a few thousand triangles? The geometry itself can answer it. A merged batch of distant
statics, terrain, and a single authored model have different signatures:

  bounding box     a merged chunk spans a cell or more; one prop spans metres
  UV range        a batch of separate objects usually has many islands, often outside 0..1
  primvar set     terrain carries per-layer masks and vertex colour; props usually do not
  submesh count   a batch is one mesh built from many originals, so face counts cluster oddly

Also prints the transforms of every instance referencing it, which is the thing run.cmd's heavy-instance
note promised and the runtime does not actually log: instances far apart are distinct placements and the
cost is legitimate, instances at one position are the same object paid for repeatedly.
"""

import argparse
import collections
import os
import sys

from pxr import Usd, UsdGeom, Gf, Sdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--min-triangles", type=int, default=200000)
    ap.add_argument("--top", type=int, default=4)
    args = ap.parse_args()

    stage = Usd.Stage.Open(os.path.abspath(args.stage))
    if not stage:
        raise SystemExit("could not open")

    # Find the heavy meshes under /RootNode/meshes (the definitions, not the instance copies).
    heavy = []
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        path = str(prim.GetPath())
        if not path.startswith("/RootNode/meshes/"):
            continue
        mesh = UsdGeom.Mesh(prim)
        counts = mesh.GetFaceVertexCountsAttr().Get()
        if not counts:
            continue
        tris = sum(max(0, c - 2) for c in counts)
        if tris >= args.min_triangles:
            heavy.append((tris, prim))
    heavy.sort(key=lambda t: -t[0])

    print("%d mesh definitions at or above %s triangles"
          % (len(heavy), "{:,}".format(args.min_triangles)))
    print()

    for tris, prim in heavy[:args.top]:
        mesh = UsdGeom.Mesh(prim)
        points = mesh.GetPointsAttr().Get() or []
        counts = mesh.GetFaceVertexCountsAttr().Get() or []
        name = prim.GetParent().GetName()

        print("=" * 96)
        print("%s   %s triangles, %s points" % (name, "{:,}".format(tris), "{:,}".format(len(points))))
        print("=" * 96)

        # Bounding box in stage units, which tells a batch from a prop.
        if points:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            zs = [p[2] for p in points]
            size = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
            print("  bbox size        %.0f x %.0f x %.0f units" % size)
            # OpenMW: 143 units per metre. A Morrowind exterior cell is 8192 units.
            print("  in metres        %.1f x %.1f x %.1f  (143 units/m)"
                  % (size[0] / 143.0, size[1] / 143.0, size[2] / 143.0))
            print("  in cells         %.2f x %.2f  (8192 units/cell)" % (size[0] / 8192.0, size[1] / 8192.0))

        # Face-count distribution: a batch of quads/tris from many sources looks different from one model.
        dist = collections.Counter(counts)
        print("  face vertex counts %s"
              % ", ".join("%d verts x%s" % (k, "{:,}".format(v)) for k, v in dist.most_common(5)))

        # Primvars are the strongest signal for terrain.
        primvar_names = [p.GetBaseName() for p in UsdGeom.PrimvarsAPI(prim).GetPrimvars()]
        print("  primvars         %s" % (", ".join(primvar_names) if primvar_names else "(none)"))

        # UV range.
        for pv in UsdGeom.PrimvarsAPI(prim).GetPrimvars():
            if "st" not in pv.GetBaseName() and "uv" not in pv.GetBaseName().lower():
                continue
            vals = pv.Get()
            if not vals:
                continue
            us = [v[0] for v in vals]
            vs = [v[1] for v in vals]
            print("  %-16s u %.2f..%.2f   v %.2f..%.2f"
                  % (pv.GetBaseName(), min(us), max(us), min(vs), max(vs)))
            break

        # Material binding names the texture, which usually names the asset.
        from pxr import UsdShade
        binding = UsdShade.MaterialBindingAPI(prim.GetParent())
        bound = binding.GetDirectBinding().GetMaterial() if binding else None
        if not bound or not bound.GetPrim().IsValid():
            binding = UsdShade.MaterialBindingAPI(prim)
            bound = binding.GetDirectBinding().GetMaterial() if binding else None
        if bound and bound.GetPrim().IsValid():
            print("  material         %s" % bound.GetPrim().GetName())
            for shader_prim in Usd.PrimRange(bound.GetPrim()):
                if not shader_prim.IsA(UsdShade.Shader):
                    continue
                for shade_input in UsdShade.Shader(shader_prim).GetInputs():
                    value = shade_input.Get()
                    if isinstance(value, Sdf.AssetPath) and value.path:
                        print("    %-22s %s" % (shade_input.GetBaseName(), value.path))

        # Every instance referencing this definition, with its translation.
        target = str(prim.GetParent().GetPath())
        placements = []
        instances_root = stage.GetPrimAtPath("/RootNode/instances")
        if instances_root:
            for inst in instances_root.GetChildren():
                arc = inst.GetMetadata("references")
                items = (arc.GetAddedOrExplicitItems()
                         if arc and hasattr(arc, "GetAddedOrExplicitItems") else [])
                if not any(str(getattr(i, "primPath", "")) == target for i in items):
                    continue
                xform = UsdGeom.Xformable(inst)
                matrix = xform.GetLocalTransformation()
                t = matrix.ExtractTranslation()
                placements.append((inst.GetName(), t))

        print("  instances        %d" % len(placements))
        if placements:
            for nm, t in placements[:8]:
                print("    %-40s (%.0f, %.0f, %.0f)" % (nm, t[0], t[1], t[2]))
            if len(placements) > 8:
                print("    ... and %d more" % (len(placements) - 8))
            # Are they distinct placements or the same spot?
            unique = {(round(t[0]), round(t[1]), round(t[2])) for _n, t in placements}
            print("  distinct positions %d of %d" % (len(unique), len(placements)))
            if len(unique) == 1:
                print("    ALL AT ONE POSITION -- the same geometry paid for repeatedly")
            else:
                spread = max(max(abs(a[0] - b[0]), abs(a[1] - b[1]))
                             for a in unique for b in unique) if len(unique) > 1 else 0
                print("    spread %.0f units (%.2f cells) -- distinct placements"
                      % (spread, spread / 8192.0))
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
