"""Recompress uncompressed DDS textures to BC3, to give video memory back.

Why this exists: the runtime's own texture log showed 57 RGBA8 textures accounting for 983 MiB of the
2,333 MiB resident, against 1,093 BC1 textures accounting for 322 MiB. The uncompressed ones are almost
entirely 2048-square terrain normal maps that only started being uploaded when terrain normals were wired
up, and the driver is now sitting at 83% of its video memory budget and evicting.

Why BC3 rather than BC5, which is the format usually recommended for normal maps: both are 16 bytes per
4x4 block, so the saving is identical at 4x. BC3 additionally keeps a full RGB triple plus alpha, which
matters twice over -- an `_nh` map carries height in its alpha and OpenMW's parallax reads it, and nothing
has to assume a consumer will reconstruct a dropped blue channel. OSG's reader handles both (its FourCC
table contains DXT5, ATI2 and BC5U), so this is a choice about what the data means, not about support.

Quality is verifiable locally: --verify re-decodes the result and reports PSNR against the source, so this
does not need a play session to judge.

Usage:
    python ddsbc.py --survey <dir>            what is uncompressed and what it would save
    python ddsbc.py --verify <file.dds>       encode in memory, report PSNR, write nothing
    python ddsbc.py --apply <file-or-dir>     encode and replace, keeping a timestamped backup
"""

import argparse
import datetime
import shutil
import struct
import sys
from pathlib import Path

import numpy as np

DDSD_MIPMAPCOUNT = 0x20000
DDPF_FOURCC = 0x4
DDPF_RGB = 0x40
DDPF_ALPHAPIXELS = 0x1
DDSCAPS_COMPLEX = 0x8
DDSCAPS_TEXTURE = 0x1000
DDSCAPS_MIPMAP = 0x400


