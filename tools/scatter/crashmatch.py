"""Attribute a GPU page-fault address to the acceleration structure that owned it.

The dumps say where the fault happened -- a GPU virtual address -- and the newest ones say nothing about what
lived there: decode.exe reports "no resource info, the address maps to nothing the driver still tracks". That is
the whole difficulty. The driver forgets a freed allocation, so the address alone names nothing.

The runtime's own state recorder does remember. With rtx.enableGpuCrashState on it writes a per-frame log of
every acceleration structure as

    as[2] handle=0x304c7d50 address=0x20d3800000 size=355746304 frameLastTouched=3450 topologyHash=0x...

so a fault address can be tested against those ranges. That is the difference between "a page fault somewhere"
and "a page fault inside this 339 MiB structure, last touched on frame N, whose topology hash changed every
frame".

Reports near misses as well as hits, because an address just past the end of a structure means an overrun while
an address inside a structure that was rebuilt means a use-after-free or a rebuild racing a read -- different
bugs with different fixes, and the earlier investigation showed the garbage collector was not the cause.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

CRASHDUMPS = Path(r"c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\crashdumps")
DECODER = Path(__file__).with_name("aftermath_decode.py")

# Parsed as a record prefix plus loose key=value pairs rather than a fixed field order, because the recorder's
# lines carry more than the fields of interest and their order is not a contract. A positional regex silently
# matched nothing when the real lines turned out to include buffer=, bufferOffset= and scratch=.
RECORD = re.compile(r"^(?P<kind>as|blasBuild|tlasBuild|tlas|geometry|buffer)\[(?P<idx>\d+)\]\s+(?P<rest>.*)$")

# Acceleration structures are not the only GPU memory the recorder knows an address for, and testing only
# those reported "outside every structure" for two faults that sat squarely in the address range the log is
# full of. Each entry is (record kind, address field, size field or None, estimated bytes per unit).
#
# Sizes are exact where the log states them and estimated where it states a count instead: a position buffer
# is three floats per vertex, and an index is two bytes in this engine's submission path. Both estimates are
# marked in the output, because an estimate that lands a fault inside a range is a lead, not a conclusion.
ADDRESS_FIELDS = [
    ("as", "address", "size", 1, "acceleration structure"),
    ("tlas", "destinationAddress", "destinationSize", 1, "TLAS destination"),
    ("tlas", "instanceBufferAddress", None, 0, "TLAS instance buffer"),
    ("blasBuild", "scratch", None, 0, "BLAS build scratch"),
    ("blasBuild", "dst", None, 0, "BLAS build destination"),
    ("geometry", "modifiedPositionAddress", "modifiedVertices", 12, "modified positions"),
    ("geometry", "modifiedIndexAddress", "modifiedIndices", 2, "modified indices"),
]
PAIR = re.compile(r"(\w+)=(0x[0-9a-fA-F]+|-?\d+)")


def fields(rest):
    out = {}
    for key, value in PAIR.findall(rest):
        out[key] = int(value, 16) if value.lower().startswith("0x") else int(value)
        out[key + "_raw"] = value
    return out

MODES = {0: "BUILD (full rebuild)", 1: "UPDATE (refit)"}


def fault_address(dump):
    """Pull the fault VA out of a dump by running the decoder and reading its JSON."""
    out = subprocess.run([sys.executable, str(DECODER), str(dump)],
                         capture_output=True, text=True)
    for line in (out.stdout or "").splitlines():
        m = re.search(r"GPU virtual address:\s+(\d+)", line)
        if m:
            return int(m.group(1))
    return None


def parse_state(path):
    """-> (structures, builds); structures keyed by (index, address) with the frames that mention them."""
    structures = {}
    builds = {}
    regions = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            m = RECORD.match(raw.strip())
            if not m:
                continue
            f = fields(m.group("rest"))

            # Every address this record kind is known to carry, so the fault can be tested against all GPU
            # memory the recorder saw rather than acceleration structures alone.
            for kind, addrField, sizeField, unit, label in ADDRESS_FIELDS:
                if kind != m.group("kind") or addrField not in f:
                    continue
                address = f[addrField]
                if address == 0:
                    continue
                estimated = False
                if sizeField is None:
                    size = 0
                elif unit == 1:
                    size = f.get(sizeField, 0)
                else:
                    size = f.get(sizeField, 0) * unit
                    estimated = True
                regions.append({
                    "label": label,
                    "record": f"{m.group('kind')}[{m.group('idx')}]",
                    "address": address,
                    "size": size,
                    "estimated": estimated,
                    "fields": f,
                })

            if m.group("kind") == "as":
                if "address" not in f or "size" not in f:
                    continue
                key = (int(m.group("idx")), f["address"])
                rec = structures.setdefault(key, {
                    "index": int(m.group("idx")),
                    "handle": f.get("handle_raw", "?"),
                    "address": f["address"],
                    "size": f["size"],
                    "frames": [],
                    "topologies": set(),
                    "contents": set(),
                })
                if "frameLastTouched" in f:
                    rec["frames"].append(f["frameLastTouched"])
                if "topologyHash_raw" in f:
                    rec["topologies"].add(f["topologyHash_raw"])
                if "contentHash_raw" in f:
                    rec["contents"].add(f["contentHash_raw"])
            elif m.group("kind") == "blasBuild":
                builds.setdefault(f.get("dst_raw", "?"), []).append({
                    "mode": f.get("mode", -1),
                    "geometryCount": f.get("geometryCount", 0),
                    "src": f.get("src_raw", "?"),
                })
    return structures, builds, regions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="crash dump to take the fault address from")
    ap.add_argument("--va", help="fault address directly, e.g. 0x204559f000")
    ap.add_argument("--state", help="gpucrash state log; default is the newest")
    args = ap.parse_args()

    if args.va:
        va = int(args.va, 16)
    else:
        dump = Path(args.dump) if args.dump else max(
            CRASHDUMPS.glob("*.nv-gpudmp"), key=lambda p: p.stat().st_mtime)
        va = fault_address(dump)
        if va is None:
            print(f"could not read a fault address out of {dump.name}")
            return 1
        print(f"dump:  {dump.name}")

    logs = sorted(CRASHDUMPS.glob("*_gpucrash_state.log"), key=lambda p: p.stat().st_mtime)
    state = Path(args.state) if args.state else (logs[-1] if logs else None)
    if state is None:
        print("no gpucrash state log found. rtx.enableGpuCrashState must be on when the crash happens;")
        print("it writes beside the dump, so a dump with no state log means it was off for that run.")
        return 1

    print(f"state: {state.name}  ({state.stat().st_size / 1024 / 1024:.1f} MiB)")
    print(f"fault: 0x{va:X}")
    print()

    structures, builds, regions = parse_state(state)
    print(f"{len(structures)} distinct structures recorded, {len(builds)} build targets, "
          f"{len(regions):,} addressed GPU regions")
    print()

    # Test every addressed region the recorder saw, not just acceleration structures.
    owners = [r for r in regions if r["size"] > 0 and r["address"] <= va < r["address"] + r["size"]]
    if owners:
        print("=== the fault address lies inside these recorded GPU regions")
        for r in sorted(owners, key=lambda r: r["size"]):
            offset = va - r["address"]
            note = " (size estimated from a count, so treat as a lead)" if r["estimated"] else ""
            print(f"  {r['record']:16} {r['label']:24} 0x{r['address']:X} + {r['size']:,} bytes{note}")
            print(f"      fault at +0x{offset:X} ({offset / max(1, r['size']):.1%} in)")
            for key in ("frameCreated", "frameLastTouched", "frameLastUpdated", "modifiedVertices",
                        "modifiedIndices", "geometryCount", "mode"):
                if key in r["fields"]:
                    print(f"      {key}={r['fields'][key]}")
    else:
        print("=== no recorded GPU region of known size contains the fault address")
        # Addresses whose size the log does not state still locate the fault, so report the closest below it.
        below = [r for r in regions if r["address"] <= va]
        for r in sorted(below, key=lambda r: va - r["address"])[:6]:
            print(f"  {r['record']:16} {r['label']:24} 0x{r['address']:X} -- fault is "
                  f"{va - r['address']:,} bytes above it"
                  + (f", stated extent {r['size']:,}" if r["size"] else ""))
    print()

    hits = [r for r in structures.values() if r["address"] <= va < r["address"] + r["size"]]
    if hits:
        print("=== the fault address lies inside these recorded structures")
        for r in sorted(hits, key=lambda r: r["address"]):
            offset = va - r["address"]
            frames = sorted(set(r["frames"]))
            print(f"  as[{r['index']}] handle={r['handle']} address=0x{r['address']:X} "
                  f"size={r['size']:,} ({r['size'] / 1024 / 1024:.1f} MiB)")
            print(f"      fault at +0x{offset:X} ({offset / max(1, r['size']):.1%} into it)")
            print(f"      frames recorded: {frames[0]}..{frames[-1]} ({len(frames)} of them)")
            print(f"      distinct topology hashes across those frames: {len(r['topologies'])}"
                  f"  content hashes: {len(r['contents'])}")
            if len(r["topologies"]) > 1:
                print(f"      topology changed every frame, so no build could take the UPDATE path")
            for b in builds.get(r["handle"], [])[:3]:
                print(f"      build: {MODES.get(b['mode'], b['mode'])}, "
                      f"{b['geometryCount']:,} geometries, src={b['src']}")
    else:
        print("=== no recorded structure contains the fault address")
        near = sorted(structures.values(), key=lambda r: min(abs(va - r["address"]),
                                                            abs(va - (r["address"] + r["size"]))))
        for r in near[:6]:
            end = r["address"] + r["size"]
            if va < r["address"]:
                rel = f"{r['address'] - va:,} bytes below its start"
            else:
                rel = f"{va - end:,} bytes past its end"
            print(f"  as[{r['index']}] 0x{r['address']:X}..0x{end:X} "
                  f"({r['size'] / 1024 / 1024:.1f} MiB) -- fault is {rel}")
        print()
        print("An address just past a structure's end suggests an overrun. A long way from every structure")
        print("suggests the allocation was freed and its record never captured, so the state log needs to")
        print("cover the crashing frame -- check that the log's last frame matches the dump's timestamp.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
