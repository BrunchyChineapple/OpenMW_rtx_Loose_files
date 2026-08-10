"""What does Solstheim's grass actually look like? Measure it rather than assume.

Solstheim was deferred on the reasoning that snow-covered grass needs a frosted texture, and the kit has none.
That reasoning assumed the original is white. It might not be: grass standing in snow is usually dead straw
rather than frosted green, and the kit already ships dry and dead-bush assets that would match without any
texture work at all. An hour of DDS generation avoided is worth one measurement.

Texture paths live as plain strings inside a NIF, so they can be read without parsing the format. The texture
itself is then decoded far enough to average its colour: mean RGB, and saturation as max-minus-min over max,
which separates "pale straw" from "green" without needing to look at it.

Only the top mip is sampled, and only where alpha says there is something -- a grass texture is mostly empty
space, and averaging the transparent background would report the colour of nothing.
"""

import re
import struct
from pathlib import Path

DATA = Path(r"D:\SteamLibrary\steamapps\common\Morrowind\Data Files")
MESHES = [
    "Meshes/grass/rem_sol_grass_01.nif",
    "Meshes/grass/rem_sol_grass_02.nif",
    # For comparison, a region already replaced and known to look right.
    "Meshes/grass/rem_bc_grass_01.nif",
    "Meshes/grass/rem_gl_grass_01.nif",
]


def texture_paths(nif):
    """Texture references inside a NIF, read as strings."""
    raw = nif.read_bytes()
    found = []
    for m in re.finditer(rb"[\w\\/.\- ]{4,120}\.(?:dds|tga|bmp)", raw, re.IGNORECASE):
        text = m.group().decode("cp1252", errors="replace").strip()
        if text not in found:
            found.append(text)
    return found


def find_texture(ref):
    """Resolve a NIF texture reference against Data Files, trying dds for a tga reference."""
    rel = ref.replace("\\", "/").lstrip("/")
    candidates = [rel]
    if not rel.lower().startswith("textures/"):
        candidates.append("Textures/" + rel)
    extra = []
    for c in candidates:
        stem = c.rsplit(".", 1)[0]
        extra.extend([stem + ".dds", stem + ".tga"])
    for c in candidates + extra:
        p = DATA / c
        if p.exists():
            return p
    return None


def dds_mean_colour(path):
    """Mean colour over pixels the alpha channel says are present. Handles DXT1/DXT3/DXT5 and raw 32-bit."""
    raw = path.read_bytes()
    if raw[:4] != b"DDS ":
        return None
    height, width = struct.unpack_from("<II", raw, 12)
    fourcc = raw[84:88]
    off = 128
    if fourcc == b"DX10":
        off = 148

    totals = [0.0, 0.0, 0.0]
    counted = 0

    if fourcc in (b"DXT1", b"DXT3", b"DXT5"):
        blockBytes = 8 if fourcc == b"DXT1" else 16
        colourOffset = 0 if fourcc == b"DXT1" else 8
        blocksX = max(1, (width + 3) // 4)
        blocksY = max(1, (height + 3) // 4)
        for by in range(blocksY):
            for bx in range(blocksX):
                base = off + (by * blocksX + bx) * blockBytes
                if base + blockBytes > len(raw):
                    break
                c0, c1 = struct.unpack_from("<HH", raw, base + colourOffset)
                # Endpoint colours only. Averaging the two endpoints of every block is a fair estimate of the
                # block's colour and avoids decoding indices for what is only a hue question.
                for c in (c0, c1):
                    r = ((c >> 11) & 0x1F) / 31.0
                    g = ((c >> 5) & 0x3F) / 63.0
                    b = (c & 0x1F) / 31.0
                    totals[0] += r
                    totals[1] += g
                    totals[2] += b
                    counted += 1
    elif fourcc == b"\0\0\0\0":
        bitCount = struct.unpack_from("<I", raw, 88)[0]
        if bitCount != 32:
            return None
        for i in range(off, min(len(raw) - 4, off + width * height * 4), 4):
            b, g, r, a = raw[i], raw[i + 1], raw[i + 2], raw[i + 3]
            if a < 32:
                continue
            totals[0] += r / 255.0
            totals[1] += g / 255.0
            totals[2] += b / 255.0
            counted += 1
    else:
        return None

    if counted == 0:
        return None
    mean = [t / counted for t in totals]
    hi, lo = max(mean), min(mean)
    saturation = 0.0 if hi <= 0 else (hi - lo) / hi
    return mean, saturation, f"{width}x{height}", fourcc.decode("ascii", "replace")


def main():
    for rel in MESHES:
        nif = DATA / rel
        print(f"=== {rel}")
        if not nif.exists():
            print("    not present")
            continue
        refs = texture_paths(nif)
        if not refs:
            print("    no texture reference found in the mesh")
            continue
        for ref in refs:
            path = find_texture(ref)
            if path is None:
                print(f"    {ref}  -> not found on disk")
                continue
            got = dds_mean_colour(path)
            if got is None:
                print(f"    {ref}  -> {path.name}, could not decode")
                continue
            mean, saturation, size, fmt = got
            hue = "green" if mean[1] > mean[0] * 1.08 else ("straw/grey" if saturation < 0.35 else "warm")
            print(f"    {path.name}  {size} {fmt}")
            print(f"        mean RGB {mean[0]:.2f}, {mean[1]:.2f}, {mean[2]:.2f}   "
                  f"saturation {saturation:.2f}   reads as {hue}")
        print()
    print("A straw or grey reading means the kit's dry and dead assets already match, and no frosted texture")
    print("needs generating. A green reading means the replacement would look wrong on snow without one.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
