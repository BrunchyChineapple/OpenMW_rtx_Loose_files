"""Compare a capture's camera against the project's saved viewport camera.

On project open the viewport is restored from customLayerData/cameraSettings, and then the capture layer
import fires EventCapturePerspToPersp, which copies the capture's own camera onto /OmniverseKit_Persp.
So whatever the capture says is what the view ends up being. If that transform disagrees with the saved
one -- in position or in scale -- the view lands somewhere unintended, which is what a first-open that
looks buried in the floor suggests.

Reports the capture's camera translation, its metersPerUnit, and its focal length / aperture, so a scale
mismatch or a telephoto FOV can be told apart from a genuine position difference.

Usage:
    usdpy.cmd camcheck.py <capture.usd> [more...]
"""

import os
import sys

from pxr import Gf, Usd, UsdGeom


def report(path):
    stage = Usd.Stage.Open(path)
    if stage is None:
        print("%s: could not open" % os.path.basename(path))
        return

    print("capture: %s" % os.path.basename(path))
    print("  metersPerUnit : %s" % UsdGeom.GetStageMetersPerUnit(stage))
    print("  upAxis        : %s" % UsdGeom.GetStageUpAxis(stage))

    prim = stage.GetPrimAtPath("/RootNode/cameras/Camera")
    if not prim or not prim.IsValid():
        print("  no /RootNode/cameras/Camera")
        return

    attr = prim.GetAttribute("xformOp:transform")
    if attr and attr.Get() is not None:
        m = attr.Get()
        if not isinstance(m, Gf.Matrix4d):
            m = Gf.Matrix4d(*m)
        t = m.ExtractTranslation()
        print("  translation   : (%.3f, %.3f, %.3f)" % (t[0], t[1], t[2]))
        print("  |translation| : %.3f   <- the old build used this as centerOfInterest distance" % t.GetLength())
        # Row scale tells us whether the transform also carries a scale factor.
        for i, label in enumerate(("x", "y", "z")):
            row = Gf.Vec3d(m[i][0], m[i][1], m[i][2])
            print("  %s axis length : %.6f" % (label, row.GetLength()))
    else:
        names = [a.GetName() for a in prim.GetAttributes() if a.GetName().startswith("xformOp")]
        print("  no xformOp:transform; xformOps present: %s" % (", ".join(names) or "(none)"))

    cam = UsdGeom.Camera(prim)
    if cam:
        for name in ("focalLength", "horizontalAperture", "verticalAperture", "clippingRange"):
            a = prim.GetAttribute(name)
            if a and a.Get() is not None:
                print("  %-18s: %s" % (name, a.Get()))
    print("")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    for p in sys.argv[1:]:
        report(p)
    print("project saved Perspective camera, for comparison:")
    print("  position (181.078, 913.627, 333.426)   target (557.203, 659.497, 298.090)")
    print("  project metersPerUnit 1.4299999475479126")
    return 0


if __name__ == "__main__":
    sys.exit(main())
