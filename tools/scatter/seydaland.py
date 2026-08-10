"""Which land textures does Seyda Neen actually use?

The user wants a landscape texture pack installed everywhere EXCEPT Seyda Neen, whose ground must stay
vanilla because the scatter placement is tied to those textures. A landscape texture is a single shared
file, so any texture Seyda Neen paints with cannot be replaced anywhere without also being replaced there.
The job is therefore to find that exact set and pull those files out of the pack.

Guessing by name prefix is not good enough. "Bitter Coast" textures are named tx_bc_*, but the town also
uses road, rock and grass textures that carry other prefixes, and some tx_bc_* files may not appear near
the town at all. So this reads the land records.

Format rules taken from OpenMW's own source rather than assumed:
  * apps/openmw/mwworld/store.cpp -- Store<ESM::LandTexture>::search looks up {plugin, index} with no
    fallback, so a LAND record's indices resolve against the LTEX records of the plugin that provided
    that LAND record, not against a global table.
  * components/esmterrain/storage.cpp:380 -- "All vtex ids are +1 compared to the ltex ids".
  * components/esmterrain/storage.cpp:42 -- "vtex 0 is always the base texture, regardless of plugin",
    which is _land_default.

Records are TES3: a 16-byte header (4s name, uint32 size, 8 bytes unused) then `size` bytes of
subrecords, each a 4s name and uint32 size.
"""

import argparse
import struct
import sys
from pathlib import Path

CFG = Path.home() / "Documents" / "My Games" / "OpenMW" / "openmw.cfg"


def read_cfg(cfg_path):
    """Data directories and content files, in load order."""
    data_dirs, content = [], []
    for raw in cfg_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("data=") or line.startswith("data ="):
            value = line.split("=", 1)[1].strip().strip('"')
            if value not in data_dirs:
                data_dirs.append(value)
        elif line.startswith("content=") or line.startswith("content ="):
            content.append(line.split("=", 1)[1].strip())
    return data_dirs, content


def resolve_plugins(data_dirs, content):
    """Map each content entry to a file on disk. Later data dirs win, matching OpenMW's VFS."""
    index = {}
    for d in data_dirs:
        p = Path(d)
        if not p.is_dir():
            continue
        for f in p.iterdir():
            if f.is_file():
                index[f.name.lower()] = f

    resolved, missing = [], []
    for name in content:
        # omwscripts are Lua manifests and hold no records.
        if name.lower().endswith(".omwscripts"):
            continue
        f = index.get(name.lower())
        if f is None:
            missing.append(name)
        else:
            resolved.append((name, f))
    return resolved, missing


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


