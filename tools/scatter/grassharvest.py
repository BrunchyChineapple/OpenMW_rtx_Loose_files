"""Accumulate grass mesh hashes across runs, so extending coverage does not need one heroic play session.

A replacement binds to the hash the engine computes from submitted geometry, and the engine only logs a model's
hash the first time it submits it -- which means being near it. There are 29 models across 16 groundcover
plugins covering the whole island, Solstheim and Tamriel Rebuilt, and openmw.log is rewritten every launch, so
a single log is always a partial picture.

This merges whatever the current log saw into a manifest that persists, reports what is new, and lists what is
still missing against the plugin survey. Play normally, run this after, and coverage grows. The alternative --
computing hashes offline from the NIFs -- would mean reproducing OpenMW's mesh optimiser and vertex layout
exactly, which is far more fragile than reading the number the engine already prints.

The manifest is the input to grasslayer.py, so a harvested model can be paired without editing any table.
"""

import argparse
import json
import re
from pathlib import Path

LOG = Path.home() / "Documents" / "My Games" / "OpenMW" / "openmw.log"
MANIFEST = Path(__file__).with_name("grasshashes.json")

LINE = re.compile(
    r"\[Remix grass\] (?P<model>[^ ]+) -> mesh 0x(?P<hash>[0-9a-f]+), "
    r"(?P<copies>\d+) copies in the chunk that introduced it; "
    r"blade extent (?P<x>[\d.]+) x (?P<y>[\d.]+) x (?P<z>[\d.]+) units, "
    r"base z (?P<base>-?[\d.]+)"
)

# Every model the groundcover plugins place, with placement counts, from grasssurvey.py. Kept here so the
# harvest can say what is still missing without re-reading several hundred megabytes of plugins.
EXPECTED = {
    "rem_gl_grass_01b.nif": 393310, "rem_at_grass.nif": 263870, "rem_wg_grass_04.nif": 187549,
    "rem_wg_grass_03.nif": 180929, "rem_gl_grass_01.nif": 167316, "rem_ai_grass_01.nif": 161270,
    "rem_ac_grass_01.nif": 108554, "rem_al_grass.nif": 106553, "rem_sol_grass_01.nif": 104361,
    "rem_gl_grass_01c.nif": 100827, "rem_bc_grass_01.nif": 86088, "rem_sol_grass_02.nif": 67538,
    "rem_rr_grass_02.nif": 62902, "rem_bc_grass_03.nif": 61675, "rem_ai_grass_01c.nif": 61309,
    "rem_wg_grass_01.nif": 51547, "rem_wg_grass_02.nif": 49042, "rem_wg_grass_01b.nif": 44176,
    "rem_ai_grass_01b.nif": 42972, "rem_wg_grass_02b.nif": 42316, "rem_rr_grass_01.nif": 41963,
    "rem_al_grass_b.nif": 35237, "rem_sol_grass_01b.nif": 35169, "rem_bc_grass_02.nif": 34835,
    "rem_sol_grass_02b.nif": 26664, "rem_ac_grass_03.nif": 26040, "rem_ac_grass_04.nif": 25352,
    "rem_al_rock.nif": 17962, "rem_ai_grass_02.nif": 3680,
}

# Region from the model name, which is how Remiros splits the plugins.
REGIONS = {
    "bc": "Bitter Coast", "ai": "Ascadian Isles", "ac": "Azura's Coast", "al": "Ashlands",
    "gl": "Grazelands", "wg": "West Gash", "rr": "Roth Roryn", "at": "Aanthirin",
    "sol": "Solstheim",
}
# The two Tamriel Rebuilt entries above were guessed from file names, and both guesses were wrong. Read from
# the plugins' own CELL records instead, via grassplaces.py: Rem_AT_TR puts 184 of its 185 cells in Aanthirin,
# a green farming region rather than any kind of ashland, and Rem_RR_TR puts 117 in Roth Roryn, which is the
# red rocky one. Backwards, those two would have laid red ash scrub over farmland.


# Hashes recorded in earlier sessions whose log is long gone. Seeded so the manifest does not lose coverage
# that has already been verified in game, and tagged with provenance because two of them carry footprint
# figures that were estimated rather than read from a log line -- the West Gash pair was paired before the
# extent was being logged, so their X/Y are approximate and their heights and base z are not.
SEED = {
    "B18573DEFD3C212A": dict(model="rem_ai_grass_01b.nif", extentX=181.4, extentY=185.117,
                             height=45.6937, baseZ=-22.0096, source="earlier session"),
    "78DEF2A699DD90E0": dict(model="rem_ai_grass_01b.nif", extentX=20.9442, extentY=18.4178,
                             height=33.5232, baseZ=-23.8311, source="earlier session, second sub-mesh"),
    "C0F3FD7BBDD79264": dict(model="rem_wg_grass_03.nif", extentX=34.0, extentY=43.0,
                             height=27.2477, baseZ=-35.4379, source="earlier session, footprint estimated"),
    "A2970D350CA43C2F": dict(model="rem_wg_grass_04.nif", extentX=58.0, extentY=62.0,
                             height=29.6491, baseZ=-35.892, source="earlier session, footprint estimated"),
}


