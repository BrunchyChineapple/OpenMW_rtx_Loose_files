"""Decode an Aftermath GPU crash dump using the SDK the runtime already ships.

The frame thread was blocked in D3D9SwapChainEx::PresentImage waiting on a condition variable when the device
was lost, which says the GPU stopped responding rather than the CPU faulting. Nothing on the CPU side can name
the cause; the dump can, and the decoder is right here -- GFSDK_Aftermath_Lib.x64.dll with matching headers in
the runtime's own packman tree. So this is source-owned tooling, not reverse engineering: the API version,
result codes and flags all come from the shipped headers.

Asks for ALL_INFO, which includes page-fault details, active shaders, warp state and event markers. Shader
lookup callbacks are left null deliberately: they only map shader addresses back to source, which needs the
build's shader debug data, and the fault classification is readable without it.

Writes the full JSON next to the dump and prints the parts that identify a hang: the crash type, whether a page
fault was involved and at what address, and which shaders and event markers were in flight.
"""

import argparse
import ctypes
import json
import os
from pathlib import Path

AFTERMATH = Path(r"c:\rtxgames\Vibe-Reverse-Engineering\RTXremixOpenMW\packman-repo"
                 r"\chk\rtx-remix-aftermath\1\lib\x64")
DUMPS = Path(r"c:\rtxgames\Vibe-Reverse-Engineering\patches\RTXremixOpenMW\crashdumps")

# From GFSDK_Aftermath_Defines.h and GFSDK_Aftermath_GpuCrashDumpDecoding.h.
API_VERSION = 0x0000212          # 2.18
RESULT_SUCCESS = 0x1
DECODER_ALL_INFO = 0x1FFF
FORMATTER_NONE = 0x0


def load():
    # llvm_7_0_1.dll sits beside the decoder and is loaded by it, so the directory has to be searchable.
    os.add_dll_directory(str(AFTERMATH))
    lib = ctypes.WinDLL(str(AFTERMATH / "GFSDK_Aftermath_Lib.x64.dll"))

    lib.GFSDK_Aftermath_GpuCrashDump_CreateDecoder.argtypes = [
        ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    lib.GFSDK_Aftermath_GpuCrashDump_CreateDecoder.restype = ctypes.c_uint32

    lib.GFSDK_Aftermath_GpuCrashDump_GenerateJSON.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    lib.GFSDK_Aftermath_GpuCrashDump_GenerateJSON.restype = ctypes.c_uint32

    lib.GFSDK_Aftermath_GpuCrashDump_GetJSON.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p]
    lib.GFSDK_Aftermath_GpuCrashDump_GetJSON.restype = ctypes.c_uint32

    lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder.argtypes = [ctypes.c_void_p]
    lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder.restype = ctypes.c_uint32
    return lib


def decode(lib, path):
    data = path.read_bytes()
    buf = ctypes.create_string_buffer(data, len(data))

    decoder = ctypes.c_void_p()
    rc = lib.GFSDK_Aftermath_GpuCrashDump_CreateDecoder(
        API_VERSION, ctypes.cast(buf, ctypes.c_void_p), len(data), ctypes.byref(decoder))
    if rc != RESULT_SUCCESS:
        return None, f"CreateDecoder failed: 0x{rc:08X}"

    size = ctypes.c_uint32(0)
    rc = lib.GFSDK_Aftermath_GpuCrashDump_GenerateJSON(
        decoder, DECODER_ALL_INFO, FORMATTER_NONE, None, None, None, None, ctypes.byref(size))
    if rc != RESULT_SUCCESS:
        lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder(decoder)
        return None, f"GenerateJSON failed: 0x{rc:08X}"

    out = ctypes.create_string_buffer(size.value)
    rc = lib.GFSDK_Aftermath_GpuCrashDump_GetJSON(decoder, size.value, out)
    lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder(decoder)
    if rc != RESULT_SUCCESS:
        return None, f"GetJSON failed: 0x{rc:08X}"

    return out.value.decode("utf-8", errors="replace"), None


