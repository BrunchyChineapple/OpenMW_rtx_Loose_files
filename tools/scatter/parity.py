"""Bring this project's Remix settings to parity with the MGE-XE project's, deliberately.

Source of truth is each capture's embedded remix_config, not the .conf files: that array records the
runtime's live option state at capture time, so it already includes the conf files, the active quality
presets, anything changed in the developer menu, and anything the host pushes. Two captures of the same
kind of scene therefore give a like-for-like snapshot of how each project is actually configured.

Not every difference should be copied, and the interesting part of this tool is the classification
rather than the diff:

  QUALITY      sampling, bounce and cache settings -- what "on par" actually means. Copy these.
  APPEARANCE   art direction: tone mapping, sky, clouds, weather. Copying these would import
               Morrowind-Remix's look wholesale, which is a separate decision from fidelity.
  GAME         per-title texture tag lists, hashes, paths, capture names. Copying these would be
               actively wrong -- they name assets that do not exist in the other game.
  HOST         geometry and unit conventions, and values this host pushes per frame. The fog fields in
               particular are driven live from remixsky.cpp and carry NoSave, so a static value would
               either be ignored or fight the host.

Each difference is annotated with the shipped default and the option's own documentation, scraped from
the RTX_OPTION declarations in the runtime source, so the direction of each change is a judgement made
against what the option actually does.

    python parity.py                     report
    python parity.py --emit ours.conf    write a conf fragment for the QUALITY differences
"""

import argparse
import os
import re
import sys
from collections import OrderedDict, defaultdict

SOURCE_DIRS = [
    r"c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\src\dxvk\rtx_render",
    r"c:\rtxgames\Vibe-Reverse-Engineering\remixplusclean_numos3\dxvk-remix\src\dxvk",
]

# --- classification -------------------------------------------------------------------------------
# Ordered: the first matching rule wins, so put the narrow rules first.

GAME_PREFIXES = (
    "rtx.ignoreTextures", "rtx.ignoreLights", "rtx.uiTextures", "rtx.worldSpaceUiTextures",
    "rtx.hideInstanceTextures", "rtx.lightmapTextures", "rtx.skyBoxTextures", "rtx.terrainTextures",
    "rtx.decalTextures", "rtx.dynamicDecalTextures", "rtx.singleOffsetDecalTextures",
    "rtx.nonOffsetDecalTextures", "rtx.animatedWaterTextures", "rtx.beamTextures",
    "rtx.particleTextures", "rtx.particleEmitterTextures", "rtx.playerModelTextures",
    "rtx.playerModelBodyTextures", "rtx.opacityMicromapIgnoreTextures", "rtx.smoothNormalsTextures",
    "rtx.ignoreBakedLightingTextures", "rtx.ignoreTransparencyLayerTextures",
    "rtx.raytracedRenderTargetTextures", "rtx.antiCulling.antiCullingTextures",
    "rtx.postfx.motionBlurMaskOutTextures", "rtx.hairCardTextures", "rtx.capture",
    "rtx.geometryAssetHashRuleString", "rtx.rayPortalModelTextureHashes",
    "rtx.terrain.terrainAsDecalsEnabledIfNoBaker",
)

HOST_PREFIXES = (
    "rtx.sceneScale", "rtx.zUp", "rtx.leftHandedCoordinateSystem", "rtx.uniqueObjectDistance",
    "rtx.fogIgnoreSky", "rtx.timeDeltaBetweenFrames",
    # Pushed live by this host every frame and flagged NoSave. A static value is meaningless here.
    "rtx.volumetrics.singleScatteringAlbedo", "rtx.volumetrics.transmittanceColor",
    "rtx.volumetrics.transmittanceMeasurementDistanceMeters",
    "rtx.volumetrics.enableFogRemap", "rtx.volumetrics.fogRemap",
)

APPEARANCE_PREFIXES = (
    "rtx.tonemap", "rtx.tonemapping", "rtx.localtonemap", "rtx.autoExposure", "rtx.bloom",
    "rtx.postfx", "rtx.atmosphere", "rtx.weather", "rtx.fork.tonemap", "rtx.rcas",
    "rtx.srgbDither", "rtx.gui", "rtx.debugView", "rtx.emissiveIntensity",
    "rtx.effectLightIntensity", "rtx.effectLightRadius", "rtx.skyBrightness",
    "rtx.dustParticles", "rtx.precipitation", "rtx.lightConversion",
)

