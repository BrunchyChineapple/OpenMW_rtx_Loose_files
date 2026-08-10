"""How short are the capture's mip chains, and what is the smallest level actually present.

The toolkit complains that captured textures have no mipmaps. ddsinfo.py says most have *some*, so
the question is where the chains stop. A chain that stops at 4x4 is a BC block-size floor and is
normal; one that stops at 256x256 on a 2048 texture means only the top few levels exist.
"""

import csv
import sys
from collections import Counter


def chain_levels(width, height):
    levels = 1
    while width > 1 or height > 1:
        width = max(1, width // 2)
        height = max(1, height // 2)
        levels += 1
    return levels


def smallest_level(width, height, mips):
    for _ in range(max(0, mips - 1)):
        width = max(1, width // 2)
        height = max(1, height // 2)
    return width, height


def main(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    stops = Counter()
    stop_bytes = Counter()
    missing_by_fmt = Counter()
    for row in rows:
        width = int(row["width"])
        height = int(row["height"])
        mips = int(row["mips"])
        nbytes = int(row["bytes"])
        want = chain_levels(width, height)
        if mips >= want:
            stops["complete"] += 1
            stop_bytes["complete"] += nbytes
            continue
        smallest = smallest_level(width, height, mips) if mips else (width, height)
        key = "stops at %dx%d (%d of %d levels)" % (smallest[0], smallest[1], mips, want)
        stops[key] += 1
        stop_bytes[key] += nbytes
        missing_by_fmt[row["format"]] += 1

    print("chain completeness:")
    for key, count in stops.most_common():
        print("  %-42s %6d files  %9.1f MiB" % (key, count, stop_bytes[key] / 1048576.0))
    print("\nincomplete chains by format:")
    for fmt, count in missing_by_fmt.most_common():
        print("  %-18s %6d" % (fmt, count))

    # A BC format cannot store a level smaller than one 4x4 block, so a chain that reaches 4x4 is as
    # complete as the format allows. Separate those from genuinely truncated ones.
    block_floor = 0
    truncated = 0
    for row in rows:
        width = int(row["width"])
        height = int(row["height"])
        mips = int(row["mips"])
        want = chain_levels(width, height)
        if mips >= want:
            continue
        smallest = smallest_level(width, height, mips) if mips else (width, height)
        if max(smallest) <= 4:
            block_floor += 1
        else:
            truncated += 1
    print("\nof the incomplete chains:")
    print("  %6d stop at the 4x4 block floor (as complete as a BC format allows)" % block_floor)
    print("  %6d stop above 4x4 (genuinely truncated)" % truncated)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tex.csv")