def sections(doc):
    """The JSON is a list of single-key objects; flatten it to a name -> value map.

    Key names are spaced and capitalised as the SDK writes them -- "Page fault info", not "pageFaultInfo".
    Guessing camelCase made a dump that clearly reports a DMA page fault look like a clean timeout, which is
    the opposite diagnosis.
    """
    out = {}
    for item in doc if isinstance(doc, list) else [doc]:
        if isinstance(item, dict):
            for k, v in item.items():
                out[k] = v
    return out


def walk_markers(node, found):
    """Collect (text, status) for every Aftermath marker, wherever it sits in the tree.

    The nesting varies: Events is a dict when there is one event and a list when there are several, so a fixed
    path misses half of them. Marker text arrives as an array of byte values under "Data chunk".
    """
    if isinstance(node, dict):
        chunk = node.get("Data chunk")
        if isinstance(chunk, list):
            text = bytes(b & 0xFF for b in chunk if isinstance(b, int)).decode("ascii", errors="replace")
            found.append((text, None))
        for k, v in node.items():
            if k == "Event" and isinstance(v, dict):
                before = len(found)
                walk_markers(v, found)
                status = v.get("Status")
                for i in range(before, len(found)):
                    found[i] = (found[i][0], status)
            else:
                walk_markers(v, found)
    elif isinstance(node, list):
        for v in node:
            walk_markers(v, found)


def report(doc):
    """Print what identifies the fault, using the SDK's own key names."""
    sec = sections(doc)

    base = sec.get("Base info", {})
    print("=== crash")
    for k in ("Application name", "Dump date", "Graphics API", "PID"):
        if k in base:
            print(f"  {k}: {base[k]}")
    drv = sec.get("Display driver info", {})
    if drv:
        print(f"  Driver: {drv.get('Version')}")
    gpu = sec.get("GPU info", {})
    if gpu:
        print(f"  Adapter: {gpu.get('Adapter name')}")

    dev = sec.get("Device info", {})
    if dev:
        print()
        print("=== device state")
        for k, v in dev.items():
            print(f"  {k}: {v}")

    pf = sec.get("Page fault info", {})
    print()
    print("=== page fault")
    if pf:
        for k, v in pf.items():
            extra = f"  (0x{v:X})" if k == "GPU virtual address" and isinstance(v, int) else ""
            print(f"  {k}: {v}{extra}")
    else:
        print("  none reported")

    markers = []
    walk_markers(sec.get("Aftermath markers", []), markers)
    if markers:
        print()
        print(f"=== markers in flight ({len(markers)}) -- innermost work the GPU was told to do")
        for text, status in markers:
            print(f"  {status or 'Unknown':<12} {text}")

    shaders = sec.get("Shader infos")
    if shaders:
        print()
        print("=== shaders")
        items = shaders if isinstance(shaders, list) else [shaders]
        for s in items:
            info = s.get("Info", s) if isinstance(s, dict) else {}
            print(f"  {info.get('Shader name')}  {info.get('Shader type')}  "
                  f"{info.get('Shader size')} bytes  hash {info.get('Shader hash')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dump", nargs="?", help="dump to decode; default is the newest")
    args = ap.parse_args()

    path = Path(args.dump) if args.dump else max(
        DUMPS.glob("*.nv-gpudmp"), key=lambda p: p.stat().st_mtime)
    print(f"dump: {path.name}  ({path.stat().st_size / 1024:.0f} KB, {path.stat().st_mtime_ns and ''}"
          f"{__import__('datetime').datetime.fromtimestamp(path.stat().st_mtime)})")
    print()

    lib = load()
    text, err = decode(lib, path)
    if err:
        print(f"decode failed: {err}")
        return 1

    out = path.with_suffix(".json")
    out.write_text(text, encoding="utf-8")
    print(f"full JSON written to {out.name} ({len(text):,} bytes)")
    print()

    try:
        report(json.loads(text))
    except json.JSONDecodeError as exc:
        print(f"JSON did not parse ({exc}); the raw file is still on disk")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
