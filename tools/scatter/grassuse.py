"""Which grass models does a groundcover plugin actually place, and how often?

Two of the eight pilot models never appeared in the runtime log. That is either "you did not walk where
they are" or "nothing places them", and those call for opposite responses -- more walking, or dropping them
from the replacement list. Guessing wastes a trip either way, so this reads the plugins.

A groundcover plugin is an ordinary TES3 plugin: STAT records define the grass objects (NAME is the id,
MODL the mesh) and CELL records reference them. Inside a cell, each placed object is an FRMR subrecord
followed by a NAME giving the object id -- which is why the cell's own leading NAME has to be skipped, or
every cell counts as a reference to an object called after itself.
"""

import argparse
import struct
from pathlib import Path

CFG = Path.home() / "Documents" / "My Games" / "OpenMW" / "openmw.cfg"


def data_dirs():
    dirs = []
    for raw in CFG.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("data=") or line.startswith("data ="):
            value = line.split("=", 1)[1].strip().strip('"')
            if value not in dirs:
                dirs.append(value)
    return dirs


def find_plugin(name):
    for d in data_dirs():
        p = Path(d) / name
        if p.is_file():
            return p
        # Case can differ from the load order entry.
        parent = Path(d)
        if parent.is_dir():
            for f in parent.iterdir():
                if f.is_file() and f.name.lower() == name.lower():
                    return f
    return None


def subrecords(blob):
    off, n = 0, len(blob)
    while off + 8 <= n:
        name = blob[off : off + 4]
        (size,) = struct.unpack_from("<I", blob, off + 4)
        off += 8
        yield name, blob[off : off + size]
        off += size


def zstring(data):
    return data.split(b"\0", 1)[0].decode("cp1252", errors="replace")


def scan(path):
    """STAT id -> model, and STAT id -> placement count across all cells."""
    models, counts = {}, {}
    raw = path.read_bytes()
    off, n = 0, len(raw)
    while off + 16 <= n:
        rec = raw[off : off + 4]
        (size,) = struct.unpack_from("<I", raw, off + 4)
        body = raw[off + 16 : off + 16 + size]
        off += 16 + size

        if rec == b"STAT":
            ident, model = None, None
            for sub, data in subrecords(body):
                if sub == b"NAME":
                    ident = zstring(data)
                elif sub == b"MODL":
                    model = zstring(data)
            if ident:
                models[ident.lower()] = model or ""

        elif rec == b"CELL":
            # Only NAMEs that follow an FRMR are object references; the first NAME is the cell's own.
            seen_frmr = False
            for sub, data in subrecords(body):
                if sub == b"FRMR":
                    seen_frmr = True
                elif sub == b"NAME" and seen_frmr:
                    ident = zstring(data).lower()
                    counts[ident] = counts.get(ident, 0) + 1

    return models, counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plugins", nargs="+", help="e.g. Rem_AI.esp Rem_BC.esp")
    ap.add_argument("--match", default="", help="only report models whose path contains this")
    args = ap.parse_args()

    for name in args.plugins:
        path = find_plugin(name)
        print(f"=== {name}")
        if path is None:
            print("  not found in any data directory")
            continue

        models, counts = scan(path)
        print(f"  {len(models)} STAT record(s), {sum(counts.values())} placement(s)")

        # Group placements by model rather than by object id: several ids can share one mesh, and the mesh
        # is what a replacement is keyed on.
        per_model = {}
        for ident, model in models.items():
            key = model.lower().replace("\\", "/")
            if args.match and args.match.lower() not in key:
                continue
            per_model.setdefault(key, [0, 0])
            per_model[key][0] += counts.get(ident, 0)
            per_model[key][1] += 1

        for model in sorted(per_model, key=lambda m: -per_model[m][0]):
            placements, ids = per_model[model]
            flag = "  <-- never placed" if placements == 0 else ""
            print(f"    {placements:7d} placement(s)  {ids:2d} id(s)  {model}{flag}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
