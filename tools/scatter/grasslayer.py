"""Write the grass replacement layer for every harvested groundcover model.

Driven by the harvested manifest plus a region policy, not a hand-written table per model. There are 29 models
across 16 groundcover plugins and 2.59M placements; pairing each by hand was fine for nine and does not scale,
and the last hand-typed table had NettleMedium's Z extent where its Y-up height belonged, which made one
replacement a quarter too short.

So the inputs are:
  * grasshashes.json, accumulated by grassharvest.py from the engine's own [Remix grass] lines -- mesh hash,
    patch footprint, blade height and base z, per model
  * POLICY below, mapping region to a family of scatter assets
  * the assets themselves, measured through USD at generation time

Everything else is derived. What each derivation is for:

Ground plane, local z -23.00. Measured from the plugins rather than assumed: a groundcover placement's Z
against the LAND height beneath it gives the pivot's height above ground, and that came out at a median of
23.00 for every model over 600-1800 samples each. The blade's own minimum z was the earlier choice and is wrong
by up to 12.9 units on some models.

Shape, not name, decides which asset a model gets. A footprint under the stalk threshold is a single narrow
plant, and giving it a wide fan produced an 83-unit tuft where the original was 20 across. Wider ones are
patches and get a cluster.

One PointInstancer per patch. Sibling Xforms defeat instancing entirely, because processPrim keys cached
geometry on getStrongestOpinionatedPathHash, which is per prim path -- so N refs to one asset became N
geometries, N acceleration structures and N opacity micromap arrays. That alone kept the OMM request near a
gigabyte, and an OMM budget of zero makes every grass blade cost a full transparency hit on every ray.

Run under usdpy.cmd. Pass --apply to write.
"""

import argparse
import datetime
import json
import math
import random
import shutil
from pathlib import Path

from pxr import Usd, UsdGeom, Gf

PROJECT = Path(r"C:\rtxgames\OpenMWRTX")
LAYER_NAME = "openmw_grass.usda"
MANIFEST = Path(__file__).with_name("grasshashes.json")

LOCAL_KIT = PROJECT / "OpenMWGrass"
if not LOCAL_KIT.is_dir():
    LOCAL_KIT = PROJECT / "EManMorrowind_RTX"
GRASS_REL = "02_meshes/03_vegetation/Grass"

# Measured from the groundcover plugins against LAND heights. See grassground.py.
GROUND_Z = -23.00

# Triangles of geometry per patch. With one instancer per patch this is paid once however many copies stand in
# it, so it bounds acceleration-structure and opacity-micromap size rather than instance count.
TRIANGLE_BUDGET = 8000
MIN_COPIES = 4
MAX_COPIES = 16

# Below this footprint an original is a single plant, not a patch.
STALK_FOOTPRINT = 40.0

# Scale bounds and the scale the asset choice aims for.
#
# Asset choice is height-aware for a reason: the regions differ enormously in how tall their grass stands.
# Above the measured ground, West Gash reaches 87.7 units and the Grazelands 70.6, against 14.8 for West Gash's
# low scrub. Picking by region alone put 28.9-unit grass where 87.7-unit grass had been, which reads as mown
# rather than replaced. Choosing the asset whose native height needs a scale nearest TARGET_SCALE keeps the
# stretch mild and the height close.
#
# MAX_SCALE is 2.4 rather than 1.8 because the tallest asset in the kit is 36.75 units native, so nothing can
# reach 87.7 without going past 1.8. Uniform scaling thickens blades as it lengthens them, which is why this is
# a ceiling to be avoided rather than a target.
MIN_SCALE = 0.7
MAX_SCALE = 2.4
TARGET_SCALE = 1.25

SEED = 20260809

