"""Stage-level configuration: render settings, units, camera, and the scene's world extent.

Why this and not more content analysis. Cut-down variants of this capture were measured in the
toolkit: materials unbound, textures reduced from 508 MiB to 55 MiB, geometry de-duplicated from 1786
composed meshes to 576, skeletons off, lights off. Every one of them still cost about 15 GB against
the original's 17. Content is therefore not the cost, and the same MGE-XE room in the same toolkit
sits at 7.5 GB -- so the difference is something global that every variant preserved.

Three candidates, all global and all invisible to the content measurements:

  RenderSettings. The capture authors a /remix_settings prim. If the toolkit applies it, it can size
  caches, grids and sample buffers independently of how much geometry is present.

  Units and up axis. This stage declares metersPerUnit 1.43, which is OpenMW's scene scale rather
  than anything a DCC would write. Anything the renderer sizes in metres is affected.

  World extent. No mesh in the capture has an authored extent, so bounds are computed. If the
  computed scene bounds are enormous -- and this engine runs a 573 m view distance in units where
  one metre is 1.43 -- then whatever is sized by scene extent grows with it.
"""

import argparse
import math
import os
import sys

from pxr import Usd, UsdGeom, Gf, Sdf


def dump_prim_properties(stage, path, label):
    prim = stage.GetPrimAtPath(path)
    print("--- %s (%s)" % (label, path))
    if not prim or not prim.IsValid():
        print("    not present")
        return
    print("    type: %s" % prim.GetTypeName())
    attributes = prim.GetAttributes()
    if not attributes:
        print("    no attributes")
    shown = 0
    for attribute in sorted(attributes, key=lambda a: a.GetName()):
        value = attribute.Get()
        if value is None and not attribute.HasAuthoredValue():
            continue
        text = str(value)
        if len(text) > 90:
            text = text[:87] + "..."
        print("    %-52s %s" % (attribute.GetName(), text))
        shown += 1
    if shown == 0:
        print("    nothing authored")
    for rel in prim.GetRelationships():
        print("    %-52s -> %s" % (rel.GetName(), list(rel.GetTargets())))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--bounds", action="store_true",
                    help="compute the world bounding box (walks all geometry)")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        raise SystemExit("could not open %s" % stage_path)

    print("stage: %s" % stage_path)
    print()
    print("--- stage metadata")
    root = stage.GetRootLayer()
    print("    %-52s %s" % ("upAxis", UsdGeom.GetStageUpAxis(stage)))
    print("    %-52s %s" % ("metersPerUnit", UsdGeom.GetStageMetersPerUnit(stage)))
    print("    %-52s %s" % ("timeCodesPerSecond", stage.GetTimeCodesPerSecond()))
    print("    %-52s %s" % ("startTimeCode / endTimeCode",
                            "%s / %s" % (stage.GetStartTimeCode(), stage.GetEndTimeCode())))
    print("    %-52s %s" % ("defaultPrim", root.defaultPrim))
    for key in sorted(root.GetPrimAtPath("/").ListInfoKeys() if root.GetPrimAtPath("/") else []):
        print("    root info %-42s %s" % (key, root.GetPrimAtPath("/").GetInfo(key)))
    print("    %-52s %s" % ("layer customLayerData", dict(root.customLayerData)))
    print()

    # Everything at the top level that is not the scene graph itself.
    for prim in stage.GetPseudoRoot().GetChildren():
        if prim.GetName() == "RootNode":
            continue
        dump_prim_properties(stage, prim.GetPath(), "top-level prim")
        print()

    # Render settings can also live under /Render by convention.
    for candidate in ("/remix_settings", "/Render", "/RenderSettings"):
        if stage.GetPrimAtPath(candidate):
            dump_prim_properties(stage, candidate, "render settings")
            print()

    # Cameras carry clipping ranges, which are in stage units and can be enormous here.
    print("--- cameras")
    found_camera = False
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdGeom.Camera):
            continue
        found_camera = True
        camera = UsdGeom.Camera(prim)
        clipping = camera.GetClippingRangeAttr().Get()
        print("    %s" % prim.GetPath())
        print("        %-40s %s" % ("clippingRange", clipping))
        print("        %-40s %s" % ("focalLength", camera.GetFocalLengthAttr().Get()))
        print("        %-40s %s" % ("horizontalAperture",
                                    camera.GetHorizontalApertureAttr().Get()))
        if clipping is not None:
            near, far = float(clipping[0]), float(clipping[1])
            mpu = UsdGeom.GetStageMetersPerUnit(stage)
            print("        %-40s near %.3f m, far %.1f m, ratio %.3g"
                  % ("in metres at this stage's scale", near * mpu, far * mpu,
                     (far / near) if near else float("inf")))
    if not found_camera:
        print("    none")
    print()

    print("--- lights (extent-sensitive parameters)")
    count = 0
    worst_radius = 0.0
    for prim in stage.TraverseAll():
        type_name = prim.GetTypeName()
        if type_name not in ("SphereLight", "DistantLight", "DomeLight", "RectLight", "DiskLight",
                             "CylinderLight"):
            continue
        count += 1
        radius = prim.GetAttribute("inputs:radius")
        value = radius.Get() if radius else None
        if value:
            worst_radius = max(worst_radius, float(value))
        if count <= 4:
            intensity = prim.GetAttribute("inputs:intensity")
            print("    %-46s %-14s radius=%s intensity=%s"
                  % (prim.GetName(), type_name, value,
                     intensity.Get() if intensity else None))
    print("    %d light prims, largest authored radius %s" % (count, worst_radius))
    print()

    if args.bounds:
        print("--- world extent (computing, this walks all geometry)")
        cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(),
                                  [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
        box = cache.ComputeWorldBound(stage.GetPseudoRoot())
        aligned = box.ComputeAlignedRange()
        if aligned.IsEmpty():
            print("    EMPTY -- the toolkit has no finite scene bound to work from")
        else:
            minimum = aligned.GetMin()
            maximum = aligned.GetMax()
            size = maximum - minimum
            mpu = UsdGeom.GetStageMetersPerUnit(stage)
            print("    min   %s" % (minimum,))
            print("    max   %s" % (maximum,))
            print("    size  %.1f x %.1f x %.1f units" % (size[0], size[1], size[2]))
            print("    size  %.1f x %.1f x %.1f metres at metersPerUnit=%s"
                  % (size[0] * mpu, size[1] * mpu, size[2] * mpu, mpu))
            for component in (size[0], size[1], size[2]):
                if math.isinf(component) or math.isnan(component):
                    print("    WARNING: a non-finite extent -- anything sized by scene bounds "
                          "cannot be bounded either")
                    break
    return 0


if __name__ == "__main__":
    sys.exit(main())
