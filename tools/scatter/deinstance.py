"""Rewrite a capture so its instances can share geometry, and measure whether that collapses the cost.

Tests one prediction before the exporter is changed to do this properly.

The measurement that prompted it, on a Seyda Neen exterior capture taken with replacements disabled:

    /RootNode/meshes      3,167 meshes   11,467,737 triangles   12.1%   unique geometry
    /RootNode/instances   9,197 meshes   83,486,318 triangles   87.9%   the same geometry again

The engine submitted 5.0-5.6 million triangles for that view. The capture's unique geometry is 11.5
million, which is the resident mesh cache rather than the visible set and is a separate question. The
83.5 million is pure duplication: game_exporter.cpp defines a Mesh prim at instancePath/mesh on every
instance in order to hang twenty primvars:_remix_metadata:* attributes on it, and a local opinion inside
a referenced subtree makes the prim ineligible for USD instancing. Nothing can share a prototype, so
every instance composes its own copy.

Sixteen of those twenty fields hold the same value on every instance in the capture; only
alphaTestEnabled, alphaTestCompareOp, alphaTestReferenceValue and alphaBlendEnabled vary at all. So the
metadata can live on the mesh definition, with a per-instance override written only where an instance
genuinely differs.

This does that rewrite on a copy of an existing capture:

  1. read every instance's metadata, and group instances by the mesh they reference
  2. for each mesh, take the most common metadata among its instances as the mesh-level value and write
     it onto the mesh definition prim
  3. delete the child mesh override from instances matching that value, and mark them instanceable
  4. leave instances that genuinely differ exactly as they are, still carrying their own override
  5. report the composed triangle count before and after

If the count does not collapse, the analysis is wrong and the exporter should not be changed.

    usdpy.cmd deinstance.py <stage.usd>
"""

import argparse
import collections
import os
import shutil
import sys

from pxr import Usd, UsdGeom, Sdf

METADATA_PREFIX = "primvars:_remix_metadata:"


def composed_triangles(path):
    """Triangles as a renderer would see them, counting instance copies separately."""
    stage = Usd.Stage.Open(path)
    total = 0
    prims = 0
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        counts = UsdGeom.Mesh(prim).GetFaceVertexCountsAttr().Get()
        if counts:
            total += sum(max(0, c - 2) for c in counts)
            prims += 1
    return total, prims


def read_metadata(spec):
    """The authored _remix_metadata values on a prim spec, as a comparable tuple."""
    if spec is None:
        return None
    values = {}
    for name in spec.properties.keys():
        if not name.startswith(METADATA_PREFIX):
            continue
        prop = spec.properties[name]
        if isinstance(prop, Sdf.AttributeSpec) and prop.default is not None:
            values[name] = (str(prop.typeName), str(prop.default))
    return tuple(sorted(values.items())) if values else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--suffix", default="shared")
    args = ap.parse_args()

    source = os.path.abspath(args.stage)
    directory = os.path.dirname(source)
    stem = os.path.splitext(os.path.basename(source))[0]
    target = os.path.join(directory, "%s_%s.usd" % (stem, args.suffix))

    before_tris, before_prims = composed_triangles(source)
    print("before: %s triangles across %s Mesh prims"
          % ("{:,}".format(before_tris), "{:,}".format(before_prims)))
    print()

    if os.path.exists(target):
        os.remove(target)
    shutil.copy2(source, target)
    layer = Sdf.Layer.FindOrOpen(target)
    if layer is None:
        raise SystemExit("could not open the copy")

    instances_root = layer.GetPrimAtPath("/RootNode/instances")
    if instances_root is None:
        raise SystemExit("no /RootNode/instances in this stage")

    # Group instances by the mesh prim they internally reference, recording each one's metadata.
    by_mesh = collections.defaultdict(list)
    no_reference = 0
    for name in instances_root.nameChildren.keys():
        inst_path = Sdf.Path("/RootNode/instances").AppendChild(name)
        inst = layer.GetPrimAtPath(inst_path)
        if inst is None:
            continue
        target_path = None
        for item in inst.referenceList.GetAddedOrExplicitItems():
            if not item.assetPath and item.primPath:
                target_path = str(item.primPath)
        if target_path is None:
            no_reference += 1
            continue
        child = layer.GetPrimAtPath(inst_path.AppendChild("mesh"))
        by_mesh[target_path].append((inst_path, read_metadata(child)))

    print("%d instances reference a mesh prim, %d do not" % (
        sum(len(v) for v in by_mesh.values()), no_reference))
    print("%d distinct referenced mesh prims" % len(by_mesh))
    print()

    promoted = 0
    stripped = 0
    kept = 0
    marked = 0
    for mesh_path, entries in by_mesh.items():
        # The majority metadata becomes the mesh-level value.
        tally = collections.Counter(meta for _p, meta in entries if meta is not None)
        if not tally:
            # No instance carried metadata; just mark them instanceable.
            for inst_path, _meta in entries:
                spec = layer.GetPrimAtPath(inst_path)
                if spec is not None and spec.referenceList.GetAddedOrExplicitItems():
                    spec.SetInfo("instanceable", True)
                    marked += 1
            continue
        common, _count = tally.most_common(1)[0]

        # Write the common metadata onto the mesh definition's child mesh prim, creating it if needed.
        mesh_child_path = Sdf.Path(mesh_path).AppendChild("mesh")
        mesh_child = layer.GetPrimAtPath(mesh_child_path)
        if mesh_child is None:
            parent = layer.GetPrimAtPath(Sdf.Path(mesh_path))
            if parent is None:
                continue
            mesh_child = Sdf.PrimSpec(parent, "mesh", Sdf.SpecifierOver)
        for name, (type_name, default_repr) in common:
            existing = mesh_child.properties.get(name)
            if existing is not None:
                continue
            # Recreate the attribute with the same type and value as the instance carried.
            attr = Sdf.AttributeSpec(mesh_child, name, Sdf.ValueTypeNames.Find(type_name))
            source_spec = None
            for inst_path, meta in entries:
                if meta == common:
                    source_spec = layer.GetPrimAtPath(inst_path.AppendChild("mesh"))
                    break
            if source_spec is not None and name in source_spec.properties:
                attr.default = source_spec.properties[name].default
        promoted += 1

        # Strip matching instance overrides and mark those instances instanceable.
        for inst_path, meta in entries:
            spec = layer.GetPrimAtPath(inst_path)
            if spec is None:
                continue
            if meta == common and "mesh" in spec.nameChildren:
                del spec.nameChildren["mesh"]
                stripped += 1
                if spec.referenceList.GetAddedOrExplicitItems():
                    spec.SetInfo("instanceable", True)
                    marked += 1
            elif meta is not None:
                kept += 1

    layer.Save()
    del layer

    print("promoted metadata onto %d mesh definitions" % promoted)
    print("stripped %d redundant instance overrides" % stripped)
    print("kept %d instance overrides that genuinely differ" % kept)
    print("marked %d instances instanceable" % marked)
    print()

    after_tris, after_prims = composed_triangles(target)
    print("after:  %s triangles across %s Mesh prims"
          % ("{:,}".format(after_tris), "{:,}".format(after_prims)))
    print()
    if after_tris:
        print("composed triangles %.2fx lower (%s -> %s)"
              % (before_tris / float(after_tris), "{:,}".format(before_tris),
                 "{:,}".format(after_tris)))
    print("wrote %s" % os.path.basename(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