# Region -> asset families. Patch assets are wide fans for clustering; stalk assets are narrow and used alone.
# Choices follow the painted scatter's own preferences where the region is green, since that is the look being
# matched: GroundCover 233 instances, FescueMedium 112, FescueWithFlowers 106, FescueDryTall 105, FescueShort 75.
# Each family spans a range of heights so the height-aware pick has something to choose from; a family of only
# short assets forces the scale ceiling no matter which one is picked.
POLICY = {
    "Bitter Coast":   dict(patch=["GroundCover", "FescueMedium", "FescueDryTall", "FescueTall"],
                           stalk=["SeedHeads", "NettleTall"]),
    "Ascadian Isles": dict(patch=["FescueShort", "FescueMedium", "GroundCover", "FescueTall"],
                           stalk=["SeedHeads", "NettleTall"]),
    "Azura's Coast":  dict(patch=["FluffyFescueMedium", "FescueShort", "FescueMedium", "FescueTall"],
                           stalk=["SeedHeads", "NettleTall"]),
    "Grazelands":     dict(patch=["GroundCover", "FescueMedium", "FescueTall"],
                           stalk=["SeedHeads", "NettleTall"]),
    # Solstheim. Green, because the original texture is green -- darker and duller than Bitter Coast, but green.
    # Dry variants are offered as well, since dead patches among snow read naturally in a cold region.
    "Solstheim":      dict(patch=["GroundCover", "FescueMedium", "FescueTall", "FescueDryTall"],
                           stalk=["SeedHeads", "NettleTall"]),
    "West Gash":      dict(patch=["FluffyFescueShort", "FescueDryShort", "FescueShort",
                                  "FescueDryMedium", "FescueDryTall", "FescueTall"],
                           stalk=["SeedHeads", "NettleMedium"]),
    "Ashlands":       dict(patch=["RedGrassShort", "FescueDryShort", "FescueDry", "RedGrassTall"],
                           stalk=["DeadBushSmall", "RedGrassTall"]),
    # Tamriel Rebuilt. Both of these were mislabelled from their file names at first; the regions come from the
    # plugins' own CELL records now. Aanthirin is farmland and wants green, Roth Roryn is the red rocky one.
    "Aanthirin":      dict(patch=["FescueMedium", "GroundCover", "FescueTall", "FescueWithFlowers"],
                           stalk=["SeedHeads", "NettleTall"]),
    "Roth Roryn":     dict(patch=["RedGrassShort", "RedGrass", "FescueDry", "RedGrassTall"],
                           stalk=["DeadBushSmall", "RedGrassTall"]),
    # Skyrim: Home of the Nords -- cold highland, forest and heath. Green, with dry and flowering variants
    # selected per model below from the mod author's own naming.
    "Skyrim (Home of the Nords)": dict(
        patch=["GroundCover", "FescueShort", "FescueMedium", "FescueTall"],
        stalk=["SeedHeads", "NettleTall"],
        dry=["FescueDryShort", "FescueDry", "FescueDryTall"],
        flowers=["FescueWithFlowers"]),
}

# Models already approved in game: asset and the scale ceiling they were approved at.
#
# The ceiling is pinned as well as the asset, because these were built when MAX_SCALE was 1.8 and raising it to
# 2.4 for the taller regions would otherwise restyle them -- rem_bc_grass_01 moved from 37.9 to 50.6 units tall
# purely from that global change. Approved proportions should not drift as a side effect of extending coverage
# somewhere else.
PINNED = {
    "86EFCBA62B6667B8": ("GroundCover", 1.8),     # rem_bc_grass_01
    "3B853C24319FBE59": ("NettleTall", 1.8),      # rem_bc_grass_02, narrow stalk
    "992D685B3CD118FC": ("FescueDryTall", 1.8),   # rem_bc_grass_03, tall clump
    "D9DB0F62DAE9BC80": ("FescueMedium", 1.8),    # rem_ai_grass_01, busiest model overall
    "B18573DEFD3C212A": ("FescueShort", 1.8),     # rem_ai_grass_01b
    "78DEF2A699DD90E0": ("SeedHeads", 1.8),       # rem_ai_grass_01b second sub-mesh, narrow
    "B835B2CC1637FFB8": ("GroundCover", 1.8),     # rem_ai_grass_01c
    "C0F3FD7BBDD79264": ("FescueShort", 1.8),     # rem_wg_grass_03
    "A2970D350CA43C2F": ("FescueDryShort", 1.8),  # rem_wg_grass_04
}

