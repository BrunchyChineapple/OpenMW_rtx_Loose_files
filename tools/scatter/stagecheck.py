"""Confirm a composed stage contains what it should and nothing it shouldn't.

Used to validate OpenMWRTX_CaptureOnly.usda before asking for a load: the capture's meshes must be
present, and /RootNode/ScatterBrush and any replacement ref_<guid> prims must be absent. Without this
check a failed load would be ambiguous -- a project that silently failed to resolve its sublayer looks
exactly like a project that loaded cleanly and then died.

Usage:
    usdpy.cmd stagecheck.py <stage.usda>
"""

import sys

from pxr import Usd, UsdGeom


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    stage = Usd.Stage.Open(sys.argv[1])
    if stage is None:
        print("FAIL: stage did not open")
        return 1

    print("stage: %s" % sys.argv[1])
    print("  sublayers:")
    for layer in stage.GetRootLayer().subLayerPaths:
        print("    %s" % layer)

    total = 0
    meshes = 0
    tris = 0
    scatter = 0
    refs = 0

    for prim in stage.TraverseAll():
        total += 1
        path = prim.GetPath().pathString
        if "/RootNode/ScatterBrush" in path:
            scatter += 1
        if prim.GetName().startswith("ref_"):
            refs += 1
        if prim.IsA(UsdGeom.Mesh):
            meshes += 1
            counts = UsdGeom.Mesh(prim).GetFaceVertexCountsAttr().Get()
            if counts:
                tris += sum(max(0, int(c) - 2) for c in counts)

    print("")
    print("  prims total                 %s" % "{:,}".format(total))
    print("  mesh prims                  %s" % "{:,}".format(meshes))
    print("  triangles                   %s" % "{:,}".format(tris))
    print("  ScatterBrush prims          %s" % "{:,}".format(scatter))
    print("  replacement ref_ prims      %s" % "{:,}".format(refs))
    print("")

    ok = total > 1000 and scatter == 0 and refs == 0
    if ok:
        print("  RESULT: capture composed, no scatter, no replacements -- valid isolation test")
    else:
        if total <= 1000:
            print("  RESULT: FAIL -- stage is nearly empty, the capture sublayer did not resolve")
        else:
            print("  RESULT: FAIL -- scatter or replacements still present, not an isolation test")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
