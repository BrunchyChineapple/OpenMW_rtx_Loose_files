"""Separate a capture directory's live assets from the ones no stage can reach.

Why this exists. A Remix capture writes its stage to a file named after rtx.captureName, so a second
capture with the same name overwrites the first stage -- but textures/, meshes/, materials/,
skeletons/ and lights/ are shared across captures and are only ever added to. The result is a
directory that grows without bound, where most of the contents are unreachable: the stage that named
them is gone, so no amount of loading can ever pull them in on purpose.

Measured on this project: two live stages referencing 592 MiB between them, sitting in a directory
holding 3451 MiB. 2859 MiB, 83%, belonged to captures that no longer have a stage.

That is a disk-space problem for certain. Whether it is also a memory problem depends on something
not visible from here -- whether the toolkit loads the stage's reference closure or walks the
directory. This tool is how that gets settled: move the unreachable files aside, load the same
capture, and compare. If the footprint does not change, the toolkit follows references and this was
only about disk. If it drops, the directory scan is the answer.

Moves rather than deletes, into a sibling directory, so the whole thing is one rename to undo.

    python capprune.py <capture-dir>                 report only, changes nothing
    python capprune.py <capture-dir> --apply         move unreachable files aside
    python capprune.py <capture-dir> --restore       put them all back
"""

import argparse
import collections
import os
import shutil
import sys

from pxr import Usd, UsdShade, Sdf

# Subdirectories holding shared assets. thumbs/ is left alone: it is small, and it is the toolkit's
# own UI cache rather than capture output.
ASSET_DIRS = ("textures", "meshes", "materials", "skeletons", "lights")

# Extensions kept regardless of whether a reference to them was found.
#
# A belt to the reference walk's braces. MDL modules are shared by every material in the capture, are
# a few kilobytes each, and are named through a channel that is easy to overlook -- which is exactly
# what happened: they were moved out, and the toolkit then could not compile a single material. The
# saving from moving files this small is nil and the cost of getting it wrong is a broken capture, so
# they are never candidates.
ALWAYS_KEEP = {".mdl"}

# The holding directory is a *sibling* of the capture directory, never a child of it.
#
# This matters for the experiment rather than for tidiness. The thing being tested is whether the
# toolkit loads the stage's reference closure or walks the capture directory, and a holding folder
# nested inside that directory would be found by the walk -- so the test would show no change and the
# wrong conclusion would follow. Outside, the two hypotheses give different answers.
ORPHAN_DIRNAME = "captures_unreferenced"


def holding_dir(capture_dir, override=None):
    if override:
        return os.path.abspath(override)
    parent = os.path.dirname(os.path.normpath(capture_dir))
    return os.path.join(parent, ORPHAN_DIRNAME)


def stage_files(capture_dir):
    out = []
    for name in sorted(os.listdir(capture_dir)):
        if os.path.splitext(name)[1].lower() in (".usd", ".usda", ".usdc"):
            full = os.path.join(capture_dir, name)
            if os.path.isfile(full):
                out.append(full)
    return out


