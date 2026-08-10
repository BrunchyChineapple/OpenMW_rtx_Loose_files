"""Count how many of a capture's material keys the replacement pack can actually address.

The toolkit composites the pack over a capture by matching prim names, so a material replacement only
appears if the capture records the material under the name the pack was authored against. Remix's D3D9
path names a material by its albedo texture hash alone -- LegacyMaterialData::updateCachedHash is
literally colorTextures[0].getImageHash() -- while the API path publishes a richer identity, so an
OpenMW capture and an MGE-XE-authored pack share no material names at all.

This is the before/after measurement for changing what the API path publishes. The figures recorded in
remixscene.cpp are 0 of 254 for an OpenMW capture against 131 of 244 for MGE-XE.

Reads prims through pxr rather than scanning bytes: a .usd crate compresses its token table, so a raw
ASCII scan of the file finds almost none of the prim names (it found 1 of them on the first attempt).

Usage:
    usdpy.cmd matmatch.py <capture.usd>
"""

import os
import re
import sys

from pxr import Usd

PACK_DIR = r"C:\rtxgames\OpenMWRTX"
PACK_LAYERS = ["morrowind_pack.usda", "mod.usda", "NV_MWRTX_demo.usda"]

MAT_RE = re.compile(r"^mat_([0-9A-F]{16})$")


def capture_material_keys(path):
    stage = Usd.Stage.Open(path)
    if stage is None:
        return None
    keys = set()
    for prim in stage.TraverseAll():
        m = MAT_RE.match(prim.GetName())
        if m:
            keys.add(prim.GetName())
    return keys


def pack_material_keys():
    keys = set()
    per_layer = []
    for name in PACK_LAYERS:
        path = os.path.join(PACK_DIR, name)
        if not os.path.isfile(path):
            continue
        before = len(keys)
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        for m in re.finditer(r"mat_[0-9A-F]{16}", text):
            keys.add(m.group(0))
        per_layer.append((name, len(keys) - before))
    return keys, per_layer


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    target = sys.argv[1]
    cap = capture_material_keys(target)
    if cap is None:
        print("could not open %s" % target)
        return 1

    print("capture: %s" % os.path.basename(target))
    print("  distinct mat_ keys: %s" % "{:,}".format(len(cap)))

    pack, per_layer = pack_material_keys()
    for name, added in per_layer:
        print("  pack layer %-24s contributed %s new keys" % (name, "{:,}".format(added)))
    print("  pack distinct mat_ keys: %s" % "{:,}".format(len(pack)))

    hit = sorted(cap & pack)
    print("")
    print("=== MATCHED: %s of %s capture materials are addressable by the pack"
          % ("{:,}".format(len(hit)), "{:,}".format(len(cap))))
    for k in hit[:10]:
        print("    %s" % k)
    if len(hit) > 10:
        print("    ... and %s more" % "{:,}".format(len(hit) - 10))
    return 0


if __name__ == "__main__":
    sys.exit(main())
