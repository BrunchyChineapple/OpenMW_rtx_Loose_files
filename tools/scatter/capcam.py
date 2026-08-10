"""Check whether a capture carries the camera prim the toolkit restores the view from.

The older toolkit's EventCapturePerspToPerspCore._set_perspective_camera copies the capture's camera
onto /OmniverseKit_Persp, and looks for it at /RootNode/cameras/Camera, falling back to the legacy
/RootNode/Camera. The whole copy is wrapped in contextlib.suppress(Exception), so if the prim is
absent -- or if its transform is authored in a form the extraction does not handle -- the copy fails
silently and the viewport keeps Kit's default camera at the world origin. That presents as a view
that appears extremely zoomed in.

Also reports the xformOp the camera uses, because the old code only handles xformOp:translate and
xformOp:transform and leaves `translate` unbound for anything else, which raises UnboundLocalError
into that same suppressed block.

Usage:
    usdpy.cmd capcam.py <capture.usd> [more captures...]
"""

import os
import sys

from pxr import Usd

CANDIDATES = [
    "/RootNode/cameras/Camera",  # CAPTURED_CAMERA
    "/RootNode/Camera",          # ROOTNODE_CAMERA, legacy
]


def report(path):
    print("capture: %s" % os.path.basename(path))
    stage = Usd.Stage.Open(path)
    if stage is None:
        print("  could not open")
        return

    found_any = False
    for candidate in CANDIDATES:
        prim = stage.GetPrimAtPath(candidate)
        if not prim or not prim.IsValid():
            print("  %-28s ABSENT" % candidate)
            continue
        found_any = True
        print("  %-28s present  (type %s)" % (candidate, prim.GetTypeName()))
        names = [a.GetName() for a in prim.GetAttributes() if a.GetName().startswith("xformOp")]
        print("        xformOps: %s" % (", ".join(names) if names else "(none)"))
        handled = any(n in ("xformOp:translate", "xformOp:transform") for n in names)
        print("        old-build transform extraction handles this: %s" % handled)
        order = prim.GetAttribute("xformOpOrder")
        if order:
            print("        xformOpOrder: %s" % (order.Get(),))

    if not found_any:
        print("  RESULT: no capture camera prim -> the old build's copy cannot succeed")
    print("")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    for p in sys.argv[1:]:
        report(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