def region_of(model):
    """Region for a model, from its name.

    sky_flora_* comes from Sky_Main_Grass.esp, which is Skyrim: Home of the Nords. That plugin defines no STAT
    records of its own, which is why the plugin survey reported zero models for it while the runtime plainly
    submitted thirteen; it places statics declared elsewhere. Its 645 cells span Druadach Highlands, Vorndgad
    Forest, Lorchwuir Heath, Midkarth, Falkheim and Sundered Hills, so the model name cannot narrow it below
    the province.
    """
    if model.startswith("sky_flora"):
        return "Skyrim (Home of the Nords)"
    m = re.match(r"rem_([a-z]+)_", model)
    return REGIONS.get(m.group(1), "unknown") if m else "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=str(LOG), help="openmw.log to harvest")
    ap.add_argument("--apply", action="store_true", help="write the manifest")
    args = ap.parse_args()

    manifest = {}
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        # Re-derive the region on every run rather than trusting what was stored. Two region labels were wrong
        # when they were first written, and entries whose log line is long gone would keep the old label
        # forever otherwise.
        for entry in manifest.values():
            entry["region"] = region_of(entry["model"])

    before = set(manifest)
    logPath = Path(args.log)
    if not logPath.exists():
        print(f"log not found: {logPath}")
        return 1

    seen = 0
    for raw in logPath.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LINE.search(raw)
        if not m:
            continue
        seen += 1
        model = m.group("model").replace("\\", "/").split("/")[-1].lower()
        entry = {
            "hash": m.group("hash").upper().rjust(16, "0"),
            "model": model,
            "region": region_of(model),
            "extentX": float(m.group("x")),
            "extentY": float(m.group("y")),
            "height": float(m.group("z")),
            "baseZ": float(m.group("base")),
            "placements": EXPECTED.get(model, 0),
        }
        # A model can submit more than one sub-mesh, each its own hash, so key on the hash not the model.
        manifest[entry["hash"]] = entry

    # Seed only what the log has not already provided, so a fresh log line always wins over a carried-over
    # figure.
    for h, e in SEED.items():
        if h in manifest:
            continue
        manifest[h] = dict(e, hash=h, region=region_of(e["model"]),
                           placements=EXPECTED.get(e["model"], 0))

    added = sorted(set(manifest) - before)
    print(f"log lines matched: {seen}    manifest entries: {len(manifest)}    new this harvest: {len(added)}")
    if added:
        print()
        for h in added:
            e = manifest[h]
            print(f"  + {e['model']:26} {h}  {e['region']}")

    # Which expected models still have no hash at all.
    haveModels = {e["model"] for e in manifest.values()}
    missing = {m: n for m, n in EXPECTED.items() if m not in haveModels}
    print()
    print(f"{'still missing':30} {'placements':>11}  region")
    for model, n in sorted(missing.items(), key=lambda kv: -kv[1]):
        print(f"  {model:28} {n:11,}  {region_of(model)}")
    covered = sum(n for m, n in EXPECTED.items() if m in haveModels)
    total = sum(EXPECTED.values())
    print()
    # Counted against EXPECTED only. Counting every harvested model against it printed "42 of 29", because
    # models from plugins outside the Remiros set -- Skyrim: Home of the Nords -- are harvested too and are not
    # in that list.
    fromExpected = haveModels & set(EXPECTED)
    extra = haveModels - set(EXPECTED)
    print(f"{len(fromExpected)} of {len(EXPECTED)} Remiros models harvested, "
          f"{covered:,} of {total:,} placements ({covered / total:.0%})")
    if extra:
        print(f"plus {len(extra)} model(s) from other groundcover plugins, placement counts unknown:")
        for model in sorted(extra):
            print(f"  {model}")

    byRegion = {}
    for model, n in missing.items():
        byRegion[region_of(model)] = byRegion.get(region_of(model), 0) + n
    if byRegion:
        print()
        print("Where to walk next, by outstanding placements:")
        for r, n in sorted(byRegion.items(), key=lambda kv: -kv[1]):
            print(f"  {r:20} {n:11,}")

    if args.apply:
        MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        print()
        print(f"wrote {MANIFEST}")
    else:
        print()
        print("dry run; pass --apply to write the manifest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