def referenced_by(stage_path):
    """Every existing file this stage pulls in, as absolute normalised paths."""
    found = set()
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        print("  WARNING: could not open %s -- treating it as referencing nothing"
              % os.path.basename(stage_path))
        return found
    root = stage.GetRootLayer()

    def note(asset_path, layer=None):
        if not asset_path:
            return
        base = layer or root
        found.add(os.path.normpath(base.ComputeAbsolutePath(asset_path)))

    def note_value(value, layer=None):
        """Record any asset path in an attribute value, including inside an array."""
        if isinstance(value, Sdf.AssetPath):
            note(value.resolvedPath or value.path, layer)
        elif isinstance(value, (list, tuple)):
            for item in value:
                note_value(item, layer)
        elif type(value).__name__ == "AssetPathArray":
            for item in value:
                note_value(item, layer)

    for prim in stage.TraverseAll():
        for key in ("references", "payload"):
            arc = prim.GetMetadata(key)
            if not arc:
                continue
            items = arc.GetAddedOrExplicitItems() if hasattr(arc, "GetAddedOrExplicitItems") else []
            stack = prim.GetPrimStack()
            layer = stack[0].layer if stack else None
            for item in items:
                note(getattr(item, "assetPath", None), layer)

        # Every attribute, not only UsdShade inputs.
        #
        # This started as a walk of Shader inputs, which found the textures and looked complete. It was
        # not: a Shader names its MDL module through info:mdl:sourceAsset, which is an attribute rather
        # than an input, so all five AperturePBR_*.mdl modules were classed as unreachable and moved
        # out. The toolkit then failed to compile any material in the capture -- "could not find module
        # '::.::AperturePBR_Opacity'". Asking for every asset-valued attribute costs nothing and cannot
        # miss a category this way.
        for attribute in prim.GetAttributes():
            type_name = attribute.GetTypeName()
            if type_name not in (Sdf.ValueTypeNames.Asset, Sdf.ValueTypeNames.AssetArray):
                continue
            note_value(attribute.Get())

    for layer in stage.GetUsedLayers():
        if layer.realPath:
            found.add(os.path.normpath(layer.realPath))

    # A referenced .usd may itself name a texture or a material, so follow one level of those.
    extra = set()
    for path in list(found):
        if os.path.splitext(path)[1].lower() not in (".usd", ".usda", ".usdc"):
            continue
        if os.path.normpath(path) == os.path.normpath(stage_path):
            continue
        try:
            sub = Usd.Stage.Open(path)
        except Exception:
            continue
        if not sub:
            continue
        sub_root = sub.GetRootLayer()
        for prim in sub.TraverseAll():
            for attribute in prim.GetAttributes():
                type_name = attribute.GetTypeName()
                if type_name not in (Sdf.ValueTypeNames.Asset, Sdf.ValueTypeNames.AssetArray):
                    continue
                value = attribute.Get()
                candidates = value if isinstance(value, (list, tuple)) else [value]
                try:
                    candidates = list(value)
                except TypeError:
                    candidates = [value]
                for item in candidates:
                    if isinstance(item, Sdf.AssetPath):
                        target = item.resolvedPath or item.path
                        if target:
                            extra.add(os.path.normpath(sub_root.ComputeAbsolutePath(target)))
            for key in ("references", "payload"):
                arc = prim.GetMetadata(key)
                if not arc:
                    continue
                items = (arc.GetAddedOrExplicitItems()
                         if hasattr(arc, "GetAddedOrExplicitItems") else [])
                for item in items:
                    target = getattr(item, "assetPath", None)
                    if target:
                        extra.add(os.path.normpath(sub_root.ComputeAbsolutePath(target)))
    return found | extra