# Everything else is treated as QUALITY, but these are called out as the headline ones.
HEADLINE = (
    "rtx.pathMaxBounces", "rtx.di.initialSampleCount", "rtx.di.enableBestLightSampling",
    "rtx.di.spatialSamples", "rtx.di.disocclusionSamples", "rtx.di.enableSampleStealing",
    "rtx.di.enableDenoiserConfidence", "rtx.di.permutationSamplingNthFrame",
    "rtx.restirGI.", "rtx.neeCache.", "rtx.neuralRadianceCache.", "rtx.opacityMicromap",
    "rtx.volumetrics.initialRISSampleCount", "rtx.volumetrics.froxelGridResolutionScale",
    "rtx.volumetrics.froxelDepthSlices", "rtx.volumetrics.restirFroxelDepthSlices",
    "rtx.volumetrics.maxAccumulationFrames", "rtx.russianRoulette", "rtx.minOpaque",
    "rtx.terrainBaker.", "rtx.minReplacementTextureMipMapLevel", "rtx.pathMinBounces",
    "rtx.enableFirstBounceLobeProbabilityDithering", "rtx.enableUnordered",
    "rtx.enableTransmissionApproximationInIndirectRays", "rtx.enableDirectTranslucentShadows",
    "rtx.enableIndirectTranslucentShadows", "rtx.enableRussianRoulette",
    "rtx.enableSeparatedDenoisers", "rtx.enableDemodulateRoughness", "rtx.demodulate",
    "rtx.postFilterThreshold", "rtx.usePostFilter", "rtx.rayreconstruction",
)


def classify(name):
    if name.startswith(GAME_PREFIXES):
        return "GAME"
    if name.startswith(HOST_PREFIXES):
        return "HOST"
    if name.startswith(APPEARANCE_PREFIXES):
        return "APPEARANCE"
    return "QUALITY"


def is_hash_list(value):
    """A comma-separated run of hex hashes -- per-title asset tagging, never portable."""
    if "0x" not in value:
        return False
    return len(re.findall(r"-?0x[0-9A-Fa-f]{6,}", value)) >= 2


# --- scrape the option declarations ---------------------------------------------------------------

MACRO = re.compile(
    r'RTX_OPTION(?:_ENV|_ARGS|_FLAG|_FLAG_ENV)?\s*\(\s*'
    r'"(?P<ns>[^"]+)"\s*,\s*'
    r'(?P<type>[A-Za-z_][\w:<>\s\*]*?)\s*,\s*'
    r'(?P<name>\w+)\s*,\s*'
    r'(?P<rest>.*?)\)\s*;',
    re.DOTALL)


