"""Do the grass layer's asset references actually resolve? Check both the real path and the symlink path.

The grass went missing in both directions at once: OpenMW's own blades stopped drawing and no replacement
appeared. That combination says Remix did find a replacement for those hashes and used it, and the thing it
used resolved to nothing -- an unresolved reference replaces geometry with emptiness.

The suspect is the relative path. The layer references assets as ../Vibe-Reverse-Engineering/... which is
correct relative to C:\\rtxgames\\OpenMWRTX, but the runtime reaches that directory through a symlink at
rtx-remix\\mods\\OpenMWRTX. If USD anchors the relative path against the symlink location rather than its
target, ../ climbs into rtx-remix\\mods\\ instead of C:\\rtxgames\\, and every asset is missing.

Checking through both paths distinguishes those cases, which a single Test-Path against the real directory
cannot -- that check passed earlier and told me nothing about what the runtime sees.
"""

import sys
from pathlib import Path

from pxr import Sdf, Usd

REAL = Path(r"C:\rtxgames\OpenMWRTX\openmw_grass.usda")
LINK = Path(r"c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\rtx-remix\mods\OpenMWRTX\openmw_grass.usda")


def check(label, path):
    print(f"=== {label}")
    print(f"    {path}")
    if not path.exists():
        print("    layer not reachable by this path")
        return

    layer = Sdf.Layer.FindOrOpen(str(path))
    if layer is None:
        print("    could not open layer")
        return

    total, missing = 0, 0
    for primPath in layer.rootPrims:
        pass

    # Walk every prim spec for reference arcs, since the interesting ones are nested three deep.
    def walk(spec):
        nonlocal total, missing
        for child in spec.nameChildren:
            refs = child.referenceList.prependedItems or child.referenceList.explicitItems
            for ref in refs:
                if not ref.assetPath:
                    continue
                total += 1
                resolved = layer.ComputeAbsolutePath(ref.assetPath)
                exists = Path(resolved).exists()
                if not exists:
                    missing += 1
                mark = "ok " if exists else "MISSING"
                print(f"    {mark} {ref.assetPath}")
                if not exists:
                    print(f"            -> {resolved}")
            walk(child)

    for prim in layer.rootPrims:
        walk(prim)

    print(f"    references: {total}, unresolved: {missing}")
    print()


def main():
    check("through the real directory", REAL)
    check("through the symlink the runtime uses", LINK)
    print("If the second form shows MISSING while the first does not, the relative path is anchored at the")
    print("symlink and has to become absolute.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
