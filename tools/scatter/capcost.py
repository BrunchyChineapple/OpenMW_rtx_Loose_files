"""Cost of one capture stage: how it reuses geometry, and what its textures occupy expanded.

Two separate questions, both invisible from file sizes.

Geometry. A capture that names the same mesh file from many prims can either mark those prims
instanceable, in which case USD composes one prototype and the renderer keeps one copy of the
vertex data and one acceleration structure, or leave them as plain references, in which case every
prim is composed and allocated independently. The file on disk is the same size either way; the
memory is not. This reports the reuse factor and whether anything is actually instanced.

Textures. A block-compressed surface can be uploaded as-is or expanded to RGBA8. This reports both
totals so the difference is a number rather than an argument.
"""

import argparse
import collections
import os
import struct
import sys

from pxr import Usd, UsdGeom, UsdShade, Sdf

DDS_MAGIC = 0x20534444
DDSD_MIPMAPCOUNT = 0x20000
DDPF_FOURCC = 0x4

# Bytes per texel for the formats a Remix capture emits.
FOURCC_BYTES = {
    b"DXT1": 0.5,
    b"DXT2": 1.0,
    b"DXT3": 1.0,
    b"DXT4": 1.0,
    b"DXT5": 1.0,
    b"ATI1": 0.5,
    b"ATI2": 1.0,
    b"BC4U": 0.5,
    b"BC5U": 1.0,
}


