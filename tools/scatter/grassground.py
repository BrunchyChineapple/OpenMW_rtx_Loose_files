"""Where is the ground in a grass model's local space? Settle it from the plugins, not by eye.

The replacements land in the same box as the blade they replace -- verified by reproducing the runtime's own
ComputeRelativeTransform call -- yet they render small and apparently floating. So the box is not the
question; the question is which z inside that box is the ground.

Two readings, and they differ by 22-31 units:

  * ground at local z = 0, the blade's pivot, with geometry hanging below it as slope tolerance. Then a
    replacement must be lifted so its floor sits at 0, and putting its floor at the blade's minimum sinks it.
  * ground at the blade's minimum z. Then the current placement is right and something else is wrong.

The engine's own comment claims the first and the generated transform implements the second, so one of them is
wrong and reasoning cannot tell me which.

The plugins can. A groundcover plugin places each blade with an explicit position, and the LAND record for the
cell carries the terrain height at that position. placementZ - terrainZ is the pivot's height above ground,
which is exactly the number in dispute -- near zero means the pivot is on the ground, near +24 means the
pivot floats and the blade's minimum is the ground.

Reads the same plugins the game loads, resolved through openmw.cfg, so this measures the user's actual setup.
"""

import argparse
import struct
from pathlib import Path

CFG = Path.home() / "Documents" / "My Games" / "OpenMW" / "openmw.cfg"

CELL_SIZE = 8192.0
LAND_SIZE = 65
# VHGT stores a base height plus signed byte deltas, both scaled by 8.
HEIGHT_SCALE = 8.0


def data_dirs():
    dirs = []
    for raw in CFG.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("data=") or line.startswith("data ="):
            value = line.split("=", 1)[1].strip().strip('"')
            if value not in dirs:
                dirs.append(value)
    return dirs


def content_files():
    """Both lists, in load order.

    Groundcover plugins are declared with their own key and are not part of the content list, so reading only
    content finds no grass at all. The terrain runs the other way: LAND records live in the content files,
    while the groundcover plugins carry the placements. Both halves are needed to compare a placement against
    the ground under it.
    """
    names = []
    for raw in CFG.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        for key in ("content=", "groundcover="):
            if line.startswith(key):
                name = line.split("=", 1)[1].strip()
                if name not in names:
                    names.append(name)
    return names


def find_file(name):
    for d in data_dirs():
        p = Path(d) / name
        if p.exists():
            return p
    return None


def subrecords(blob):
    off = 0
    while off + 8 <= len(blob):
        tag = blob[off:off + 4]
        (size,) = struct.unpack_from("<I", blob, off + 4)
        yield tag, blob[off + 8:off + 8 + size]
        off += 8 + size


def zstring(data):
    return data.split(b"\0", 1)[0].decode("cp1252", errors="replace")


def records(path):
    raw = path.read_bytes()
    off = 0
    while off + 16 <= len(raw):
        tag = raw[off:off + 4]
        (size,) = struct.unpack_from("<I", raw, off + 4)
        yield tag, raw[off + 16:off + 16 + size]
        off += 16 + size


def decodeVhgt(data):
    """VHGT -> 65x65 grid of world heights."""
    if len(data) < 4 + LAND_SIZE * LAND_SIZE:
        return None
    (base,) = struct.unpack_from("<f", data, 0)
    deltas = struct.unpack_from("<%db" % (LAND_SIZE * LAND_SIZE), data, 4)
    grid = [[0.0] * LAND_SIZE for _ in range(LAND_SIZE)]
    rowStart = base
    k = 0
    for y in range(LAND_SIZE):
        # Each row starts from the running total of the first column, then accumulates across.
        rowStart += deltas[k]
        run = rowStart
        grid[y][0] = run * HEIGHT_SCALE
        k += 1
        for x in range(1, LAND_SIZE):
            run += deltas[k]
            grid[y][x] = run * HEIGHT_SCALE
            k += 1
    return grid


def terrainHeight(grid, x, y, cellX, cellY):
    """Bilinear sample of the cell's height grid at world x/y."""
    fx = (x - cellX * CELL_SIZE) / CELL_SIZE * (LAND_SIZE - 1)
    fy = (y - cellY * CELL_SIZE) / CELL_SIZE * (LAND_SIZE - 1)
    fx = min(max(fx, 0.0), LAND_SIZE - 1.0)
    fy = min(max(fy, 0.0), LAND_SIZE - 1.0)
    x0, y0 = int(fx), int(fy)
    x1, y1 = min(x0 + 1, LAND_SIZE - 1), min(y0 + 1, LAND_SIZE - 1)
    tx, ty = fx - x0, fy - y0
    h = (grid[y0][x0] * (1 - tx) * (1 - ty) + grid[y0][x1] * tx * (1 - ty)
         + grid[y1][x0] * (1 - tx) * ty + grid[y1][x1] * tx * ty)
    return h