# Deliberately not replaced.
SKIP = {
    "rem_al_rock.nif": "a rock, not grass -- no scatter asset stands in for it and swapping in a plant "
                       "would put shrubs where boulders belong",
    "rem_ai_grass_02.nif": "244 and 3,436 placements and never once submitted in game, so there is nothing "
                           "to verify a pairing against",
}

# Regions with no suitable asset family yet. Empty, and the one entry it used to hold is worth recording:
# Solstheim was deferred as needing generated frosted textures, on the assumption that snow-covered grass must
# be white. Measuring the original textures settled it -- tx_grass_solstheim_01 and _02 average RGB 0.18/0.21/0.11
# and 0.21/0.24/0.15 at saturation 0.47 and 0.38, which is a dark, dull green very close to Bitter Coast's
# 0.25/0.27/0.14. Green assets match it. See solcolour.py.
DEFERRED = {}


def measure(path):
    """Height along the asset's own up axis, its floor, footprint and triangle count."""
    stage = Usd.Stage.Open(str(path))
    if stage is None:
        return None
    rng = Gf.Range3d()
    tris = 0
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        pts = mesh.GetPointsAttr().Get()
        if not pts:
            continue
        tris += sum(max(0, c - 2) for c in (mesh.GetFaceVertexCountsAttr().Get() or []))
        xf = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        for p in pts:
            rng.UnionWith(Gf.Vec3d(xf.Transform(Gf.Vec3d(p[0], p[1], p[2]))))
    if rng.IsEmpty():
        return None
    up = UsdGeom.GetStageUpAxis(stage)
    axis = 1 if up == UsdGeom.Tokens.y else 2
    size = rng.GetSize()
    foot = max(size[i] for i in range(3) if i != axis)
    return size[axis], rng.GetMin()[axis], foot, up, tris


def yaw_quat(degrees):
    """Yaw about Z as USD writes a quaternion: (real, i, j, k). Read as VtQuathArray, so declared quath[]."""
    half = math.radians(degrees) * 0.5
    return math.cos(half), math.sin(half)


def cluster_positions(count, spread, rng):
    """A jittered grid, so coverage is even without looking planted in rows."""
    side = max(1, int(math.ceil(math.sqrt(count))))
    step = spread / side
    spots = []
    for iy in range(side):
        for ix in range(side):
            if len(spots) >= count:
                break
            cx = -spread / 2 + step * (ix + 0.5)
            cy = -spread / 2 + step * (iy + 0.5)
            spots.append((cx + rng.uniform(-step * 0.35, step * 0.35),
                          cy + rng.uniform(-step * 0.35, step * 0.35)))
    return spots


HEADER = """#usda 1.0
(
    customLayerData = {{
        string lightspeed_game_name = "RTX Remix (OpenMW)"
        string lightspeed_layer_type = "replacement"
    }}
    timeCodesPerSecond = 24
    upAxis = "Z"
)

# OpenMW groundcover, replaced with clusters of the scatter pack's grass.
#
# Written by grasslayer.py on {stamp} from {entries} harvested mesh hashes covering {placements:,}
# placements. Hashes and patch dimensions come from the engine's own [Remix grass] log lines, accumulated
# across runs by grassharvest.py. The ground plane, local z {ground:.2f}, was measured from the groundcover
# plugins against LAND heights. Asset heights, floors and triangle counts are read from the USD stages as this
# file is generated.
#
# One PointInstancer per patch, so a cluster shares a single geometry, acceleration structure and opacity
# micromap array. Copy counts come from a budget of {budget} triangles of geometry per patch.
#
# Placement within a patch is a jittered grid with varied yaw and scale, seeded at {seed} so regenerating does
# not reshuffle the world.

over "RootNode"
{{
    over "meshes"
    {{
"""

