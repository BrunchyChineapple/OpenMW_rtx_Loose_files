"""Structural dump of a capture stage: where bindings live and what the prim tree looks like.

Needed because the first attempt at building cut-down variants unbound zero meshes -- the material
binding is evidently not authored on the Mesh prims -- and guessing again would waste another round
trip. This prints the actual hierarchy and the actual relationships.
"""

import argparse
import collections
import os
import sys

from pxr import Usd, UsdGeom, UsdShade, Sdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--sample", type=int, default=3, help="how many example prims to print per type")
    args = ap.parse_args()

    stage = Usd.Stage.Open(os.path.abspath(args.stage))
    if not stage:
        raise SystemExit("could not open")

    print("--- top of the prim tree")
    for prim in stage.GetPseudoRoot().GetChildren():
        kids = list(prim.GetChildren())
        print("  %-40s %-16s %d children" % (prim.GetPath(), prim.GetTypeName(), len(kids)))
        for kid in kids[:4]:
            grandkids = list(kid.GetChildren())
            print("      %-38s %-16s %d children"
                  % (kid.GetPath(), kid.GetTypeName(), len(grandkids)))
            for gk in grandkids[:4]:
                print("          %-34s %-16s" % (gk.GetName(), gk.GetTypeName()))

    print()
    print("--- where material:binding relationships are authored")
    holders = collections.Counter()
    examples = collections.defaultdict(list)
    total_bindings = 0
    for prim in stage.TraverseAll():
        for rel in prim.GetRelationships():
            if "material:binding" not in rel.GetName():
                continue
            total_bindings += 1
            holders[prim.GetTypeName()] += 1
            if len(examples[prim.GetTypeName()]) < args.sample:
                targets = rel.GetTargets()
                examples[prim.GetTypeName()].append(
                    "%s  --%s-->  %s" % (prim.GetPath(), rel.GetName(),
                                         targets[0] if targets else "(none)"))
    print("  %d binding relationships total" % total_bindings)
    for type_name, count in holders.most_common():
        print("  on %-18s %6d" % (type_name or "(untyped)", count))
        for line in examples[type_name]:
            print("      %s" % line)

    print()
    print("--- Shader prims and their asset inputs")
    shaders = [p for p in stage.TraverseAll() if p.IsA(UsdShade.Shader)]
    print("  %d Shader prims" % len(shaders))
    shown = 0
    for prim in shaders:
        shader = UsdShade.Shader(prim)
        assets = []
        for shade_input in shader.GetInputs():
            value = shade_input.Get()
            if isinstance(value, Sdf.AssetPath):
                assets.append("%s=%s" % (shade_input.GetBaseName(), value.path))
        ident = prim.GetAttribute("info:mdl:sourceAsset")
        ident_value = ident.Get() if ident else None
        sub = prim.GetAttribute("info:mdl:sourceAsset:subIdentifier")
        sub_value = sub.Get() if sub else None
        if shown < args.sample:
            print("  %s" % prim.GetPath())
            print("      mdl module     %s" % (ident_value.path if ident_value else "(none)"))
            print("      subIdentifier  %s" % sub_value)
            for a in assets:
                print("      %s" % a)
            shown += 1

    print()
    print("--- Mesh prims: how geometry is carried")
    meshes = [p for p in stage.TraverseAll() if p.IsA(UsdGeom.Mesh)]
    inline = referenced = 0
    for prim in meshes:
        arc = prim.GetMetadata("references")
        items = (arc.GetAddedOrExplicitItems()
                 if arc and hasattr(arc, "GetAddedOrExplicitItems") else [])
        if items:
            referenced += 1
        else:
            inline += 1
    print("  %d Mesh prims: %d carry a reference, %d are inline" % (len(meshes), referenced, inline))
    for prim in meshes[:args.sample]:
        arc = prim.GetMetadata("references")
        items = (arc.GetAddedOrExplicitItems()
                 if arc and hasattr(arc, "GetAddedOrExplicitItems") else [])
        points = UsdGeom.Mesh(prim).GetPointsAttr()
        print("  %s" % prim.GetPath())
        print("      references  %s" % ([i.assetPath for i in items] or "(none)"))
        print("      points      %s authored=%s"
              % (len(points.Get()) if points and points.Get() else 0,
                 points.HasAuthoredValue() if points else False))

    print()
    print("--- extents and purpose")
    with_extent = sum(1 for p in meshes if UsdGeom.Mesh(p).GetExtentAttr().HasAuthoredValue())
    print("  %d of %d meshes have an authored extent" % (with_extent, len(meshes)))
    print("  stage up axis: %s, metersPerUnit: %s"
          % (UsdGeom.GetStageUpAxis(stage), UsdGeom.GetStageMetersPerUnit(stage)))

    return 0


if __name__ == "__main__":
    sys.exit(main())
