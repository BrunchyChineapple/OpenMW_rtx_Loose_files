"""Name the consumers of the largest textures in a capture.

A capture stores textures by content hash, so '235ED3FA66DF3ADC.dds' says nothing about what
it is. This walks the composed stage, finds every shader input that points at a texture file,
and reports which material and which meshes consume it -- plus the mesh triangle counts and
any capture metadata on the consuming prims.

The point is to separate engine artifacts from game art. A render target such as OpenMW's
terrain composite map, a local-map atlas, or a water reflection buffer will be consumed by
one or two prims with terrain-shaped names and will be an uncompressed format. A texture
replacer will be BC-compressed and consumed by ordinary object meshes.

Usage:
    usdpy.cmd texowner.py <capture.usd> [--top N]
"""

import collections
import os
import sys

from pxr import Usd, UsdGeom, UsdShade


def dds_header(path):
    """Return (width, height, fourcc, bytes) for a DDS file, or None."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(148)
    except OSError:
        return None
    if len(head) < 128 or head[:4] != b"DDS ":
        return None
    import struct
    height = struct.unpack_from("<I", head, 12)[0]
    width = struct.unpack_from("<I", head, 16)[0]
    fourcc = head[84:88].decode("ascii", "replace").strip("\x00")
    if fourcc == "DX10" and len(head) >= 132:
        dxgi = struct.unpack_from("<I", head, 128)[0]
        fourcc = "DX10:%d" % dxgi
    size = os.path.getsize(path)
    return width, height, fourcc, size


def triangles_of(prim):
    mesh = UsdGeom.Mesh(prim)
    if not mesh:
        return 0
    counts = mesh.GetFaceVertexCountsAttr().Get()
    if not counts:
        return 0
    return sum(max(0, int(c) - 2) for c in counts)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    target = sys.argv[1]
    top = 12
    if "--top" in sys.argv:
        top = int(sys.argv[sys.argv.index("--top") + 1])

    stage = Usd.Stage.Open(target)
    if stage is None:
        print("could not open %s" % target)
        return 1

    base = os.path.dirname(os.path.abspath(target))

    # material prim path -> set of resolved texture files
    mat_textures = collections.defaultdict(set)
    for prim in stage.TraverseAll():
        shader = UsdShade.Shader(prim)
        if not shader:
            continue
        for attr in prim.GetAttributes():
            if attr.GetTypeName().type.typeName != "SdfAssetPath":
                continue
            value = attr.Get()
            if value is None:
                continue
            raw = getattr(value, "resolvedPath", "") or getattr(value, "path", "")
            if not raw or not raw.lower().endswith(".dds"):
                continue
            resolved = raw if os.path.isabs(raw) else os.path.join(base, raw.lstrip("./"))
            # attribute the texture to the enclosing Material, not the Shader
            owner = prim.GetPath()
            walk = prim
            while walk and walk.GetTypeName() != "Material":
                walk = walk.GetParent()
                if not walk or walk.GetPath().pathString == "/":
                    break
            if walk and walk.GetTypeName() == "Material":
                owner = walk.GetPath()
            mat_textures[owner.pathString].add((os.path.normpath(resolved), attr.GetName()))

    # mesh prim -> bound material
    mat_consumers = collections.defaultdict(list)
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        binding = UsdShade.MaterialBindingAPI(prim)
        mat = binding.ComputeBoundMaterial()[0]
        if not mat:
            continue
        mat_consumers[mat.GetPath().pathString].append(prim)

    # texture -> (materials, consuming prims)
    tex_info = {}
    for mat_path, entries in mat_textures.items():
        for resolved, attr_name in entries:
            rec = tex_info.setdefault(resolved, {"attrs": set(), "mats": set(), "prims": []})
            rec["attrs"].add(attr_name)
            rec["mats"].add(mat_path)
            rec["prims"].extend(mat_consumers.get(mat_path, []))

    rows = []
    for resolved, rec in tex_info.items():
        info = dds_header(resolved)
        if info is None:
            rows.append((0, resolved, None, rec))
            continue
        rows.append((info[3], resolved, info, rec))
    rows.sort(reverse=True, key=lambda r: r[0])

    print("stage: %s" % target)
    print("textures bound to materials: %d" % len(rows))
    print("")

    for size, resolved, info, rec in rows[:top]:
        name = os.path.basename(resolved)
        if info:
            w, h, fourcc, _ = info
            print("%8.2f MiB  %5dx%-5d %-10s %s" % (size / 1048576.0, w, h, fourcc, name))
        else:
            print("%8s      (header unreadable)            %s" % ("?", name))
        print("            inputs   : %s" % ", ".join(sorted(rec["attrs"])))
        print("            materials: %d" % len(rec["mats"]))
        for m in sorted(rec["mats"])[:3]:
            print("                %s" % m)
        prims = rec["prims"]
        tris = sum(triangles_of(p) for p in prims)
        print("            consumed by %d mesh prim(s), %s triangles" % (len(prims), "{:,}".format(tris)))
        for p in prims[:4]:
            print("                %s  (%s tris)" % (p.GetPath(), "{:,}".format(triangles_of(p))))
        if len(prims) > 4:
            print("                ... and %d more" % (len(prims) - 4))
        print("")

    return 0


if __name__ == "__main__":
    sys.exit(main())
