"""Report what is actually inside a directory of DDS files.

Written because every conclusion about the captured textures so far has been inferred from file
sizes, and file size cannot distinguish a mipped BC1 image from an unmipped RGBA8 one of a
different resolution. The toolkit's complaint is specifically about missing mipmaps, so the mip
count has to be read rather than derived.

Usage:
    python ddsinfo.py <dir> [--limit N] [--csv out.csv]
"""

import argparse
import os
import struct
import sys
from collections import Counter

DDS_MAGIC = 0x20534444

# DDSD_ flags
DDSD_MIPMAPCOUNT = 0x20000

# DDPF_ flags
DDPF_FOURCC = 0x4
DDPF_RGB = 0x40
DDPF_ALPHAPIXELS = 0x1
DDPF_LUMINANCE = 0x20000

# The DXGI formats we expect out of a Remix capture, by number.
DXGI_NAMES = {
    2: "R32G32B32A32_FLOAT",
    10: "R16G16B16A16_FLOAT",
    24: "R10G10B10A2_UNORM",
    28: "R8G8B8A8_UNORM",
    29: "R8G8B8A8_UNORM_SRGB",
    71: "BC1_UNORM",
    72: "BC1_UNORM_SRGB",
    74: "BC2_UNORM",
    75: "BC2_UNORM_SRGB",
    77: "BC3_UNORM",
    78: "BC3_UNORM_SRGB",
    80: "BC4_UNORM",
    83: "BC5_UNORM",
    87: "B8G8R8A8_UNORM",
    91: "B8G8R8A8_UNORM_SRGB",
    95: "BC6H_UF16",
    98: "BC7_UNORM",
    99: "BC7_UNORM_SRGB",
}


def fourcc_str(value):
    return bytes([(value >> (8 * i)) & 0xFF for i in range(4)]).decode("latin-1")


def read_header(path):
    """Return a dict describing one DDS file, or a dict with 'error' set."""
    with open(path, "rb") as handle:
        blob = handle.read(148)
    if len(blob) < 128:
        return {"error": "shorter than a DDS header"}
    magic, size, flags, height, width, pitch, depth, mipcount = struct.unpack_from("<8I", blob, 0)
    if magic != DDS_MAGIC or size != 124:
        return {"error": "not a DDS file"}
    # Pixel format sits at offset 76, 32 bytes long.
    pf_size, pf_flags, pf_fourcc, pf_bitcount = struct.unpack_from("<4I", blob, 76)
    caps2 = struct.unpack_from("<I", blob, 112)[0]

    fmt = None
    if pf_flags & DDPF_FOURCC:
        if pf_fourcc == 0x30315844:  # 'DX10'
            if len(blob) >= 148:
                dxgi, dim, misc, arraysize, alphamode = struct.unpack_from("<5I", blob, 128)
                fmt = DXGI_NAMES.get(dxgi, "DXGI_%d" % dxgi)
            else:
                fmt = "DX10 (truncated)"
        else:
            fmt = fourcc_str(pf_fourcc)
    elif pf_flags & DDPF_RGB:
        fmt = "RGB%d%s" % (pf_bitcount, "A" if pf_flags & DDPF_ALPHAPIXELS else "")
    elif pf_flags & DDPF_LUMINANCE:
        fmt = "L%d" % pf_bitcount
    else:
        fmt = "pfflags_0x%x" % pf_flags

    # A file may claim mips in flags, in the count field, or neither.
    declared = mipcount if (flags & DDSD_MIPMAPCOUNT) else 0
    return {
        "width": width,
        "height": height,
        "depth": depth,
        "mips": declared,
        "raw_mipcount": mipcount,
        "format": fmt,
        "cubemap": bool(caps2 & 0x200),
        "bytes": os.path.getsize(path),
    }


def full_chain_levels(width, height):
    levels = 1
    while width > 1 or height > 1:
        width = max(1, width // 2)
        height = max(1, height // 2)
        levels += 1
    return levels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    ap.add_argument("--limit", type=int, default=0, help="stop after N files")
    ap.add_argument("--csv")
    args = ap.parse_args()

    rows = []
    errors = Counter()
    for root, _dirs, files in os.walk(args.directory):
        for name in files:
            if not name.lower().endswith(".dds"):
                continue
            path = os.path.join(root, name)
            info = read_header(path)
            if "error" in info:
                errors[info["error"]] += 1
                continue
            info["name"] = name
            info["path"] = path
            rows.append(info)
            if args.limit and len(rows) >= args.limit:
                break
        if args.limit and len(rows) >= args.limit:
            break

    if not rows:
        print("no DDS files read")
        for message, count in errors.items():
            print("  %6d  %s" % (count, message))
        return 1

    total = sum(r["bytes"] for r in rows)
    print("%d DDS files, %.1f MiB" % (len(rows), total / 1048576.0))
    if errors:
        for message, count in errors.items():
            print("  %6d files skipped: %s" % (count, message))

    print("\nby format:")
    by_format = Counter()
    bytes_by_format = Counter()
    for r in rows:
        by_format[r["format"]] += 1
        bytes_by_format[r["format"]] += r["bytes"]
    for fmt, count in by_format.most_common():
        print("  %-22s %6d files  %10.1f MiB" % (fmt, count, bytes_by_format[fmt] / 1048576.0))

    print("\nby resolution (top 15):")
    by_res = Counter()
    bytes_by_res = Counter()
    for r in rows:
        key = "%dx%d" % (r["width"], r["height"])
        by_res[key] += 1
        bytes_by_res[key] += r["bytes"]
    for key, count in by_res.most_common(15):
        print("  %-14s %6d files  %10.1f MiB" % (key, count, bytes_by_res[key] / 1048576.0))

    print("\nmip chains:")
    full = partial = none = 0
    unmipped_bytes = 0
    for r in rows:
        want = full_chain_levels(r["width"], r["height"])
        have = r["mips"]
        if have >= want:
            full += 1
        elif have <= 1:
            none += 1
            unmipped_bytes += r["bytes"]
        else:
            partial += 1
    print("  full chain     %6d files" % full)
    print("  partial chain  %6d files" % partial)
    print("  no mips        %6d files  %10.1f MiB" % (none, unmipped_bytes / 1048576.0))

    print("\nlargest 15 files:")
    for r in sorted(rows, key=lambda x: -x["bytes"])[:15]:
        print("  %10.2f MiB  %5dx%-5d mips=%-3d %-22s %s"
              % (r["bytes"] / 1048576.0, r["width"], r["height"], r["mips"], r["format"], r["name"]))

    if args.csv:
        import csv as csvmod
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            writer = csvmod.writer(handle)
            writer.writerow(["name", "width", "height", "mips", "format", "bytes"])
            for r in rows:
                writer.writerow([r["name"], r["width"], r["height"], r["mips"], r["format"], r["bytes"]])
        print("\nwrote %s" % args.csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
