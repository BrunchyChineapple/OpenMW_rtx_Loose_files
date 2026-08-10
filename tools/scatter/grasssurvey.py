"""Every grass model the groundcover plugins place, by plugin and by count.

Extending grass past Bitter Coast and the Ascadian Isles needs three facts that only the plugins carry: which
models exist, which region each belongs to, and how heavily each is placed. Placement count matters more than
model count -- a model with a few hundred placements is not worth an asset pairing decision, and one with
150,000 is the first thing a player sees.

Groups by plugin because Remiros splits by region, so the plugin name is the region tag: BC bitter coast, AI
ascadian isles, AC ascadian coast, AL alt, GL grazelands, RR red mountain, AT ashlands, plus _TR variants for
Tamriel Rebuilt. That mapping is what decides which scatter asset suits which model.

Also reports whether the TR plugins place the same meshes as the vanilla ones, since if they do, replacements
already cover Tamriel Rebuilt with no extra work.
"""

import struct
from collections import defaultdict
from pathlib import Path

CFG = Path.home() / "Documents" / "My Games" / "OpenMW" / "openmw.cfg"


def cfg_lines(key):
    """Values for a repeated openmw.cfg key, unquoted.

    data= paths are quoted in this config, and leaving the quotes on makes every plugin lookup miss while
    still looking like a clean run with nothing installed.
    """
    out = []
    for raw in CFG.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith(key):
            out.append(line.split("=", 1)[1].strip().strip('"'))
    return out


def data_dirs():
    return [Path(d) for d in cfg_lines("data=")]


def find(name):
    for d in data_dirs():
        p = d / name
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


def scan(path):
    """-> (id -> model, model -> placement count)"""
    idToModel = {}
    counts = defaultdict(int)

    for tag, body in records(path):
        if tag != b"STAT":
            continue
        ident = model = None
        for sub, data in subrecords(body):
            if sub == b"NAME":
                ident = zstr(data)
            elif sub == b"MODL":
                model = zstr(data)
        if ident and model:
            idToModel[ident.lower()] = model.replace("\\", "/").split("/")[-1].lower()

    for tag, body in records(path):
        if tag != b"CELL":
            continue
        first = True
        pending = None
        for sub, data in subrecords(body):
            if sub == b"NAME" and first:
                first = False
            elif sub == b"FRMR":
                pending = True
            elif sub == b"NAME" and pending:
                ident = zstr(data).lower()
                if ident in idToModel:
                    counts[idToModel[ident]] += 1
                pending = None
    return idToModel, counts


# The nine already paired, so the survey separates done from outstanding.
DONE = {
    "rem_bc_grass_01.nif", "rem_bc_grass_02.nif", "rem_bc_grass_03.nif",
    "rem_ai_grass_01.nif", "rem_ai_grass_01b.nif", "rem_ai_grass_01c.nif",
    "rem_wg_grass_03.nif", "rem_wg_grass_04.nif",
}


def main():
    plugins = cfg_lines("groundcover=")
    print(f"groundcover plugins in load order: {len(plugins)}")
    print()

    perPlugin = {}
    grand = defaultdict(int)
    for name in plugins:
        path = find(name)
        if path is None:
            print(f"  {name}: not found in any data directory")
            continue
        try:
            _, counts = scan(path)
        except Exception as exc:
            print(f"  {name}: failed ({exc})")
            continue
        perPlugin[name] = counts
        for model, n in counts.items():
            grand[model] += n

    print(f"{'plugin':26} {'models':>7} {'placements':>11}   busiest model")
    for name, counts in perPlugin.items():
        if not counts:
            print(f"{name:26} {0:7d} {0:11d}")
            continue
        top = max(counts.items(), key=lambda kv: kv[1])
        print(f"{name:26} {len(counts):7d} {sum(counts.values()):11,}   "
              f"{top[0]} ({top[1]:,})")

    print()
    print(f"{'model':30} {'placements':>11}  status")
    for model, n in sorted(grand.items(), key=lambda kv: -kv[1]):
        status = "paired" if model in DONE else "OUTSTANDING"
        print(f"{model:30} {n:11,}  {status}")

    print()
    outstanding = {m: n for m, n in grand.items() if m not in DONE}
    print(f"{len(grand)} distinct models, {sum(grand.values()):,} placements total")
    print(f"{len(outstanding)} models outstanding, {sum(outstanding.values()):,} placements")

    # Does Tamriel Rebuilt reuse the vanilla meshes?
    trModels, vanillaModels = set(), set()
    for name, counts in perPlugin.items():
        (trModels if "_TR" in name.upper() else vanillaModels).update(counts)
    print()
    print(f"TR plugins place {len(trModels)} models; {len(trModels & vanillaModels)} of them are also placed "
          f"by the vanilla plugins")
    trOnly = trModels - vanillaModels
    if trOnly:
        print(f"TR-only models ({len(trOnly)}): {', '.join(sorted(trOnly))}")
    else:
        print("No TR-only models: replacing the vanilla meshes covers Tamriel Rebuilt automatically.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