def dds_facts(path):
    """(width, height, mips, format-name, bytes-per-texel, file bytes) or None."""
    try:
        with open(path, "rb") as handle:
            blob = handle.read(148)
    except OSError:
        return None
    if len(blob) < 128:
        return None
    magic, size, flags, height, width, _pitch, _depth, mipcount = struct.unpack_from("<8I", blob, 0)
    if magic != DDS_MAGIC or size != 124:
        return None
    _pf_size, pf_flags, pf_fourcc_raw, pf_bits = struct.unpack_from("<4I", blob, 76)
    fourcc = struct.pack("<I", pf_fourcc_raw)
    if pf_flags & DDPF_FOURCC and fourcc in FOURCC_BYTES:
        name = fourcc.decode("latin-1")
        bpt = FOURCC_BYTES[fourcc]
    elif pf_flags & DDPF_FOURCC and fourcc == b"DX10":
        name = "DX10"
        bpt = 1.0
    else:
        name = "RGBA%d" % (pf_bits or 32)
        bpt = max(1, (pf_bits or 32) // 8)
    mips = mipcount if (flags & DDSD_MIPMAPCOUNT) else 1
    return width, height, max(1, mips), name, bpt, os.path.getsize(path)


def levels_texels(width, height, mips):
    """Total texels across the stored levels, and across a complete chain."""
    stored = 0
    w, h = width, height
    for _ in range(mips):
        stored += w * h
        w, h = max(1, w // 2), max(1, h // 2)
    full = 0
    w, h = width, height
    while True:
        full += w * h
        if w == 1 and h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
    return stored, full


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--list-textures", action="store_true")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        raise SystemExit("could not open %s" % stage_path)
    root = stage.GetRootLayer()

    # --- geometry reuse -------------------------------------------------------------------------
    mesh_file_uses = collections.Counter()
    prims_with_refs = 0
    instanceable = 0
    total_prims = 0

    for prim in stage.TraverseAll():
        total_prims += 1
        if prim.IsInstanceable():
            instanceable += 1
        refs = prim.GetMetadata("references")
        if not refs:
            continue
        items = refs.GetAddedOrExplicitItems() if hasattr(refs, "GetAddedOrExplicitItems") else []
        named = False
        for item in items:
            target = getattr(item, "assetPath", None)
            if not target:
                continue
            named = True
            mesh_file_uses[os.path.normpath(root.ComputeAbsolutePath(target))] += 1
        if named:
            prims_with_refs += 1

    print("stage: %s" % stage_path)
    print()
    print("geometry reuse:")
    print("  %-34s %7d" % ("prims total", total_prims))
    print("  %-34s %7d" % ("prims carrying a reference", prims_with_refs))
    print("  %-34s %7d" % ("distinct referenced files", len(mesh_file_uses)))
    if mesh_file_uses:
        uses = sum(mesh_file_uses.values())
        print("  %-34s %7.2f" % ("average uses per file", uses / float(len(mesh_file_uses))))
        print("  %-34s %7d" % ("prims marked instanceable", instanceable))
        print()
        print("  most-reused referenced files:")
        for path, count in mesh_file_uses.most_common(8):
            size = os.path.getsize(path) if os.path.exists(path) else 0
            print("    %4d uses  %8.2f MiB each  %s" % (count, size / 1048576.0, os.path.basename(path)))
        # What the duplication costs if nothing is shared.
        unique_bytes = sum(os.path.getsize(p) for p in mesh_file_uses if os.path.exists(p))
        expanded_bytes = sum(os.path.getsize(p) * c for p, c in mesh_file_uses.items()
                             if os.path.exists(p))
        print()
        print("  referenced geometry: %.1f MiB distinct, %.1f MiB if every prim is composed separately (%.1fx)"
              % (unique_bytes / 1048576.0, expanded_bytes / 1048576.0,
                 expanded_bytes / float(unique_bytes) if unique_bytes else 0))

    # --- textures -------------------------------------------------------------------------------
    textures = {}
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdShade.Shader):
            continue
        shader = UsdShade.Shader(prim)
        for shade_input in shader.GetInputs():
            value = shade_input.Get()
            if not isinstance(value, Sdf.AssetPath):
                continue
            target = value.resolvedPath or value.path
            if not target:
                continue
            absolute = os.path.normpath(root.ComputeAbsolutePath(target))
            textures.setdefault(absolute, set()).add(shade_input.GetBaseName())

    print()
    print("textures referenced by the stage: %d" % len(textures))
    on_disk = 0
    native = 0
    expanded = 0
    by_format = collections.Counter()
    bytes_by_format = collections.Counter()
    rows = []
    short_chain = 0
    for path, slots in sorted(textures.items()):
        facts = dds_facts(path)
        if facts is None:
            continue
        width, height, mips, name, bpt, filebytes = facts
        stored, full = levels_texels(width, height, mips)
        on_disk += filebytes
        native += stored * bpt
        expanded += stored * 4
        by_format[name] += 1
        bytes_by_format[name] += filebytes
        if stored < full * 0.99:
            short_chain += 1
        rows.append((filebytes, width, height, mips, name, os.path.basename(path),
                     ",".join(sorted(slots))))

    print("  %-16s %10.1f MiB" % ("on disk", on_disk / 1048576.0))
    print("  %-16s %10.1f MiB   (uploaded in their stored format)" % ("native", native / 1048576.0))
    print("  %-16s %10.1f MiB   (%.1fx, if every surface is expanded to RGBA8)"
          % ("expanded", expanded / 1048576.0, expanded / float(native) if native else 0))
    print("  %d of %d have an incomplete mip chain" % (short_chain, len(rows)))
    print()
    print("  by format:")
    for name, count in by_format.most_common():
        print("    %-10s %5d files  %9.1f MiB" % (name, count, bytes_by_format[name] / 1048576.0))
    print()
    print("  largest 12:")
    for filebytes, width, height, mips, name, base, slots in sorted(rows, reverse=True)[:12]:
        print("    %8.2f MiB %5dx%-5d mips=%-3d %-8s %-22s %s"
              % (filebytes / 1048576.0, width, height, mips, name, base, slots))

    if args.list_textures:
        out = os.path.splitext(os.path.basename(stage_path))[0] + "_textures.txt"
        with open(out, "w", encoding="utf-8") as handle:
            for path in sorted(textures):
                handle.write(path + "\n")
        print("\nwrote %s" % out)


if __name__ == "__main__":
    sys.exit(main())
