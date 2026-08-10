"""Dump the remix_config the capture embeds, and pick out the options that cost memory.

The finding this serves: cut-down variants of the capture all cost about the same in the toolkit, so
the content is not the cost. The one thing every variant preserved is /remix_settings, and that prim
carries a remix_config array -- the runtime's own option set, serialised into the capture and applied
by the toolkit when the capture is opened.

That makes the toolkit's memory behaviour a function of this project's rtx.conf rather than of the
scene, which fits the measurements exactly and also explains why the MGE-XE capture of the same room
behaves differently: it was taken by a differently configured runtime.

Writes the whole list to a file and highlights the options that size buffers, caches, grids and
resolutions.
"""

import argparse
import os
import re
import sys

from pxr import Usd

# Option name fragments that size an allocation rather than change an appearance.
COSTLY = [
    "resolution", "froxel", "volumetric", "cache", "budget", "poolsize", "pool",
    "maxinstances", "maxprimitives", "numframes", "samplecount", "samplesper",
    "reservoir", "restir", "nrc", "neural", "denoiser", "dlss", "raytracedrender",
    "texture", "mip", "cascade", "terrain", "bake", "atlas", "gridres", "griddim",
    "maxlight", "lightcount", "bvh", "blas", "history", "particle", "maxparticle",
    "upscal", "supersampl", "vram", "memory", "heap", "buffer", "capture",
]

# Fragments that are almost certainly appearance-only, to keep the highlight list honest.
NOT_COSTLY = ["colour", "color", "intensity", "brightness", "gamma", "exposure", "tonemap",
              "saturation", "contrast", "hue", "albedo", "tint"]


def classify(name):
    lowered = name.lower()
    if any(fragment in lowered for fragment in NOT_COSTLY):
        return False
    return any(fragment in lowered for fragment in COSTLY)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--out", default=None, help="where to write the full option list")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        raise SystemExit("could not open %s" % stage_path)

    prim = None
    for candidate in ("/remix_settings", "/Render", "/RenderSettings"):
        found = stage.GetPrimAtPath(candidate)
        if found and found.IsValid():
            prim = found
            break
    if prim is None:
        raise SystemExit("no render settings prim in this stage")

    attribute = prim.GetAttribute("remix_config")
    if not attribute:
        raise SystemExit("no remix_config attribute on %s" % prim.GetPath())
    entries = attribute.Get()
    if entries is None:
        raise SystemExit("remix_config has no value")
    entries = [str(e) for e in entries]

    out_path = args.out or (os.path.splitext(os.path.basename(stage_path))[0] + "_remixconfig.txt")
    with open(out_path, "w", encoding="utf-8") as handle:
        for line in entries:
            handle.write(line + "\n")

    print("%d options embedded in %s" % (len(entries), prim.GetPath()))
    print("full list written to %s" % out_path)
    print()

    # Group by option prefix so the shape of the payload is visible.
    groups = {}
    for line in entries:
        name = line.split("=", 1)[0].strip()
        parts = name.split(".")
        prefix = ".".join(parts[:2]) if len(parts) >= 2 else name
        groups.setdefault(prefix, 0)
        groups[prefix] += 1
    print("largest option groups:")
    for prefix in sorted(groups, key=lambda p: -groups[p])[:14]:
        print("    %-52s %5d" % (prefix, groups[prefix]))
    print()

    interesting = []
    for line in entries:
        if "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not classify(name):
            continue
        interesting.append((name, value))

    print("options that size an allocation (%d):" % len(interesting))
    for name, value in sorted(interesting):
        print("    %-64s %s" % (name, value))

    # Anything holding a conspicuously large number is worth seeing regardless of its name.
    print()
    print("any option whose value is a large number:")
    shown = 0
    for line in entries:
        if "=" not in line:
            continue
        name, value = line.split("=", 1)
        for token in re.findall(r"-?\d+(?:\.\d+)?", value):
            try:
                number = float(token)
            except ValueError:
                continue
            if abs(number) >= 2048 and abs(number) != 4294967295:
                print("    %-64s %s" % (name.strip(), value.strip()))
                shown += 1
                break
        if shown >= 40:
            print("    ... (truncated)")
            break

    return 0


if __name__ == "__main__":
    sys.exit(main())
