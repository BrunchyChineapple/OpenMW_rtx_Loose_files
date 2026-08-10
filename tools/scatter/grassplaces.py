"""Which regions do the outstanding groundcover plugins cover, and where can they be reached?

Two models are still unharvested and both come from Tamriel Rebuilt plugins, Rem_AT_TR.esp and Rem_RR_TR.esp.
Their region labels in the manifest were inferred from the file names -- "Ashlands (TR)" and "Red Mountain" --
which is a guess, and a wrong one would pick the wrong asset family: a red ash scrub is not what belongs in a
green farming region.

So this reads the plugins instead. A groundcover plugin's CELL records carry the region name in RGNN and the
cell coordinates in DATA, which gives both the true region and where its cells actually are. Named exterior
cells from the loaded masters within the same coordinates give somewhere to travel to.

Also reports which plugin each unrecognised model belongs to, because the sky_flora_* models harvested from the
last run arrived with no region at all -- the survey found no STAT records in Sky_Main_Grass.esp, so its models
are declared somewhere this scanner did not look.
"""

import struct
from collections import defaultdict
from pathlib import Path

CFG = Path.home() / "Documents" / "My Games" / "OpenMW" / "openmw.cfg"

WANTED_PLUGINS = ["Rem_AT_TR.esp", "Rem_RR_TR.esp", "Sky_Main_Grass.esp"]


def cfg_values(key):
    out = []
    for raw in CFG.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith(key):
            out.append(line.split("=", 1)[1].strip().strip('"'))
    return out


def find(name):
    for d in cfg_values("data="):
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


def records(path):
    raw = path.read_bytes()
    off = 0
    while off + 16 <= len(raw):
        tag = raw[off:off + 4]
        (size,) = struct.unpack_from("<I", raw, off + 4)
        yield tag, raw[off + 16:off + 16 + size]
        off += 16 + size


def zstr(data):
    return data.split(b"\0", 1)[0].decode("cp1252", errors="replace")


def scanCells(path):
    """-> region -> list of (x, y); plus every model referenced by STAT/other defs."""
    regions = defaultdict(list)
    models = set()
    for tag, body in records(path):
        if tag == b"STAT":
            for sub, data in subrecords(body):
                if sub == b"MODL":
                    models.add(zstr(data).replace("\\", "/").split("/")[-1].lower())
        elif tag == b"CELL":
            x = y = None
            region = None
            first = True
            for sub, data in subrecords(body):
                if sub == b"DATA" and first and len(data) >= 12:
                    _, x, y = struct.unpack_from("<iii", data, 0)
                    first = False
                elif sub == b"RGNN":
                    region = zstr(data)
            if x is not None:
                regions[region or "(no region)"].append((x, y))
    return regions, models


def namedCells():
    """Named exterior cells from every loaded master, so a coordinate can be turned into a destination."""
    out = []
    for name in cfg_values("content="):
        if not name.lower().endswith((".esm", ".omwgame", ".esp", ".omwaddon")):
            continue
        path = find(name)
        if path is None:
            continue
        try:
            for tag, body in records(path):
                if tag != b"CELL":
                    continue
                cellName = None
                x = y = None
                flags = None
                first = True
                for sub, data in subrecords(body):
                    # The cell's own name is the leading NAME. Every placed object contributes another NAME
                    # after its FRMR, so reading them all leaves the last object's id in place of the cell's
                    # name -- which is how a list of "named cells" ended up full of rocks and flora.
                    if sub == b"FRMR":
                        break
                    if sub == b"NAME" and cellName is None:
                        cellName = zstr(data)
                    elif sub == b"DATA" and first and len(data) >= 12:
                        flags, x, y = struct.unpack_from("<iii", data, 0)
                        first = False
                # Bit 0 set means interior; exteriors with a name are the useful travel targets.
                if cellName and x is not None and flags is not None and not (flags & 0x01):
                    out.append((cellName, x, y))
        except Exception:
            continue
    return out


def main():
    named = namedCells()
    print(f"named exterior cells across the load order: {len(named)}")
    print()

    for pluginName in WANTED_PLUGINS:
        path = find(pluginName)
        if path is None:
            print(f"=== {pluginName}: not found")
            continue
        regions, models = scanCells(path)
        total = sum(len(v) for v in regions.values())
        print(f"=== {pluginName}  ({total} cells touched, {len(models)} models defined)")
        if models:
            print(f"    models: {', '.join(sorted(models))}")
        for region, cells in sorted(regions.items(), key=lambda kv: -len(kv[1])):
            xs = [c[0] for c in cells]
            ys = [c[1] for c in cells]
            cx, cy = sum(xs) // len(xs), sum(ys) // len(ys)
            print(f"    {region:28} {len(cells):5d} cells, x {min(xs)}..{max(xs)}, y {min(ys)}..{max(ys)}")

            # Nearest named exterior cells to the middle of the region's own cells.
            ranked = sorted(named, key=lambda n: (n[1] - cx) ** 2 + (n[2] - cy) ** 2)
            seen = []
            for cellName, nx, ny in ranked:
                if cellName in seen:
                    continue
                seen.append(cellName)
                inside = min(xs) <= nx <= max(xs) and min(ys) <= ny <= max(ys)
                print(f"        {cellName:34} ({nx}, {ny}){'  inside the grass cells' if inside else ''}")
                if len(seen) >= 5:
                    break
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