class Dds:
    """A minimally-parsed DDS: enough to read uncompressed mip chains and write BC3 ones."""

    def __init__(self, path):
        self.path = Path(path)
        raw = self.path.read_bytes()
        if raw[:4] != b"DDS ":
            raise ValueError("not a DDS")
        (self.size, self.flags, self.height, self.width, self.pitch, self.depth,
         self.mipCount) = struct.unpack_from("<7I", raw, 4)
        (self.pfSize, self.pfFlags) = struct.unpack_from("<2I", raw, 76)
        self.fourcc = raw[84:88]
        (self.rgbBitCount, self.rMask, self.gMask, self.bMask, self.aMask) = struct.unpack_from(
            "<5I", raw, 88)
        self.body = raw[128:]
        if not (self.flags & DDSD_MIPMAPCOUNT) or self.mipCount == 0:
            self.mipCount = 1

    @property
    def compressed(self):
        return bool(self.pfFlags & DDPF_FOURCC)

    def levels(self):
        """Each mip as an (h, w, 4) uint8 RGBA array. Uncompressed input only."""
        if self.compressed:
            raise ValueError("already compressed")
        bytesPerTexel = self.rgbBitCount // 8
        if bytesPerTexel not in (3, 4):
            raise ValueError(f"unsupported bit count {self.rgbBitCount}")

        # Channel order comes from the masks rather than being assumed: Morrowind-era tools wrote both
        # BGRA and RGBA, and guessing swaps red with blue on half the library.
        def shiftOf(mask):
            return (mask & -mask).bit_length() - 1 if mask else None

        order = [shiftOf(self.rMask), shiftOf(self.gMask), shiftOf(self.bMask), shiftOf(self.aMask)]

        out, offset = [], 0
        for i in range(self.mipCount):
            w = max(1, self.width >> i)
            h = max(1, self.height >> i)
            count = w * h * bytesPerTexel
            chunk = self.body[offset : offset + count]
            if len(chunk) < count:
                break
            offset += count
            flat = np.frombuffer(chunk, dtype=np.uint8).reshape(h, w, bytesPerTexel)
            rgba = np.zeros((h, w, 4), dtype=np.uint8)
            for channel, shift in enumerate(order):
                if shift is None:
                    rgba[..., channel] = 255 if channel == 3 else 0
                else:
                    rgba[..., channel] = flat[..., shift // 8]
            out.append(rgba)
        return out


def _blocks(image):
    """Split an (h, w, 4) image into (nblocks, 16, 4), padding partial edge blocks by edge repeat."""
    h, w = image.shape[:2]
    ph, pw = (-h) % 4, (-w) % 4
    if ph or pw:
        image = np.pad(image, ((0, ph), (0, pw), (0, 0)), mode="edge")
        h, w = image.shape[:2]
    bh, bw = h // 4, w // 4
    grid = image.reshape(bh, 4, bw, 4, 4).transpose(0, 2, 1, 3, 4)
    return grid.reshape(bh * bw, 16, 4), bh, bw


def _encodeAlpha(alpha):
    """BC4 alpha blocks: (n, 16) uint8 -> (n, 8) uint8.

    Endpoints are the block's own max and min, and indices are the nearest of the eight interpolated
    values. That is the eight-value mode, which is why a0 must be the larger of the pair.
    """
    n = alpha.shape[0]
    a0 = alpha.max(axis=1).astype(np.int32)
    a1 = alpha.min(axis=1).astype(np.int32)

    # Interpolants for the eight-value mode. Where the block is flat the span is zero, and every index
    # then resolves to the same value, so no special case is needed beyond avoiding the divide.
    span = np.maximum(a0 - a1, 1)
    weights = (np.arange(8, dtype=np.int32) - 1).clip(0, 6)  # index 0 -> a0, 1 -> a1, 2..7 -> ramp
    ramp = a1[:, None] + ((6 - weights[None, :] + 1) * 0)  # placeholder, replaced below

    # Build the eight palette entries explicitly; clearer than trying to fold them into one expression.
    palette = np.empty((n, 8), dtype=np.int32)
    palette[:, 0] = a0
    palette[:, 1] = a1
    for k in range(2, 8):
        palette[:, k] = ((8 - k) * a0 + (k - 1) * a1) // 7

    diff = np.abs(alpha.astype(np.int32)[:, :, None] - palette[:, None, :])
    idx = diff.argmin(axis=2).astype(np.uint64)

    packed = np.zeros(n, dtype=np.uint64)
    for i in range(16):
        packed |= idx[:, i] << np.uint64(3 * i)

    out = np.empty((n, 8), dtype=np.uint8)
    out[:, 0] = a0.astype(np.uint8)
    out[:, 1] = a1.astype(np.uint8)
    for byte in range(6):
        out[:, 2 + byte] = ((packed >> np.uint64(8 * byte)) & np.uint64(0xFF)).astype(np.uint8)
    return out


def _to565(rgb):
    r = (rgb[..., 0].astype(np.uint16) >> 3) & 0x1F
    g = (rgb[..., 1].astype(np.uint16) >> 2) & 0x3F
    b = (rgb[..., 2].astype(np.uint16) >> 3) & 0x1F
    return (r << 11) | (g << 5) | b


def _from565(packed):
    r = ((packed >> 11) & 0x1F).astype(np.int32)
    g = ((packed >> 5) & 0x3F).astype(np.int32)
    b = (packed & 0x1F).astype(np.int32)
    # Replicate high bits into low, which is what hardware does when expanding.
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=-1)