def restore(capture_dir, override=None):
    holding = holding_dir(capture_dir, override)
    # An earlier version of this tool put the holding directory inside the capture directory, so look
    # there too rather than leaving those files stranded.
    if not os.path.isdir(holding):
        legacy = os.path.join(capture_dir, "_unreferenced")
        if os.path.isdir(legacy):
            holding = legacy
    if not os.path.isdir(holding):
        print("nothing to restore: %s does not exist" % holding)
        return 0
    moved = 0
    freed = 0
    for bucket in sorted(os.listdir(holding)):
        source_dir = os.path.join(holding, bucket)
        if not os.path.isdir(source_dir):
            continue
        target_dir = os.path.join(capture_dir, bucket)
        os.makedirs(target_dir, exist_ok=True)
        for name in os.listdir(source_dir):
            source = os.path.join(source_dir, name)
            target = os.path.join(target_dir, name)
            if os.path.exists(target):
                print("  skipping %s: already present in %s" % (name, bucket))
                continue
            freed += os.path.getsize(source)
            shutil.move(source, target)
            moved += 1
    print("restored %d files, %.1f MiB" % (moved, freed / 1048576.0))
    # Clean up the now-empty holding tree.
    for root, dirs, files in os.walk(holding, topdown=False):
        if not files and not dirs:
            try:
                os.rmdir(root)
            except OSError:
                pass
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capture_dir")
    ap.add_argument("--apply", action="store_true", help="move unreachable files into %s"
                                                        % ORPHAN_DIRNAME)
    ap.add_argument("--restore", action="store_true", help="move them all back")
    ap.add_argument("--holding", help="where to park the unreachable files. Must be outside the "
                                     "capture directory *and* outside any directory the toolkit "
                                     "treats as its project root, or the experiment proves nothing.")
    args = ap.parse_args()

    capture_dir = os.path.abspath(args.capture_dir)
    if not os.path.isdir(capture_dir):
        raise SystemExit("not a directory: %s" % capture_dir)

    if args.restore:
        return restore(capture_dir, args.holding)

    stages = stage_files(capture_dir)
    if not stages:
        raise SystemExit("no stage files found in %s -- refusing to call anything unreachable"
                         % capture_dir)

    print("live stages in %s:" % capture_dir)
    live = set()
    for stage_path in stages:
        refs = referenced_by(stage_path)
        existing = {p for p in refs if os.path.isfile(p)}
        live |= existing
        print("  %-24s references %5d existing files" % (os.path.basename(stage_path), len(existing)))
    # Never move a stage.
    live |= {os.path.normpath(p) for p in stages}
    print("  union: %d files" % len(live))
    print()

    plan = collections.defaultdict(list)
    kept = collections.Counter()
    kept_bytes = collections.Counter()
    for bucket in ASSET_DIRS:
        bucket_dir = os.path.join(capture_dir, bucket)
        if not os.path.isdir(bucket_dir):
            continue
        for name in sorted(os.listdir(bucket_dir)):
            full = os.path.normpath(os.path.join(bucket_dir, name))
            if not os.path.isfile(full):
                continue
            if full in live or os.path.splitext(name)[1].lower() in ALWAYS_KEEP:
                kept[bucket] += 1
                kept_bytes[bucket] += os.path.getsize(full)
            else:
                plan[bucket].append(full)

    print("%-12s %8s %11s   %8s %11s" % ("bucket", "keep", "keep MiB", "move", "move MiB"))
    total_keep = total_move = 0
    for bucket in ASSET_DIRS:
        if bucket not in kept and bucket not in plan:
            continue
        move_bytes = sum(os.path.getsize(p) for p in plan.get(bucket, []))
        total_keep += kept_bytes[bucket]
        total_move += move_bytes
        print("%-12s %8d %11.1f   %8d %11.1f"
              % (bucket, kept[bucket], kept_bytes[bucket] / 1048576.0,
                 len(plan.get(bucket, [])), move_bytes / 1048576.0))
    print("%-12s %8s %11.1f   %8s %11.1f" % ("TOTAL", "", total_keep / 1048576.0,
                                             "", total_move / 1048576.0))
    print()

    if not args.apply:
        print("report only. Re-run with --apply to move the %.1f MiB aside into %s,"
              % (total_move / 1048576.0, holding_dir(capture_dir, args.holding)))
        print("then load the same capture in the toolkit and compare its memory use.")
        print("--restore puts everything back.")
        return 0

    holding = holding_dir(capture_dir, args.holding)
    moved = 0
    for bucket, paths in plan.items():
        target_dir = os.path.join(holding, bucket)
        os.makedirs(target_dir, exist_ok=True)
        for source in paths:
            shutil.move(source, os.path.join(target_dir, os.path.basename(source)))
            moved += 1
    print("moved %d files (%.1f MiB) to %s" % (moved, total_move / 1048576.0, holding))
    print("undo with:  python capprune.py \"%s\" --restore" % capture_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
