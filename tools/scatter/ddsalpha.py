"""Decide the right format for each uncompressed COLOUR texture, by looking at whether its alpha is used.

The framing "step up to BC7" is worth questioning before acting on it, because size is what is short here,
not quality. Block sizes are what they are:

    BC1   8 bytes per 4x4 block   -> 8x smaller than RGBA8, but no usable alpha
    BC3  16 bytes per 4x4 block   -> 4x smaller, colour plus interpolated alpha
    BC7  16 bytes per 4x4 block   -> 4x smaller, better quality than BC3 at the same size

So BC7 buys quality at BC3's size, while BC1 buys twice the saving of either. For an opaque texture BC1 is
therefore the stronger choice for this particular problem, and BC7 only earns its place where alpha is
genuinely carrying something.

This reports, per file, whether alpha is constant (opaque, or uniformly transparent, which is also nothing)
or actually varying, and totals the saving each way so the choice is made against numbers.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ddsbc import Dds, bc3Bytes  # noqa: E402


def bc1Bytes(w, h, mips):
    total = 0
    for i in range(mips):
        lw, lh = max(1, w >> i), max(1, h >> i)
        total += max(1, (lw + 3) // 4) * max(1, (lh + 3) // 4) * 8
    return total


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1
                else r"D:\SteamLibrary\steamapps\common\Morrowind\Data Files\Textures")

    def looksNormal(p):
        s = p.stem.lower()
        return s.endswith("_n") or s.endswith("_nh") or "normal" in s

    opaque, alpha, failed = [], [], []
    for path in sorted(root.rglob("*.dds")):
        if looksNormal(path):
            continue
        try:
            dds = Dds(path)
            if dds.compressed:
                continue
            levels = dds.levels()
            if not levels:
                continue
        except Exception:
            failed.append(path)
            continue

        a = levels[0][..., 3]
        # "Used" means it varies. A texture that is uniformly opaque has nothing in alpha, and one that is
        # uniformly transparent has nothing either -- both can drop it.
        varies = bool(a.min() != a.max())
        entry = (path, dds.width, dds.height, dds.mipCount, path.stat().st_size)
        (alpha if varies else opaque).append(entry)

    def report(label, rows, targetFn, note):
        if not rows:
            print(f"{label}: none")
            return 0, 0
        now = sum(r[4] for r in rows)
        then = sum(targetFn(r[1], r[2], r[3]) + 128 for r in rows)
        print(f"{label}: {len(rows)} file(s)")
        print(f"  {now / 1048576:,.0f} MiB -> {then / 1048576:,.0f} MiB   saves {(now - then) / 1048576:,.0f} MiB   ({note})")
        for path, w, h, mips, size in sorted(rows, key=lambda r: -r[4])[:8]:
            print(f"    {size / 1048576:7.1f} MiB  {w}x{h}  {path.name}")
        return now, then

    print("=== uncompressed colour textures, split by whether alpha carries anything\n")
    o1, o2 = report("alpha unused -> BC1", opaque, bc1Bytes, "8x, half again vs BC3 or BC7")
    print()
    a1, a2 = report("alpha used -> BC3 or BC7", alpha, bc3Bytes, "4x either way; BC7 is the quality option")
    if failed:
        print(f"\nunreadable: {len(failed)}")
    print(f"\ncombined: {(o1 + a1) / 1048576:,.0f} MiB -> {(o2 + a2) / 1048576:,.0f} MiB, "
          f"saves {((o1 + a1) - (o2 + a2)) / 1048576:,.0f} MiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