def _encodeColour(rgb):
    """BC1 colour blocks in four-colour mode: (n, 16, 3) uint8 -> (n, 8) uint8.

    Endpoints are the extremes of the block projected onto the line through its colour bounding box
    diagonal. Bounding-box corners alone are a common shortcut and visibly worse on smooth gradients,
    which is most of a normal map, so the projection step is worth its cost here.
    """
    n = rgb.shape[0]
    values = rgb.astype(np.float32)
    low = values.min(axis=1)
    high = values.max(axis=1)
    axis = high - low
    length = np.linalg.norm(axis, axis=1, keepdims=True)
    unit = np.where(length > 1e-6, axis / np.maximum(length, 1e-6), 0.0)

    projection = ((values - low[:, None, :]) * unit[:, None, :]).sum(axis=2)
    minProj = projection.min(axis=1)
    maxProj = projection.max(axis=1)
    c0 = low + unit * maxProj[:, None]
    c1 = low + unit * minProj[:, None]

    p0 = _to565(np.clip(np.rint(c0), 0, 255).astype(np.uint8))
    p1 = _to565(np.clip(np.rint(c1), 0, 255).astype(np.uint8))

    # Four-colour mode requires p0 > p1. Where they are equal the block is flat and either order works.
    swap = p0 < p1
    p0, p1 = np.where(swap, p1, p0), np.where(swap, p0, p1)

    e0 = _from565(p0)
    e1 = _from565(p1)
    palette = np.stack([e0, e1, (2 * e0 + e1) // 3, (e0 + 2 * e1) // 3], axis=1).astype(np.int32)

    diff = values.astype(np.int32)[:, :, None, :] - palette[:, None, :, :]
    idx = (diff * diff).sum(axis=3).argmin(axis=2).astype(np.uint32)

    packed = np.zeros(n, dtype=np.uint32)
    for i in range(16):
        packed |= idx[:, i] << np.uint32(2 * i)

    out = np.empty((n, 8), dtype=np.uint8)
    out[:, 0] = (p0 & 0xFF).astype(np.uint8)
    out[:, 1] = (p0 >> 8).astype(np.uint8)
    out[:, 2] = (p1 & 0xFF).astype(np.uint8)
    out[:, 3] = (p1 >> 8).astype(np.uint8)
    for byte in range(4):
        out[:, 4 + byte] = ((packed >> np.uint32(8 * byte)) & 0xFF).astype(np.uint8)
    return out


def encodeBc3(image):
    blocks, bh, bw = _blocks(image)
    alpha = _encodeAlpha(blocks[..., 3])
    colour = _encodeColour(blocks[..., :3])
    return np.concatenate([alpha, colour], axis=1).tobytes()


def encodeBc5(image):
    """Two independent BC4 blocks, holding red and green.

    This is the right format for a normal map and BC3 is not, which measurement made plain rather than
    theory: BC3's colour half is a BC1 block, and BC1 fits one straight line through a block's RGB. A
    normal map's red and green vary independently of each other, so no single line represents both, and a
    2048-square terrain normal came back at 19.5 dB. BC5 gives each channel its own interpolated ramp,
    which is the same structure the data has.

    Blue and alpha are not stored. Blue is the reconstructable component of a unit normal, and the alpha of
    an `_nh` map carries height that this integration's own comments record as unused. Both are real
    losses, just not ones that show in a path-traced frame.
    """
    blocks, bh, bw = _blocks(image)
    red = _encodeAlpha(blocks[..., 0])
    green = _encodeAlpha(blocks[..., 1])
    return np.concatenate([red, green], axis=1).tobytes()


DXGI_FORMAT_BC5_UNORM = 83


def writeBc5(path, levels, headerForm="dx10"):
    """BC5, in either the legacy RGTC FourCC form or with a DX10 header.

    The distinction is the whole point of this parameter. An ATI2-headered BC5 was written, verified
    well-formed against an independent decoder, and then reached the runtime as nothing at all: OpenMW
    attached the texture, no image arrived, and no warning was raised. OSG's reader contains the strings
    ATI2 and BC5U, but a string in a binary is not a travelled code path.
    
    DX10 is worth trying precisely because OpenMW 0.51 added BC7 and BC6H support, and both are DX10-header
    formats -- so that branch is known to be exercised in this build, where the legacy RGTC branch may not
    be. Same payload either way; only the twenty-byte header differs.
    """
    payload = [encodeBc5(level) for level in levels]
    dx10 = headerForm == "dx10"
    header = bytearray(148 if dx10 else 128)
    header[0:4] = b"DDS "
    h, w = levels[0].shape[:2]
    struct.pack_into("<7I", header, 4, 124,
                     0x1 | 0x2 | 0x4 | 0x80000 | (DDSD_MIPMAPCOUNT if len(levels) > 1 else 0),
                     h, w, max(1, ((w + 3) // 4) * ((h + 3) // 4) * 16), 0, len(levels))
    struct.pack_into("<2I", header, 76, 32, DDPF_FOURCC)
    header[84:88] = b"DX10" if dx10 else b"ATI2"
    caps = DDSCAPS_TEXTURE | ((DDSCAPS_COMPLEX | DDSCAPS_MIPMAP) if len(levels) > 1 else 0)
    struct.pack_into("<I", header, 108, caps)
    if dx10:
        # DDS_HEADER_DXT10: dxgiFormat, resourceDimension (3 = TEXTURE2D), miscFlag, arraySize, miscFlags2
        struct.pack_into("<5I", header, 128, DXGI_FORMAT_BC5_UNORM, 3, 0, 1, 0)
    with open(path, "wb") as fh:
        fh.write(header)
        for block in payload:
            fh.write(block)


def encodeBc1(image):
    blocks, bh, bw = _blocks(image)
    return _encodeColour(blocks[..., :3]).tobytes()


def writeBc1(path, levels):
    """BC1 with the DXT1 FourCC: eight bytes a block, so twice the saving of BC3 or BC7.

    Used for colour textures whose alpha carries nothing. Choosing BC7 for those would be a step sideways in
    size and a step backwards in saving -- BC7 and BC3 are both sixteen bytes a block, and the shortage here
    is memory rather than fidelity. DXT1 is also the format 701 of this install's textures already use, so
    it is the best-travelled path available.
    """
    header = bytearray(128)
    header[0:4] = b"DDS "
    h, w = levels[0].shape[:2]
    struct.pack_into("<7I", header, 4, 124,
                     0x1 | 0x2 | 0x4 | 0x80000 | (DDSD_MIPMAPCOUNT if len(levels) > 1 else 0),
                     h, w, max(1, ((w + 3) // 4) * ((h + 3) // 4) * 8), 0, len(levels))
    struct.pack_into("<2I", header, 76, 32, DDPF_FOURCC)
    header[84:88] = b"DXT1"
    caps = DDSCAPS_TEXTURE | ((DDSCAPS_COMPLEX | DDSCAPS_MIPMAP) if len(levels) > 1 else 0)
    struct.pack_into("<I", header, 108, caps)
    with open(path, "wb") as fh:
        fh.write(header)
        for level in levels:
            fh.write(encodeBc1(level))


def chooseFormat(path, levels):
    """Which format suits this file, or None to leave it alone.

    Three rules, each for a stated reason rather than a preference:

    * A normal map takes BC5. Its red and green vary independently and no single interpolation line fits
      both, which is measurable: BC3 scored 19.5 dB against BC5's 33 dB on the same texture.
    * A colour texture whose alpha never varies takes BC1, at eight bytes a block rather than sixteen.
    * A colour texture that uses its alpha takes BC3, which keeps it.

    Specular maps are skipped outright. RemixScene::roughnessTextureFor only accepts an uncompressed
    GL_RGBA or GL_BGRA source, so compressing one silently removes it from the roughness path -- trading a
    few megabytes for the loss of a feature.
    """
    stem = path.stem.lower()
    if stem.endswith("_spec") or stem.endswith("_diffusespec"):
        return None
    if stem.endswith("_n") or stem.endswith("_nh") or "normal" in stem:
        return "bc5"
    alpha = levels[0][..., 3]
    return "bc3" if alpha.min() != alpha.max() else "bc1"


def writeBc3(path, levels):
    header = bytearray(128)
    header[0:4] = b"DDS "
    h, w = levels[0].shape[:2]
    struct.pack_into("<7I", header, 4, 124,
                     0x1 | 0x2 | 0x4 | 0x80000 | (DDSD_MIPMAPCOUNT if len(levels) > 1 else 0),
                     h, w, max(1, ((w + 3) // 4) * ((h + 3) // 4) * 16, ), 0, len(levels))
    struct.pack_into("<2I", header, 76, 32, DDPF_FOURCC)
    header[84:88] = b"DXT5"
    caps = DDSCAPS_TEXTURE | ((DDSCAPS_COMPLEX | DDSCAPS_MIPMAP) if len(levels) > 1 else 0)
    struct.pack_into("<I", header, 108, caps)
    with open(path, "wb") as fh:
        fh.write(header)
        for level in levels:
            fh.write(encodeBc3(level))


def psnr(a, b):
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    mse = ((a - b) ** 2).mean()
    return float("inf") if mse == 0 else 10.0 * np.log10((255.0 ** 2) / mse)


def bc3Bytes(w, h, mips):
    total = 0
    for i in range(mips):
        lw, lh = max(1, w >> i), max(1, h >> i)
        total += max(1, (lw + 3) // 4) * max(1, (lh + 3) // 4) * 16
    return total


def survey(root):
    root = Path(root)
    files = sorted(root.rglob("*.dds")) if root.is_dir() else [root]
    rows, before, after = [], 0, 0
    for path in files:
        try:
            dds = Dds(path)
        except Exception:
            continue
        if dds.compressed:
            continue
        size = path.stat().st_size
        target = bc3Bytes(dds.width, dds.height, dds.mipCount) + 128
        rows.append((size, target, dds.width, dds.height, dds.mipCount, path))
        before += size
        after += target

    rows.sort(reverse=True, key=lambda r: r[0])
    print(f"uncompressed DDS: {len(rows)}")
    print(f"  on disk now : {before / 1048576:,.0f} MiB")
    print(f"  as BC3      : {after / 1048576:,.0f} MiB")
    print(f"  saving      : {(before - after) / 1048576:,.0f} MiB")
    print()
    for size, target, w, h, mips, path in rows[:15]:
        print(f"  {size / 1048576:7.1f} -> {target / 1048576:6.1f} MiB  {w}x{h} {mips} mips  {path.name}")
    return [r[5] for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--survey")
    ap.add_argument("--verify")
    ap.add_argument("--apply")
    ap.add_argument("--backup", default=r"C:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\backups\dds")
    ap.add_argument("--format", choices=["bc5", "bc3", "bc1", "auto"], default="bc5",
                    help="auto picks per file: bc5 for normals, bc1 for opaque colour, bc3 for colour that "
                         "uses alpha, and skips specular maps")
    ap.add_argument("--header", choices=["dx10", "ati2"], default="dx10",
                    help="BC5 header form; dx10 is the branch OpenMW's newer format support uses")
    ap.add_argument("--only-normals", action="store_true",
                    help="restrict to files named as normal maps. Required for bc5, which keeps only red and "
                         "green -- run over colour textures it would discard blue and alpha outright")
    ap.add_argument("--dry-run", action="store_true", help="list what would be converted, write nothing")
    args = ap.parse_args()

    if args.survey:
        survey(args.survey)
        return 0

    if args.verify:
        dds = Dds(args.verify)
        if dds.compressed:
            print("already compressed")
            return 1
        levels = dds.levels()
        print(f"{Path(args.verify).name}: {dds.width}x{dds.height}, {len(levels)} levels, "
              f"{dds.rgbBitCount}-bit")
        from PIL import Image
        import io
        # Round-trip the top mip only: it dominates the byte count and any encoder fault shows there.
        encoded = encodeBc3(levels[0])
        blob = bytearray(128)
        blob[0:4] = b"DDS "
        struct.pack_into("<7I", blob, 4, 124, 0x1 | 0x2 | 0x4, levels[0].shape[0], levels[0].shape[1],
                         len(encoded), 0, 1)
        struct.pack_into("<2I", blob, 76, 32, DDPF_FOURCC)
        blob[84:88] = b"DXT5"
        struct.pack_into("<I", blob, 108, DDSCAPS_TEXTURE)
        decoded = np.array(Image.open(io.BytesIO(bytes(blob) + encoded)).convert("RGBA"))

        # BC5 measured by decoding its two BC4 halves directly. Pillow has no BC5 reader, and rather than
        # depend on one, each half is decoded as the alpha of a synthetic BC3 block -- the alpha half of BC3
        # *is* a BC4 block, so this exercises the same encoder output that ships.
        bc5 = encodeBc5(levels[0])
        halves = np.frombuffer(bc5, dtype=np.uint8).reshape(-1, 16)
        for name, channel, offset in (("R", 0, 0), ("G", 1, 8)):
            fake = np.zeros((halves.shape[0], 16), dtype=np.uint8)
            fake[:, 0:8] = halves[:, offset : offset + 8]
            # A neutral colour half; only the alpha is read back.
            fake[:, 8:10] = 255
            probe = bytearray(128)
            probe[0:4] = b"DDS "
            struct.pack_into("<7I", probe, 4, 124, 0x1 | 0x2 | 0x4, levels[0].shape[0],
                             levels[0].shape[1], fake.nbytes, 0, 1)
            struct.pack_into("<2I", probe, 76, 32, DDPF_FOURCC)
            probe[84:88] = b"DXT5"
            struct.pack_into("<I", probe, 108, DDSCAPS_TEXTURE)
            got = np.array(Image.open(io.BytesIO(bytes(probe) + fake.tobytes())).convert("RGBA"))
            print(f"  BC5 {name} PSNR: {psnr(levels[0][..., channel], got[..., 3]):.2f} dB")
        print(f"  BC5 size: {levels[0].nbytes / 1048576:.1f} MiB raw -> {len(bc5) / 1048576:.1f} MiB")
        # Both channel orders, because a low figure here is ambiguous: it means either the encoder is wrong
        # or the decoder handed back BGRA and the comparison is. Reporting both tells them apart instead of
        # sending me off to rewrite a working encoder.
        straight = psnr(levels[0][..., :3], decoded[..., :3])
        swapped = psnr(levels[0][..., :3], decoded[..., 2::-1])
        print(f"  RGB  PSNR: {straight:.2f} dB   (channels swapped: {swapped:.2f} dB)")
        print(f"  alpha PSNR: {psnr(levels[0][..., 3], decoded[..., 3]):.2f} dB")
        # Per-channel, which localises a mask misread to the channel it affects.
        for name, i in (("R", 0), ("G", 1), ("B", 2)):
            print(f"    {name}: src mean {levels[0][..., i].mean():6.1f}  "
                  f"decoded mean {decoded[..., i].mean():6.1f}")
        print(f"  size: {levels[0].nbytes / 1048576:.1f} MiB raw -> {len(encoded) / 1048576:.1f} MiB BC3")
        return 0

    if args.apply:
        target = Path(args.apply)
        paths = survey(target) if target.is_dir() else [target]

        if args.only_normals:
            def looksNormal(p):
                s = p.stem.lower()
                return s.endswith("_n") or s.endswith("_nh") or "normal" in s
            before = len(paths)
            paths = [p for p in paths if looksNormal(p)]
            print(f"\nrestricted to normal maps: {len(paths)} of {before}")
        elif args.format == "bc5":
            print("\nrefusing to run bc5 over unfiltered files: it keeps only red and green, so a colour "
                  "texture would lose blue and alpha. Pass --only-normals, or name a single file.")
            return 1

        if args.dry_run:
            for p in paths:
                print(f"  would convert {p}")
            print(f"\n{len(paths)} file(s); nothing written")
            return 0
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backupRoot = Path(args.backup) / stamp
        print()
        done, skipped = 0, 0
        counts = {}
        for path in paths:
            try:
                dds = Dds(path)
                if dds.compressed:
                    continue
                levels = dds.levels()
                if not levels:
                    print(f"  skipped (no levels): {path.name}")
                    continue
                # Chosen before anything is copied, so a file that is going to be skipped does not leave a
                # backup behind suggesting it was touched.
                choice = chooseFormat(path, levels) if args.format == "auto" else args.format
                if choice is None:
                    skipped += 1
                    continue
                backup = backupRoot / path.name
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, backup)
                if choice == "bc5":
                    writeBc5(path, levels, args.header)
                elif choice == "bc1":
                    writeBc1(path, levels)
                else:
                    writeBc3(path, levels)
                counts[choice] = counts.get(choice, 0) + 1
                done += 1
            except Exception as exc:
                print(f"  FAILED {path.name}: {exc}")
        breakdown = ", ".join(f"{fmt} {n}" for fmt, n in sorted(counts.items())) or "none"
        print(f"converted {done} file(s) ({breakdown}); skipped {skipped}; originals in {backupRoot}")
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
