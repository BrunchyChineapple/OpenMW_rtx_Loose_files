"""Pull the memory-relevant settings out of the toolkit's user.config.json.

The live hypothesis is that the toolkit's ~15 GB is a pre-allocated pool rather than consumption:
every cut-down variant of the capture measured the same, which is what a pool looks like and not what
content-driven allocation looks like. Omniverse RTX sizes several of its pools as a fraction of, or an
absolute figure in, video memory, and those figures live in Kit settings rather than anywhere in the
capture.

Prints any setting whose path or value suggests it bounds an allocation.
"""

import argparse
import json
import sys

INTERESTING = [
    "memory", "budget", "pool", "reserve", "vram", "heap", "texturestream", "streaming",
    "maxsize", "capacity", "cache", "resourcemanager", "geometrystreaming", "bvh", "blas",
    "resolution", "upscal", "dlss", "spp", "samplesperpixel", "maxbounces", "renderres",
]

SKIP = ["window", "layout", "recent", "bookmark", "hotkey", "keybind", "font", "colour", "color",
        "theme", "docking", "telemetry", "privacy"]


def flatten(node, prefix=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from flatten(value, "%s/%s" % (prefix, key))
    elif isinstance(node, list):
        # Only report short lists; long ones are almost always UI state.
        if len(node) <= 6:
            yield prefix, node
    else:
        yield prefix, node


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--all-rtx", action="store_true", help="dump every /rtx setting")
    args = ap.parse_args()

    with open(args.config, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    rows = list(flatten(data))
    print("%d settings in %s" % (len(rows), args.config))
    print()

    def wanted(path):
        lowered = path.lower()
        if any(s in lowered for s in SKIP):
            return False
        return any(i in lowered for i in INTERESTING)

    hits = [(p, v) for p, v in rows if wanted(p)]
    print("settings that bound an allocation (%d):" % len(hits))
    for path, value in sorted(hits):
        print("  %-74s %s" % (path, value))

    if args.all_rtx:
        print()
        print("every /rtx setting:")
        for path, value in sorted(rows):
            if path.startswith("/rtx"):
                print("  %-74s %s" % (path, value))

    # Big absolute numbers anywhere, since a pool size need not be named like one.
    print()
    print("settings holding a number that looks like a byte or megabyte budget:")
    for path, value in sorted(rows):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        if value >= 1024 and any(s not in path.lower() for s in ("width", "height")):
            lowered = path.lower()
            if any(s in lowered for s in SKIP):
                continue
            print("  %-74s %s" % (path, value))
    return 0


if __name__ == "__main__":
    sys.exit(main())
