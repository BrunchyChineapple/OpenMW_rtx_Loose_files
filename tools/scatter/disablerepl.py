"""Deactivate specific hash-keyed replacements in the project's replacement layer, as a test.

Why: a Seyda Neen capture exhausts system memory in the toolkit while a six-cell Balmora capture
opens at 8.5 GB. The captures are comparable (484.8 MiB vs 456.4 MiB of own geometry, both composing
at ~1.0x). What differs is the replacement geometry each pulls in: 10,156,287 triangles against
479,243. This deactivates exactly those five replacements so the difference can be confirmed before
anyone changes an asset.

`active = false` on the ref_<guid> Xform prunes that prim and its subtree from composition, so the
referenced asset is never opened. The captured mesh underneath is untouched and still draws, which is
what makes this a clean A/B rather than a hole in the scene.

Text insertion rather than the USD API on purpose: layer.Save() rewrites the whole 1.27 MB authored
file and reformats it. This touches five lines and leaves everything else byte-identical.

Usage:
    usdpy.cmd disablerepl.py            # apply, then verify
    usdpy.cmd disablerepl.py --verify   # verify only
"""

import os
import re
import sys

LAYER = r"C:\rtxgames\OpenMWRTX\morrowind_pack.usda"

# hash -> the asset its replacement is expected to reference, used to confirm the right block was found.
TARGETS = {
    "9D5F143724D5347D": "Netvies_1_1.usd",
    "E7F6C7517D96770A": "double.usd",
    "F9A65F7697062DAE": "2double.usd",
    "5D27371929E83CD0": "benttree.usd",
    "9755A738EC466E51": "Sapling1.usd",
}


def apply_edits(text):
    """Insert `active = false` into each target's ref_<guid> metadata block."""
    edits = []
    for mesh_hash, expected_asset in sorted(TARGETS.items()):
        anchor = 'over "mesh_%s"' % mesh_hash
        at = text.find(anchor)
        if at < 0:
            edits.append((mesh_hash, "NOT FOUND: %s" % anchor))
            continue

        # The replacement is the first ref_<guid> Xform declared inside this override.
        m = re.compile(r'def Xform "ref_[0-9a-f]+"\s*\(\r?\n').search(text, at)
        if m is None:
            edits.append((mesh_hash, "no ref_ Xform found after anchor"))
            continue

        block = text[m.end():m.end() + 600]

        if expected_asset not in block:
            edits.append((mesh_hash, "expected %s in block, not present -- skipped" % expected_asset))
            continue

        if re.match(r'\s*active\s*=', block):
            edits.append((mesh_hash, "already has active metadata -- skipped"))
            continue

        # Match the indentation of the line that follows, so the file keeps its shape.
        indent_match = re.match(r'([ \t]+)', block)
        indent = indent_match.group(1) if indent_match else "    "

        insertion = "%sactive = false\n" % indent
        text = text[:m.end()] + insertion + text[m.end():]
        edits.append((mesh_hash, "deactivated (%s)" % expected_asset))

    return text, edits


def verify():
    """Confirm the layer still parses and the target prims are inactive."""
    from pxr import Sdf

    layer = Sdf.Layer.FindOrOpen(LAYER)
    if layer is None:
        print("  FAIL: layer did not open")
        return False

    ok = True
    for mesh_hash, expected_asset in sorted(TARGETS.items()):
        spec = layer.GetPrimAtPath("/RootNode/meshes/mesh_%s" % mesh_hash)
        if spec is None:
            print("  FAIL mesh_%s: prim spec missing" % mesh_hash)
            ok = False
            continue

        found = False
        for child in spec.nameChildren:
            if not child.name.startswith("ref_"):
                continue
            refs = [i.assetPath for i in child.referenceList.GetAppliedItems() if i.assetPath]
            if not any(expected_asset in r for r in refs):
                continue
            found = True
            state = "inactive" if (child.HasInfo("active") and child.active is False) else "ACTIVE"
            print("  mesh_%s  %-16s %s" % (mesh_hash, expected_asset, state))
            if state != "inactive":
                ok = False
        if not found:
            print("  FAIL mesh_%s: no child referencing %s" % (mesh_hash, expected_asset))
            ok = False

    return ok


def main():
    if not os.path.isfile(LAYER):
        print("no such layer: %s" % LAYER)
        return 1

    if "--verify" not in sys.argv:
        with open(LAYER, "r", encoding="utf-8") as handle:
            original = handle.read()

        updated, edits = apply_edits(original)

        print("=== edits")
        for mesh_hash, note in edits:
            print("  mesh_%s  %s" % (mesh_hash, note))

        changed = sum(1 for _, n in edits if n.startswith("deactivated"))
        print("")
        print("  applied %d of %d" % (changed, len(TARGETS)))

        if changed:
            with open(LAYER, "w", encoding="utf-8", newline="") as handle:
                handle.write(updated)
            print("  wrote %s (%d -> %d bytes)" % (LAYER, len(original), len(updated)))

    print("")
    print("=== verify (reading the layer back)")
    ok = verify()
    print("")
    print("  RESULT: %s" % ("all five deactivated" if ok else "NOT all deactivated -- see above"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