def scrape_declarations():
    """name -> (default, doc). Best-effort: the macros have several shapes."""
    out = {}
    seen_files = set()
    for directory in SOURCE_DIRS:
        if not os.path.isdir(directory):
            continue
        for entry in os.listdir(directory):
            if not entry.endswith((".h", ".cpp")):
                continue
            path = os.path.join(directory, entry)
            if path in seen_files:
                continue
            seen_files.add(path)
            try:
                text = open(path, "r", encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for match in MACRO.finditer(text):
                full = "%s.%s" % (match.group("ns"), match.group("name"))
                rest = match.group("rest")
                # The default is the first argument of rest, up to a comma that is not inside
                # brackets, braces, parens or a string.
                default = ""
                depth = 0
                in_string = False
                for i, ch in enumerate(rest):
                    if ch == '"' and (i == 0 or rest[i - 1] != "\\"):
                        in_string = not in_string
                    if in_string:
                        continue
                    if ch in "({[<":
                        depth += 1
                    elif ch in ")}]>":
                        depth -= 1
                    elif ch == "," and depth == 0:
                        break
                    default += ch
                default = " ".join(default.split())
                # First quoted string after the default is the documentation.
                doc_match = re.search(r'"((?:[^"\\]|\\.)*)"', rest[len(default):])
                doc = doc_match.group(1) if doc_match else ""
                doc = doc.replace("\\n", " ").replace("\\", "")
                doc = " ".join(doc.split())
                if full not in out:
                    out[full] = (default, doc)
    return out


def load_config(path):
    out = OrderedDict()
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if "=" not in line:
                continue
            name, value = line.split("=", 1)
            out[name.strip()] = value.strip()
    return out


def numeric(value):
    try:
        return float(value)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", default="Nvdemo__1_remixconfig.txt")
    ap.add_argument("--theirs", default="mgexe_remixconfig.txt")
    ap.add_argument("--emit", help="write a conf fragment for the QUALITY differences")
    ap.add_argument("--show", default="QUALITY",
                    help="comma-separated categories to print: QUALITY,APPEARANCE,GAME,HOST,ALL")
    args = ap.parse_args()

    ours = load_config(args.ours)
    theirs = load_config(args.theirs)
    decls = scrape_declarations()
    print("scraped %d option declarations from the runtime source" % len(decls))
    print("ours %d options, MGE-XE %d options" % (len(ours), len(theirs)))
    print()

    show = {s.strip().upper() for s in args.show.split(",")}
    if "ALL" in show:
        show = {"QUALITY", "APPEARANCE", "GAME", "HOST"}

    buckets = defaultdict(list)
    for name in sorted(set(ours) | set(theirs)):
        mine = ours.get(name)
        hers = theirs.get(name)
        if mine == hers:
            continue
        # A hash list on either side is per-title tagging regardless of the option's name.
        category = classify(name)
        if category == "QUALITY" and (is_hash_list(mine or "") or is_hash_list(hers or "")):
            category = "GAME"
        buckets[category].append((name, mine, hers))

    counts = {k: len(v) for k, v in buckets.items()}
    print("differences by category: " + ", ".join(
        "%s=%d" % (k, counts.get(k, 0)) for k in ("QUALITY", "APPEARANCE", "GAME", "HOST")))
    print()

    emit_lines = []
    for category in ("QUALITY", "APPEARANCE", "HOST", "GAME"):
        rows = buckets.get(category, [])
        if not rows or category not in show:
            continue
        print("=" * 110)
        print("%s  (%d differences)" % (category, len(rows)))
        print("=" * 110)
        headline_rows = [r for r in rows if r[0].startswith(HEADLINE)]
        other_rows = [r for r in rows if not r[0].startswith(HEADLINE)]

        for title, subset in (("headline sampling / bounce / cache settings", headline_rows),
                              ("other differences in this category", other_rows)):
            if not subset:
                continue
            print()
            print("-- %s" % title)
            for name, mine, hers in subset:
                default, doc = decls.get(name, ("", ""))
                mine_s = "(absent)" if mine is None else mine
                hers_s = "(absent)" if hers is None else hers
                arrow = ""
                a, b = numeric(mine_s), numeric(hers_s)
                if a is not None and b is not None:
                    arrow = "  MGE-XE higher" if b > a else "  MGE-XE lower"
                elif mine_s in ("True", "False") and hers_s in ("True", "False"):
                    arrow = "  differs"
                print("  %-58s ours=%-16s mge=%-16s default=%-14s%s"
                      % (name[:58], mine_s[:16], hers_s[:16], str(default)[:14], arrow))
                if doc:
                    print("      %s" % doc[:150])
                if category == "QUALITY" and hers is not None:
                    emit_lines.append((name, hers_s, doc))
        print()

    if args.emit and emit_lines:
        with open(args.emit, "w", encoding="utf-8") as handle:
            handle.write("# Remix settings brought to parity with the MGE-XE project.\n")
            handle.write("# Generated by parity.py from the two captures' embedded remix_config.\n")
            handle.write("#\n")
            handle.write("# QUALITY-classified differences only. Art direction (tone mapping, sky,\n")
            handle.write("# clouds, weather), per-title texture tag lists, and host-driven values\n")
            handle.write("# are deliberately excluded -- see parity.py for the reasoning.\n")
            handle.write("#\n")
            handle.write("# Review before use. Higher is not automatically better: several of these\n")
            handle.write("# cost frame time, and this project already runs at a different resolution\n")
            handle.write("# and upscaler setting than the one these values came from.\n\n")
            for name, value, doc in emit_lines:
                if doc:
                    handle.write("# %s\n" % doc[:160])
                handle.write("%s = %s\n\n" % (name, value))
        print("wrote %d QUALITY settings to %s" % (len(emit_lines), args.emit))

    return 0


if __name__ == "__main__":
    sys.exit(main())
