"""Validate a BC5 file against a real decoder, in both header forms, before asking anyone to run a game.

The first BC5 attempt used the legacy ATI2 FourCC and vanished silently: OpenMW attached the texture but no
image reached the runtime and nothing warned. That left two possibilities that look identical from the log
-- my encoder wrote a malformed file, or the loader does not honour that header form. Guessing between them
costs a play session per guess.

Pillow decodes both BC5 spellings, so both questions are answerable here. A file Pillow reads correctly is
well-formed, which pins any remaining failure on the loader; and if only one header form reads, that is the
one to ship.

DX10 is the interesting form because OpenMW 0.51 added BC7 and BC6H support, and those are DX10-header
formats -- so that is the path its patched reader demonstrably exercises, whereas the legacy RGTC FourCC
branch may simply be untravelled.
"""

import io
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from ddsbc import Dds, encodeBc5, psnr  # noqa: E402

DDPF_FOURCC = 0x4
DDSCAPS_TEXTURE = 0x1000
DXGI_FORMAT_BC5_UNORM = 83


def header(width, height, mips, fourcc, dx10Format=None):
    size = 148 if dx10Format is not None else 128
    buf = bytearray(size)
    buf[0:4] = b"DDS "
    linear = max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * 16
    flags = 0x1 | 0x2 | 0x4 | 0x80000 | (0x20000 if mips > 1 else 0)
    struct.pack_into("<7I", buf, 4, 124, flags, height, width, linear, 0, mips)
    struct.pack_into("<2I", buf, 76, 32, DDPF_FOURCC)
    buf[84:88] = fourcc
    caps = DDSCAPS_TEXTURE | ((0x8 | 0x400) if mips > 1 else 0)
    struct.pack_into("<I", buf, 108, caps)
    if dx10Format is not None:
        # DDS_HEADER_DXT10: format, resourceDimension (3 = TEXTURE2D), miscFlag, arraySize, miscFlags2
        struct.pack_into("<5I", buf, 128, dx10Format, 3, 0, 1, 0)
    return bytes(buf)


def tryDecode(label, blob, reference):
    try:
        image = Image.open(io.BytesIO(blob))
        image.load()
        got = np.array(image.convert("RGBA"))
    except Exception as exc:
        print(f"  {label:<22} DECODE FAILED: {exc}")
        return
    r = psnr(reference[..., 0], got[..., 0])
    g = psnr(reference[..., 1], got[..., 1])
    print(f"  {label:<22} decoded {got.shape[1]}x{got.shape[0]}  R {r:.2f} dB  G {g:.2f} dB")


def main():
    if len(sys.argv) < 2:
        print("usage: ddscheck.py <uncompressed.dds>")
        return 1

    dds = Dds(sys.argv[1])
    if dds.compressed:
        print("source is already compressed")
        return 1
    levels = dds.levels()
    top = levels[0]
    print(f"{Path(sys.argv[1]).name}: {dds.width}x{dds.height}, {len(levels)} levels")

    payload = encodeBc5(top)
    h, w = top.shape[:2]

    # Legacy 3Dc spelling, which is what the failed attempt used.
    tryDecode("ATI2 (legacy)", header(w, h, 1, b"ATI2") + payload, top)
    # The other legacy spelling some tools write.
    tryDecode("BC5U (legacy)", header(w, h, 1, b"BC5U") + payload, top)
    # DX10 header, the form OpenMW's newer format support goes through.
    tryDecode("DX10 BC5_UNORM", header(w, h, 1, b"DX10", DXGI_FORMAT_BC5_UNORM) + payload, top)

    print()
    print("A form that decodes here is well-formed; if it still does not reach the runtime, the loader is")
    print("the reason rather than the file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
