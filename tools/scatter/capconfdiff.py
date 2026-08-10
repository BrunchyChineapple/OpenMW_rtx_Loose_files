"""Diff the runtime settings two captures embed, focusing on what sizes an allocation.

Why this is the decisive comparison. The toolkit renders through HdRemix, which is the Remix runtime,
and NVIDIA's own settings bridge documents that by default "the capture's preset wins" -- the loaded
capture configures the renderer. Both captures therefore run the same code with whatever settings they
each recorded at capture time.

That matters because the fixed cost dominates: measured through the runtime's own allocator on the
same interior, scene content was 1,547 MiB of 11,328 MiB, and every attempt to change the content of a
capture left the toolkit's footprint flat. If two captures of the same room cost 15.6 GB and 7.5 GB in
the same toolkit, and content cannot explain it, the settings they embed have to.

Also serves a second purpose: it tests whether the capture's settings reach the renderer at all. If
the two captures embed materially identical render settings, then the footprint difference is not
coming from here either, and the 7.5 GB figure itself needs re-measuring under control.
"""

import argparse
import os
import sys

# Options that allocate, grouped so the report reads by subsystem rather than alphabetically.
GROUPS = [
    ("indirect illumination / GI integrator", [
        "rtx.integrateIndirectMode",
        "rtx.graphicsPreset",
        "rtx.raytraceModePreset",
    ]),
    ("neural radiance cache", ["rtx.neuralRadianceCache."]),
    ("ReSTIR GI", ["rtx.restirGI."]),
    ("upscaling and frame generation", [
        "rtx.upscalerType", "rtx.dlssPreset", "rtx.dlfg.", "rtx.rayreconstruction.",
        "rtx.qualityDLSS", "rtx.superSampling",
    ]),
    ("volumetrics", ["rtx.volumetrics."]),
    ("NEE cache", ["rtx.neeCache."]),
    ("opacity micromap", ["rtx.opacityMicromap"]),
    ("terrain baker", ["rtx.terrainBaker."]),
    ("texture manager and memory", [
        "rtx.texturemanager.", "rtx.adaptiveResolution", "rtx.maxTextureBudget",
        "rtx.forceHighResolutionReplacementTextures", "rtx.enableAdaptiveResolution",
    ]),
    ("resolution and render scale", [
        "rtx.resolutionScale", "rtx.enableRayReconstruction", "rtx.di.", "rtx.sparseRendering.",
    ]),
    ("particles", ["rtx.particles."]),
]


def load(path):
    out = {}
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if "=" not in line:
                continue
            name, value = line.split("=", 1)
            out[name.strip()] = value.strip()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("theirs")
    ap.add_argument("--all-differences", action="store_true")
    args = ap.parse_args()

    ours = load(args.ours)
    theirs = load(args.theirs)

    print("ours   %-52s %d options" % (os.path.basename(args.ours), len(ours)))
    print("theirs %-52s %d options" % (os.path.basename(args.theirs), len(theirs)))
    print()

    def truncate(text, width):
        text = str(text)
        return text if len(text) <= width else text[:width - 3] + "..."

    total_diff = 0
    for title, prefixes in GROUPS:
        rows = []
        for name in sorted(set(ours) | set(theirs)):
            if not any(name.startswith(p) or name == p for p in prefixes):
                continue
            mine = ours.get(name, "(absent)")
            hers = theirs.get(name, "(absent)")
            if mine == hers:
                continue
            rows.append((name, mine, hers))
        if not rows:
            print("%-44s no differences" % title)
            continue
        total_diff += len(rows)
        print("=" * 96)
        print("%s  (%d differences)" % (title.upper(), len(rows)))
        print("=" * 96)
        print("  %-52s %-18s %-18s" % ("option", "OURS", "MGE-XE"))
        for name, mine, hers in rows:
            print("  %-52s %-18s %-18s" % (truncate(name, 52), truncate(mine, 18), truncate(hers, 18)))
        print()

    print("%d differences across the allocation-sizing groups above" % total_diff)

    if args.all_differences:
        print()
        print("=" * 96)
        print("EVERY DIFFERENCE")
        print("=" * 96)
        for name in sorted(set(ours) | set(theirs)):
            mine = ours.get(name, "(absent)")
            hers = theirs.get(name, "(absent)")
            if mine == hers:
                continue
            print("  %-56s %-20s %-20s" % (truncate(name, 56), truncate(mine, 20), truncate(hers, 20)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
