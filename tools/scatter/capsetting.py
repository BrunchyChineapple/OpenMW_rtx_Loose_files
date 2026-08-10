"""Build capture variants that differ only in the runtime settings they embed.

Two things get tested at once, and the second matters as much as the first.

Does the capture's embedded remix_config reach the renderer? NVIDIA's own settings bridge says it
does -- "When False (default), we leave the runtime alone -- the capture's preset wins" -- but no
Python in the toolkit reads the array, so the path must be native and is unverified. If editing a
setting here changes nothing at all, then remix_config is inert, and the difference between two
captures of the same room cannot be coming from their settings either.

And is volumetrics the asymmetry that matters? Comparing what the two captures embed, the GI
integrator, the neural radiance cache, ReSTIR, the NEE cache, the terrain baker and particles are
configured identically -- so none of them can explain a footprint difference. Volumetrics is enabled
in this project's captures and disabled in the MGE-XE one, and it is the only allocating subsystem
where that is true. Every other difference runs the other way: this project's texture budget is half
theirs, its reserved memory higher, its interpolated frames and sample counts lower.

Note that froxelMaxDistanceMeters is not a memory setting despite its description. The grid's
dimensions come from froxelGridResolutionScale and froxelDepthSlices; the distance only stretches a
fixed-size grid further out.

    usdpy.cmd capsetting.py <stage.usd> --preset novolumetrics
    usdpy.cmd capsetting.py <stage.usd> --preset matchmgexe --reference <mgexe.usd>
    usdpy.cmd capsetting.py <stage.usd> --set rtx.volumetrics.enable=False --suffix myvariant
"""

import argparse
import os
import shutil
import sys

from pxr import Usd, Sdf

SETTINGS_PATHS = ("/remix_settings", "/Render", "/RenderSettings")

PRESETS = {
    # The single-variable test: volumetrics off, everything else untouched.
    "novolumetrics": {
        "rtx.volumetrics.enable": "False",
    },
    # A control in the other direction: keep volumetrics on but shrink the froxel grids to the
    # smallest thing that still renders, which separates "the subsystem is on" from "its grids are
    # big". If novolumetrics drops the footprint but this does not, the cost is the subsystem's fixed
    # buffers rather than the grid resolution.
    "smallfroxels": {
        "rtx.volumetrics.froxelGridResolutionScale": "16",
        "rtx.volumetrics.froxelDepthSlices": "32",
        "rtx.volumetrics.restirFroxelDepthSlices": "32",
        "rtx.volumetrics.maxAccumulationFrames": "32",
    },
}

# For --preset matchmgexe: copy every rtx.volumetrics.* option from the reference capture.
MATCH_PREFIXES = ("rtx.volumetrics.",)


def settings_prim(stage):
    for candidate in SETTINGS_PATHS:
        prim = stage.GetPrimAtPath(candidate)
        if prim and prim.IsValid():
            return prim
    return None


def read_config(stage):
    prim = settings_prim(stage)
    if prim is None:
        return None, None
    attribute = prim.GetAttribute("remix_config")
    if not attribute:
        return prim, None
    value = attribute.Get()
    return prim, ([str(v) for v in value] if value is not None else None)


def apply(entries, changes):
    """Return a new option list with changes applied, plus a report of what happened."""
    index = {}
    for position, line in enumerate(entries):
        if "=" in line:
            index[line.split("=", 1)[0].strip()] = position

    out = list(entries)
    applied = []
    added = []
    for name, value in sorted(changes.items()):
        line = "%s = %s" % (name, value)
        if name in index:
            before = out[index[name]].split("=", 1)[1].strip()
            if before == str(value):
                applied.append((name, before, value, "unchanged"))
            else:
                out[index[name]] = line
                applied.append((name, before, value, "changed"))
        else:
            out.append(line)
            added.append(name)
            applied.append((name, "(absent)", value, "added"))
    return out, applied, added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--preset", choices=sorted(PRESETS) + ["matchmgexe"])
    ap.add_argument("--reference", help="capture to copy volumetrics settings from (matchmgexe)")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    ap.add_argument("--suffix", help="variant filename suffix; defaults to the preset name")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    if not os.path.isfile(stage_path):
        raise SystemExit("no such stage: %s" % stage_path)

    changes = {}
    if args.preset and args.preset in PRESETS:
        changes.update(PRESETS[args.preset])
    if args.preset == "matchmgexe":
        if not args.reference:
            raise SystemExit("--preset matchmgexe needs --reference <other capture>")
        reference = Usd.Stage.Open(os.path.abspath(args.reference))
        if reference is None:
            raise SystemExit("could not open the reference capture")
        _prim, reference_entries = read_config(reference)
        if not reference_entries:
            raise SystemExit("the reference capture embeds no remix_config")
        for line in reference_entries:
            if "=" not in line:
                continue
            name, value = line.split("=", 1)
            name = name.strip()
            if any(name.startswith(p) for p in MATCH_PREFIXES):
                changes[name] = value.strip()
    for item in args.set:
        if "=" not in item:
            raise SystemExit("--set expects NAME=VALUE, got %r" % item)
        name, value = item.split("=", 1)
        changes[name.strip()] = value.strip()

    if not changes:
        raise SystemExit("nothing to change; pass --preset or --set")

    suffix = args.suffix or (args.preset if args.preset else "custom")
    directory = os.path.dirname(stage_path)
    stem = os.path.splitext(os.path.basename(stage_path))[0]
    target = os.path.join(directory, "%s_%s.usd" % (stem, suffix))
    if os.path.exists(target):
        os.remove(target)
    shutil.copy2(stage_path, target)

    stage = Usd.Stage.Open(target)
    if stage is None:
        raise SystemExit("could not open the copy")
    prim, entries = read_config(stage)
    if prim is None:
        raise SystemExit("the capture has no render settings prim")
    if entries is None:
        raise SystemExit("the capture embeds no remix_config")

    updated, applied, added = apply(entries, changes)
    attribute = prim.GetAttribute("remix_config")
    attribute.Set(Sdf.StringListOp if False else updated)
    stage.GetRootLayer().Save()

    print("wrote %s" % os.path.basename(target))
    print("  %d options embedded (%d added)" % (len(updated), len(added)))
    print()
    print("  %-52s %-18s %-18s %s" % ("option", "was", "now", ""))
    for name, before, after, how in applied:
        print("  %-52s %-18s %-18s %s" % (name[:52], str(before)[:18], str(after)[:18], how))

    # Read it back so the file on disk is what was intended rather than what was requested.
    verify = Usd.Stage.Open(target)
    _p, written = read_config(verify)
    if written is None:
        print("\nWARNING: the variant has no remix_config after saving")
        return 1
    lookup = {}
    for line in written:
        if "=" in line:
            key, value = line.split("=", 1)
            lookup[key.strip()] = value.strip()
    bad = [n for n, v in changes.items() if lookup.get(n) != str(v)]
    if bad:
        print("\nWARNING: these did not survive the write: %s" % ", ".join(bad))
        return 1
    print("\nverified on disk: every requested value is present in the saved stage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
