"""Diff two rtx.conf files, with the memory-relevant differences called out first.

Why this is the right comparison. The toolkit's viewport renders through HdRemix -- dxvk-remix as a
Hydra render delegate -- so rtx.* options apply inside the toolkit exactly as they do in the game.
That matters because the toolkit's footprint ramps to roughly 15.6 GB within a few seconds of loading
and then sits there, and it does that whether the stage holds 1786 meshes or none at all. A cost that
ignores content is a pool, and Remix's pools are sized by options: the neural radiance cache, ReSTIR
GI reservoirs, the volumetric froxel grid, the NEE cache and opacity micromaps are all allocated
against resolution and settings rather than scene size.

The same renderer loading the MGE-XE capture of the same room settles at 7.5 GB. Two configs, one
renderer, a 2x difference. So the difference between the configs is the thing to look at.

    python confdiff.py <ours.conf> <theirs.conf> [--defaults <rtx_options.h>]
"""

import argparse
import os
import re
import sys

# Option-name fragments that size an allocation.
COSTLY = [
    "froxel", "volumetric", "cache", "budget", "pool", "reserve", "resolution", "reservoir",
    "restir", "nrc", "neuralradiance", "nee", "opacitymicromap", "micromap", "denoiser",
    "dlss", "rayreconstruction", "upscal", "supersampl", "terrainbaker", "cascade", "bake",
    "atlas", "texture", "mip", "maxinstances", "maxprimitives", "particle", "bvh", "blas",
    "history", "numframes", "samplecount", "samplesper", "spp", "bounces", "memory", "vram",
    "gigabyte", "gib", "mib", "megabyte", "maxlight", "lightcount", "anticulling",
]

NOT_COSTLY = ["colour", "color", "intensity", "brightness", "gamma", "exposure", "tonemap",
              "saturation", "contrast", "hue", "tint", "hotkey", "keybind"]


def costly(name):
    lowered = name.lower()
    if any(f in lowered for f in NOT_COSTLY):
        return False
    return any(f in lowered for f in COSTLY)


def parse(path):
    """name -> value, for a Remix .conf. Blank lines and # comments ignored."""
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue
            if "=" not in line:
                continue
            name, value = line.split("=", 1)
            out[name.strip()] = value.strip()
    return out


def parse_defaults(path):
    """name -> default, scraped from rtx_options.h RTX_OPTION macros."""
    out = {}
    if not path or not os.path.isfile(path):
        return out
    text = open(path, "r", encoding="utf-8", errors="replace").read()
    pattern = re.compile(
        r'RTX_OPTION(?:_ENV|_ARGS|_FLAG|_FLAG_ENV)?\s*\(\s*"([^"]+)"\s*,\s*[^,]+,\s*(\w+)\s*,\s*'
        r'([^,\n]+?)\s*,')
    for match in pattern.finditer(text):
        namespace, name, default = match.group(1), match.group(2), match.group(3).strip()
        out["%s.%s" % (namespace, name)] = default
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("theirs")
    ap.add_argument("--defaults", help="path to rtx_options.h, to show the shipped default too")
    args = ap.parse_args()

    ours = parse(args.ours)
    theirs = parse(args.theirs)
    defaults = parse_defaults(args.defaults)

    print("ours   %-70s %d settings" % (args.ours, len(ours)))
    print("theirs %-70s %d settings" % (args.theirs, len(theirs)))
    print()

    names = sorted(set(ours) | set(theirs))
    differing = [n for n in names if ours.get(n) != theirs.get(n)]

    def show(subset, title):
        print("=" * 100)
        print("%s (%d)" % (title, len(subset)))
        print("=" * 100)
        print("%-58s %-18s %-18s %s" % ("option", "OURS", "MGE-XE", "shipped default"))
        for name in subset:
            mine = ours.get(name, "(unset)")
            hers = theirs.get(name, "(unset)")
            default = defaults.get(name, "")
            if len(mine) > 17:
                mine = mine[:14] + "..."
            if len(hers) > 17:
                hers = hers[:14] + "..."
            if len(default) > 20:
                default = default[:17] + "..."
            print("%-58s %-18s %-18s %s" % (name[:58], mine, hers, default))
        print()

    costly_diff = [n for n in differing if costly(n)]
    show(costly_diff, "DIFFERENCES THAT SIZE AN ALLOCATION")

    other_diff = [n for n in differing if not costly(n)]
    print("%d further differences that do not look allocation-related "
          "(appearance, input, paths)" % len(other_diff))
    if other_diff:
        print("  " + ", ".join(n for n in other_diff[:24]))
        if len(other_diff) > 24:
            print("  ... and %d more" % (len(other_diff) - 24))
    print()

    # Ours set away from the shipped default, in a costly option, regardless of MGE-XE.
    print("=" * 100)
    print("OURS SET AWAY FROM THE SHIPPED DEFAULT, IN AN ALLOCATION-SIZING OPTION")
    print("=" * 100)
    flagged = 0
    for name in sorted(ours):
        if not costly(name):
            continue
        default = defaults.get(name)
        if default is None:
            continue
        mine = ours[name]
        if mine.strip().lower() == default.strip().lower().rstrip("fu"):
            continue
        try:
            if abs(float(mine) - float(default.rstrip("fu"))) < 1e-9:
                continue
        except ValueError:
            pass
        print("  %-58s ours=%-16s default=%s" % (name[:58], mine[:16], default[:20]))
        flagged += 1
    if flagged == 0:
        print("  none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
