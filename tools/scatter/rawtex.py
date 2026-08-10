"""List the captured textures that are not in a block-compressed format.

An uncompressed R8G8B8A8 surface costs 8x a BC1 one and 4x a BC3 one for the same pixels, so a
handful of large uncompressed images can dominate a capture's memory even while being a rounding
error in the file count. This prints them with what they would have cost compressed.
"""

import csv
import sys

# Bytes per texel, or per-texel-equivalent for the block formats.
BYTES_PER_TEXEL = {
    "DXT1": 0.5,
    "DXT2": 1.0,
    "DXT3": 1.0,
    "DXT4": 1.0,
    "DXT5": 1.0,
    "BC1_UNORM": 0.5,
    "BC1_UNORM_SRGB": 0.5,
    "BC3_UNORM": 1.0,
    "BC3_UNORM_SRGB": 1.0,
    "BC7_UNORM": 1.0,
    "R8G8B8A8_UNORM": 4.0,
    "R8G8B8A8_UNORM_SRGB": 4.0,
    "B8G8R8A8_UNORM": 4.0,
    "RGB32A": 4.0,
    "RGB32": 4.0,
    "RGB24": 3.0,
}

COMPRESSED = {"DXT1", "DXT2", "DXT3", "DXT4", "DXT5",
              "BC1_UNORM", "BC1_UNORM_SRGB", "BC3_UNORM", "BC3_UNORM_SRGB", "BC7_UNORM"}


def main(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    odd = [r for r in rows if r["format"] not in COMPRESSED]
    odd.sort(key=lambda r: -int(r["bytes"]))

    total = sum(int(r["bytes"]) for r in odd)
    print("%d non-block-compressed files, %.1f MiB" % (len(odd), total / 1048576.0))
    print()
    print("%12s %11s %5s %-16s %s" % ("size", "resolution", "mips", "format", "name"))
    bc1_total = 0.0
    for r in odd:
        width, height = int(r["width"]), int(r["height"])
        nbytes = int(r["bytes"])
        # What the same image would occupy as BC1 with the same number of levels.
        texels = 0
        w, h = width, height
        for _ in range(max(1, int(r["mips"]))):
            texels += max(4, w) * max(4, h)
            w, h = max(1, w // 2), max(1, h // 2)
        bc1 = texels * 0.5
        bc1_total += bc1
        print("%9.2f MiB %5dx%-5d %5s %-16s %s"
              % (nbytes / 1048576.0, width, height, r["mips"], r["format"], r["name"]))
    print()
    print("as BC1 with the same levels: %.1f MiB  (saving %.1f MiB, %.1fx)"
          % (bc1_total / 1048576.0, (total - bc1_total) / 1048576.0,
             total / bc1_total if bc1_total else 0))

    # Decompressed footprint of the whole set, which is what a viewer that expands BC pays.
    expanded = 0
    ondisk = 0
    for r in rows:
        width, height = int(r["width"]), int(r["height"])
        texels = 0
        w, h = width, height
        for _ in range(max(1, int(r["mips"]))):
            texels += w * h
            w, h = max(1, w // 2), max(1, h // 2)
        expanded += texels * 4
        ondisk += int(r["bytes"])
    print()
    print("whole capture: %.1f MiB on disk, %.1f MiB if every surface is expanded to RGBA8 (%.1fx)"
          % (ondisk / 1048576.0, expanded / 1048576.0, expanded / float(ondisk)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tex.csv")