MESH_BLOCK = """        # {model} -- {region}, {placements:,} placements
        # patch {foot:.0f} units across, blades to z {top:.2f}; {asset} {assetHeight:.1f} tall natively,
        # {tris} tris, scale {scale:.3f} -> {copies} instances sharing one geometry
        over "mesh_{hash}" (
            references = None
        )
        {{
            def PointInstancer "instances"
            {{
                point3f[] positions = [{positions}]
                quath[] orientations = [{orientations}]
                float3[] scales = [{scales}]
                int[] protoIndices = [{protoIndices}]
                custom rel prototypes = </RootNode/meshes/mesh_{hash}/instances/Prototypes/proto_0>
                def Scope "Prototypes"
                {{
                    def Xform "proto_0" (
                        kind = "component"
                        prepend references = @{path}@
                    )
                    {{
                    }}
                }}
            }}
        }}

"""


def pick_asset(entry, policy, aboveGround, measured):
    """Asset for one model: a pinned choice, else shape picks the family and height picks within it.

    Scored on how far the required scale sits from TARGET_SCALE in log space, so needing half the size and
    needing twice it are penalised equally rather than the smaller asset always winning. The hash breaks ties,
    so the same model draws the same asset on every regeneration.
    """
    if entry["hash"] in PINNED:
        return PINNED[entry["hash"]][0]

    foot = max(entry["extentX"], entry["extentY"])
    family = policy["stalk"] if foot < STALK_FOOTPRINT else policy["patch"]

    # Some sets encode character in the file name, and the author's own naming is better evidence than a
    # region average: Skyrim: Home of the Nords marks dry variants _dy_ and flowering ones _f_. Height cannot
    # tell those apart from their green siblings, so the name selects the family and height still picks within
    # it. Only applied where the policy actually offers the alternative.
    name = entry["model"]
    if "_dy" in name and policy.get("dry"):
        family = policy["dry"]
    elif "_f_" in name and policy.get("flowers"):
        family = policy["flowers"]

    best = None
    for i, name in enumerate(family):
        got = measured(name)
        if got is None:
            continue
        needed = aboveGround / max(got[0], 1e-6)
        penalty = abs(math.log(max(needed, 1e-6) / TARGET_SCALE))
        tie = ((int(entry["hash"][:8], 16) + i) % 97) / 1e6
        if best is None or penalty + tie < best[0]:
            best = (penalty + tie, name)
    return best[1] if best else family[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write the layer")
    ap.add_argument("--budget", type=int, default=TRIANGLE_BUDGET, help="geometry triangles per patch")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = sorted(manifest.values(), key=lambda e: (-e.get("placements", 0), e["model"]))

    cache = {}
    rows = []
    skipped = []
    body = ""
    geomTotal = 0
    placementsCovered = 0
    aliasCount = 0

    for entry in entries:
        model, region = entry["model"], entry["region"]
        if model in SKIP:
            skipped.append((model, region, SKIP[model]))
            continue
        if region in DEFERRED:
            skipped.append((model, region, DEFERRED[region]))
            continue
        policy = POLICY.get(region)
        if policy is None:
            skipped.append((model, region, "no region policy"))
            continue

        rng = random.Random(f"{SEED}:{entry['hash']}")
        foot = max(entry["extentX"], entry["extentY"])
        top = entry["baseZ"] + entry["height"]
        aboveGround = top - GROUND_Z

        def measured(name, _cache=cache):
            """Measure an asset once, or report it missing so a bad policy entry fails loudly."""
            if name in _cache:
                return _cache[name]
            path = LOCAL_KIT / f"{GRASS_REL}/{name}.usd"
            if not path.exists():
                _cache[name] = None
                return None
            _cache[name] = measure(path)
            return _cache[name]

        assetName = pick_asset(entry, policy, aboveGround, measured)
        got = measured(assetName)
        if got is None:
            print(f"  {model}: asset {assetName} missing from the project kit copy or unmeasurable")
            return 1
        assetHeight, floor, assetFoot, up, tris = got
        rel = f"{GRASS_REL}/{assetName}.usd"

        ceiling = PINNED[entry["hash"]][1] if entry["hash"] in PINNED else MAX_SCALE
        scale = min(max(aboveGround / assetHeight, MIN_SCALE), ceiling)

        if foot < STALK_FOOTPRINT:
            copies = 1
        else:
            byBudget = int(args.budget // max(1, tris))
            spacing = assetFoot * scale * 0.75
            byFootprint = max(1, int(round((foot / max(1.0, spacing)) ** 2)))
            copies = max(MIN_COPIES, min(MAX_COPIES, min(byBudget, byFootprint)))

        spots = cluster_positions(copies, foot * 0.85, rng) if copies > 1 else [(0.0, 0.0)]
        positions, orientations, scales = [], [], []
        for (tx, ty) in spots:
            jitter = scale * rng.uniform(0.85, 1.15)
            positions.append(f"({tx:.3f}, {ty:.3f}, {GROUND_Z - floor * jitter:.3f})")
            real, k = yaw_quat(rng.uniform(0.0, 360.0))
            orientations.append(f"({real:.6f}, 0, 0, {k:.6f})")
            scales.append(f"({jitter:.6f}, {jitter:.6f}, {jitter:.6f})")

        block = MESH_BLOCK.format(
            model=model, region=region, placements=entry.get("placements", 0), foot=foot, top=top,
            asset=assetName, assetHeight=assetHeight, tris=tris, scale=scale, copies=copies,
            hash=entry["hash"], path=f"./{LOCAL_KIT.name}/{rel}",
            positions=", ".join(positions), orientations=", ".join(orientations),
            scales=", ".join(scales), protoIndices=", ".join("0" for _ in spots))
        body += block
        for alias in entry.get("aliases", []):
            body += block.replace(entry["hash"], alias)
            aliasCount += 1

        geomTotal += tris
        placementsCovered += entry.get("placements", 0)
        rows.append((model, region, assetName, scale, assetHeight * scale, copies, tris,
                     entry.get("placements", 0)))

    print(f"{'model':24} {'region':16} {'asset':19} {'scale':>6} {'tuftH':>6} "
          f"{'inst':>5} {'tris':>6} {'placements':>11}")
    print("-" * 104)
    for r in rows:
        print(f"{r[0][:24]:24} {r[1][:16]:16} {r[2][:19]:19} {r[3]:6.3f} {r[4]:6.1f} "
              f"{r[5]:5d} {r[6]:6d} {r[7]:11,}")
    print("-" * 104)
    print(f"{len(rows) + aliasCount} replacements, {geomTotal:,} triangles of geometry, "
          f"{placementsCovered:,} placements covered")

    if skipped:
        print()
        print("Not replaced:")
        for model, region, why in skipped:
            print(f"  {model:24} {region:16} {why}")

    out = PROJECT / LAYER_NAME
    text = HEADER.format(stamp=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), entries=len(rows) + aliasCount,
                         placements=placementsCovered, ground=GROUND_Z, budget=args.budget,
                         seed=SEED) + body + "    }\n}\n"

    if not args.apply:
        print(f"\ndry run; would write {out} ({len(text)} bytes)")
        return 0

    if out.exists():
        backup = out.with_suffix(f".usda.{datetime.datetime.now():%Y%m%d_%H%M%S}.bak")
        shutil.copy2(out, backup)
        print(f"\nbacked up the previous layer to {backup.name}")
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    if LAYER_NAME not in (PROJECT / "mod.usda").read_text(encoding="utf-8"):
        print("mod.usda does not sublayer the grass layer; add @./openmw_grass.usda@ by hand")
        return 1
    print("mod.usda already sublayers it; left alone")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