def parse_plugin(path):
    """LTEX index->filename, LAND (x,y)->vtex set, and exterior cell name->(x,y)."""
    ltex, land, cells = {}, {}, {}
    raw = path.read_bytes()
    off, n = 0, len(raw)
    while off + 16 <= n:
        rec = raw[off : off + 4]
        (size,) = struct.unpack_from("<I", raw, off + 4)
        body = raw[off + 16 : off + 16 + size]
        off += 16 + size

        if rec == b"LTEX":
            name, idx, filename = None, None, None
            for sub, data in subrecords(body):
                if sub == b"NAME":
                    name = zstring(data)
                elif sub == b"INTV" and len(data) >= 4:
                    (idx,) = struct.unpack_from("<I", data, 0)
                elif sub == b"DATA":
                    filename = zstring(data)
            if idx is not None:
                ltex[idx] = filename or name or ""

        elif rec == b"LAND":
            xy, vtex = None, None
            for sub, data in subrecords(body):
                if sub == b"INTV" and len(data) >= 8:
                    xy = struct.unpack_from("<ii", data, 0)
                elif sub == b"VTEX" and len(data) >= 512:
                    vtex = set(struct.unpack_from("<256H", data, 0))
            if xy is not None and vtex is not None:
                land[xy] = vtex

        elif rec == b"CELL":
            name, grid, interior = None, None, False
            for sub, data in subrecords(body):
                if sub == b"NAME":
                    name = zstring(data)
                elif sub == b"DATA" and len(data) >= 12:
                    flags, gx, gy = struct.unpack_from("<Iii", data, 0)
                    interior = bool(flags & 0x01)
                    grid = (gx, gy)
            if name and grid is not None and not interior:
                cells.setdefault(name.lower(), set()).add(grid)

    return ltex, land, cells


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--town", default="seyda neen")
    ap.add_argument("--explain", action="store_true",
                    help="print each cell with the plugin that supplied its land record")
    ap.add_argument("--radius", type=int, default=2,
                    help="cells of margin around the named cells, since the ground around town is visible "
                         "from it and shares its textures")
    args = ap.parse_args()

    data_dirs, content = read_cfg(CFG)
    plugins, missing = resolve_plugins(data_dirs, content)
    print(f"data dirs: {len(data_dirs)}   content entries with records: {len(plugins)}")
    if missing:
        print(f"  not found on disk ({len(missing)}): {', '.join(missing[:5])}")

    # Later plugins override earlier ones per cell, so keep the last writer and the table to read it with.
    owner_ltex = {}
    cell_vtex = {}
    town_cells = set()
    ltex_by_plugin = {}

    for name, path in plugins:
        try:
            ltex, land, cells = parse_plugin(path)
        except Exception as exc:  # a malformed plugin must not stop the scan
            print(f"  ! {name}: {exc}")
            continue
        ltex_by_plugin[name] = ltex
        for xy, vtex in land.items():
            cell_vtex[xy] = vtex
            owner_ltex[xy] = name
        for cname, grids in cells.items():
            if args.town in cname:
                town_cells |= grids

    print(f"\nland records: {len(cell_vtex)} cells;  plugins defining land textures: "
          f"{sum(1 for t in ltex_by_plugin.values() if t)}")

    if not town_cells:
        print(f"no exterior cell named '{args.town}' found")
        return 1

    print(f"\ncells named '{args.town}': {sorted(town_cells)}")
    targets = set()
    for (gx, gy) in town_cells:
        for dx in range(-args.radius, args.radius + 1):
            for dy in range(-args.radius, args.radius + 1):
                targets.add((gx + dx, gy + dy))
    print(f"with radius {args.radius}: {len(targets)} cells")

    # Resolve each cell's indices with the table belonging to the plugin that supplied that cell.
    used = {}
    unresolved = []
    for xy in sorted(targets):
        vtex = cell_vtex.get(xy)
        if vtex is None:
            continue
        plugin = owner_ltex[xy]
        table = ltex_by_plugin.get(plugin, {})
        for v in sorted(vtex):
            if v == 0:
                used.setdefault("_land_default", set()).add(xy)
                continue
            filename = table.get(v - 1)
            if filename is None:
                unresolved.append((xy, plugin, v))
                continue
            stem = Path(filename.replace("\\", "/")).stem.lower()
            used.setdefault(stem, set()).add(xy)

    print(f"\n=== {len(used)} land textures used in and around {args.town.title()}")
    for stem in sorted(used):
        print(f"  {stem:<34} {len(used[stem])} cell(s)")

    if unresolved:
        print(f"\n! {len(unresolved)} index/plugin pairs did not resolve to a texture; "
              f"first few: {unresolved[:5]}")

    if args.explain:
        # Per cell, who supplied the land record and what its indices resolved to. A cell whose textures
        # belong to a different province is the signature of a plugin whose LTEX indices do not agree with
        # the land data it ships -- worth seeing before trusting any of this.
        print("\n=== per-cell detail")
        for xy in sorted(targets):
            vtex = cell_vtex.get(xy)
            if vtex is None:
                print(f"  {str(xy):<12} (no land record)")
                continue
            plugin = owner_ltex[xy]
            table = ltex_by_plugin.get(plugin, {})
            names = []
            for v in sorted(vtex):
                if v == 0:
                    names.append("_land_default")
                else:
                    fn = table.get(v - 1)
                    names.append(Path(fn.replace("\\", "/")).stem.lower() if fn else f"<unresolved {v}>")
            print(f"  {str(xy):<12} {plugin}")
            print(f"       {', '.join(names)}")

    out = Path(sys.argv[0]).with_name("seyda_land_textures.txt")
    out.write_text("\n".join(sorted(used)) + "\n", encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