def scanPlugin(path, wanted, landByCell, samples, limit):
    """Collect placement heights above terrain for the wanted object ids."""
    for tag, body in records(path):
        if tag == b"LAND":
            cx = cy = None
            grid = None
            for sub, data in subrecords(body):
                if sub == b"INTV" and len(data) >= 8:
                    cx, cy = struct.unpack_from("<ii", data, 0)
                elif sub == b"VHGT":
                    grid = decodeVhgt(data)
            if cx is not None and grid is not None:
                landByCell[(cx, cy)] = grid
            continue

        if tag != b"CELL":
            continue

        cellX = cellY = 0
        first = True
        pending = None
        for sub, data in subrecords(body):
            if sub == b"DATA" and len(data) >= 12 and first:
                _, cellX, cellY = struct.unpack_from("<iii", data, 0)
                first = False
            elif sub == b"FRMR":
                pending = None
            elif sub == b"NAME" and not first:
                pending = zstring(data).lower()
            elif sub == b"DATA" and pending is not None and len(data) >= 24:
                px, py, pz = struct.unpack_from("<fff", data, 0)
                if pending in wanted and len(samples.setdefault(pending, [])) < limit:
                    samples[pending].append((cellX, cellY, px, py, pz))
                pending = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=40, help="samples per model")
    args = ap.parse_args()

    # The grass object ids come from the STAT records whose model is one of the pilot meshes.
    pilots = {
        "rem_bc_grass_01.nif", "rem_bc_grass_02.nif", "rem_bc_grass_03.nif",
        "rem_ai_grass_01.nif", "rem_ai_grass_01b.nif", "rem_ai_grass_01c.nif",
        "rem_wg_grass_03.nif", "rem_wg_grass_04.nif",
    }

    plugins = [find_file(n) for n in content_files()]
    plugins = [p for p in plugins if p is not None]

    # Map object id -> model, over every plugin, so references can be attributed to a mesh.
    idToModel = {}
    for p in plugins:
        if p.suffix.lower() not in (".esp", ".esm", ".omwaddon", ".omwgame"):
            continue
        try:
            for tag, body in records(p):
                if tag != b"STAT":
                    continue
                ident = model = None
                for sub, data in subrecords(body):
                    if sub == b"NAME":
                        ident = zstring(data)
                    elif sub == b"MODL":
                        model = zstring(data)
                if ident and model:
                    leaf = model.replace("\\", "/").split("/")[-1].lower()
                    if leaf in pilots:
                        idToModel[ident.lower()] = leaf
        except Exception as exc:
            print(f"  (skipped {p.name}: {exc})")

    if not idToModel:
        print("found no STAT records for the pilot grass models")
        return 1

    landByCell = {}
    samples = {}
    for p in plugins:
        if p.suffix.lower() not in (".esp", ".esm", ".omwaddon", ".omwgame"):
            continue
        try:
            scanPlugin(p, set(idToModel), landByCell, samples, args.limit)
        except Exception as exc:
            print(f"  (skipped {p.name}: {exc})")

    print(f"land grids: {len(landByCell)} cells; models with placements: {len(samples)}")
    print()
    # Aggregate by model, not by object id: several ids across several plugins share one mesh, and per-id rows
    # just repeat the same answer without showing its spread.
    byModel = {}
    for ident, rows in samples.items():
        model = idToModel[ident]
        for cellX, cellY, px, py, pz in rows:
            grid = landByCell.get((cellX, cellY))
            if grid is None:
                continue
            byModel.setdefault(model, []).append(pz - terrainHeight(grid, px, py, cellX, cellY))

    print(f"{'model':24} {'n':>5} {'median':>8} {'p10':>8} {'p90':>8}   ground plane in local z")
    for model, deltas in sorted(byModel.items()):
        deltas.sort()
        n = len(deltas)
        mid = deltas[n // 2]
        p10 = deltas[max(0, int(n * 0.10))]
        p90 = deltas[min(n - 1, int(n * 0.90))]
        print(f"{model:24} {n:5d} {mid:8.2f} {p10:8.2f} {p90:8.2f}   {-mid:8.2f}")

    print()
    print("Near zero means the blade's pivot is the ground, so a replacement's floor belongs at local z = 0")
    print("and the blade's negative minimum is geometry hanging below the ground on purpose.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
