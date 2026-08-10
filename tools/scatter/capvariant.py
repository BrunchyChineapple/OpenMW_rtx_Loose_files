"""Cut-down copies of a capture stage, to find where the toolkit's memory actually goes.

The measurements so far: the capture references 592 MiB of assets and holds 562,000 triangles, the
toolkit spends 17 GB on it and keeps climbing, and the MGE-XE capture of the same room sits at 7.5 GB
and stays there. Orphaned files, replacement mod layers, and skeletal animation have each been ruled
out by measurement. What is left standing is the structure of the instance prims.

Each of the 1210 inst_* Xforms internally references a shared mesh prim and then authors about twenty
primvars:_remix_metadata:* attributes on a child "mesh" spec. The referenced mesh carries none of
them, and sixteen of the twenty hold the same value on every instance in the capture -- they are
fixed-function D3D9 state, and this host submits through the Remix API and has none. The cost is not
the bytes: a local opinion inside a referenced subtree is what makes a prim ineligible for USD
instancing, so every instance composes its own copy of the geometry instead of sharing a prototype.

Each variant below removes one suspect and nothing else. Built by copying the layer and editing it
with Sdf directly, rather than through Usd.Stage: Usd.Stage.Open returns a cached stage for a path
that is already open, so an earlier version of this file silently applied every variant to one shared
stage and produced five copies of the same cumulative edit.

    usdpy.cmd capvariant.py <stage.usd>
"""

import argparse
import os
import shutil
import sys

from pxr import Sdf, Usd, UsdShade


def copy_layer(stage_path, suffix):
    """A private on-disk copy of the layer, opened for editing."""
    directory = os.path.dirname(stage_path)
    stem = os.path.splitext(os.path.basename(stage_path))[0]
    target = os.path.join(directory, "%s_%s.usd" % (stem, suffix))
    if os.path.exists(target):
        os.remove(target)
    shutil.copy2(stage_path, target)
    layer = Sdf.Layer.FindOrOpen(target)
    if layer is None:
        raise SystemExit("could not open the copy at %s" % target)
    return target, layer


def instance_specs(layer):
    root = layer.GetPrimAtPath("/RootNode/instances")
    if root is None:
        return []
    out = []
    for name in root.nameChildren.keys():
        spec = layer.GetPrimAtPath(Sdf.Path("/RootNode/instances").AppendChild(name))
        if spec is not None:
            out.append(spec)
    return out


def strip_instance_overrides(layer):
    """Remove the child 'mesh' spec each instance authors inside its referenced subtree."""
    removed = 0
    for spec in instance_specs(layer):
        if "mesh" in spec.nameChildren:
            del spec.nameChildren["mesh"]
            removed += 1
    return removed


def mark_instanceable(layer):
    marked = 0
    for spec in instance_specs(layer):
        # Only meaningful for a prim that actually composes a reference.
        if not spec.referenceList.GetAddedOrExplicitItems():
            continue
        spec.SetInfo("instanceable", True)
        marked += 1
    return marked


def deactivate_by_type(layer, type_names):
    """Switch off every prim of the given types, anywhere in the layer."""
    switched = 0
    wanted = set(type_names)

    def walk(spec):
        nonlocal switched
        if spec.typeName in wanted:
            spec.SetInfo("active", False)
            switched += 1
            return
        for name in list(spec.nameChildren.keys()):
            walk(spec.nameChildren[name])

    for name in list(layer.rootPrims.keys()):
        walk(layer.rootPrims[name])
    return switched


def unbind_materials(layer):
    """Drop every material:binding relationship, so no MDL compiles and no texture is fetched."""
    dropped = 0

    def walk(spec):
        nonlocal dropped
        for name in list(spec.properties.keys()):
            if "material:binding" in name:
                del spec.properties[name]
                dropped += 1
        for name in list(spec.nameChildren.keys()):
            walk(spec.nameChildren[name])

    for name in list(layer.rootPrims.keys()):
        walk(layer.rootPrims[name])
    return dropped


def repoint_large_textures(stage_path, threshold_bytes=4 * 1024 * 1024):
    """Point every large texture at the smallest texture in the capture.

    Leaves the material count, the mesh count and the MDL compilation untouched, so the only thing
    that changes is how many texels have to be resident.

    Works on the composed stage rather than the root layer, because the Shader prims are not authored
    in the capture's root layer at all -- /RootNode/Looks/mat_X references materials/mat_X.usda and
    the shader lives inside that file. Editing the root layer therefore writes an override, which is
    what is wanted here: the referenced material files are shared with the original capture and must
    not be touched.
    """
    stage = Usd.Stage.Open(stage_path)
    if stage is None:
        return 0, 0, None, 0
    directory = os.path.dirname(stage_path)

    entries = []
    smallest_absolute = None
    smallest_size = None
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdShade.Shader):
            continue
        for shade_input in UsdShade.Shader(prim).GetInputs():
            value = shade_input.Get()
            if not isinstance(value, Sdf.AssetPath):
                continue
            # resolvedPath, not path: the authored value is "..\textures\X.dds" and it is relative to
            # the material file that authored it, not to this stage. Joining it against the stage
            # directory lands one level too high and finds nothing.
            absolute = value.resolvedPath
            if not absolute or not os.path.isfile(absolute):
                continue
            size = os.path.getsize(absolute)
            entries.append((shade_input, absolute, size))
            if smallest_size is None or size < smallest_size:
                smallest_size = size
                smallest_absolute = absolute

    if smallest_absolute is None:
        return 0, 0, None, 0

    # The override is authored into this variant's root layer, so express the stand-in relative to
    # that layer rather than reusing a path written relative to a material file.
    stand_in = os.path.relpath(smallest_absolute, directory).replace(os.sep, "/")

    swapped = 0
    saved = 0
    for shade_input, _absolute, size in entries:
        if size < threshold_bytes:
            continue
        shade_input.Set(Sdf.AssetPath("./" + stand_in))
        swapped += 1
        saved += size - smallest_size
    stage.GetRootLayer().Save()
    return swapped, len(entries), stand_in, saved


# Each builder mutates its own copy of the layer and returns a one-line description of what it did.
def build_nometa(layer):
    n = strip_instance_overrides(layer)
    return "removed the child 'mesh' override from %d instances" % n


def build_shared(layer):
    n = strip_instance_overrides(layer)
    m = mark_instanceable(layer)
    return "removed %d instance overrides and marked %d instances instanceable" % (n, m)


def build_noskel(layer):
    n = deactivate_by_type(layer, ("SkelRoot",))
    return "deactivated %d SkelRoot prims" % n


def build_nolights(layer):
    n = deactivate_by_type(layer, ("SphereLight", "DistantLight", "DomeLight", "RectLight",
                                   "DiskLight", "CylinderLight"))
    return "deactivated %d light prims" % n


def deactivate_group(layer, group_name):
    """Switch off one child of /RootNode, e.g. every mesh or every instance."""
    spec = layer.GetPrimAtPath(Sdf.Path("/RootNode").AppendChild(group_name))
    if spec is None:
        return 0
    count = 0
    for name in list(spec.nameChildren.keys()):
        spec.nameChildren[name].SetInfo("active", False)
        count += 1
    return count


def build_empty(layer):
    """The control this investigation should have started with.

    Keeps the stage exactly as it is -- same RenderSettings, same remix_config, same metersPerUnit,
    same camera, same lights -- and switches off every piece of geometry. If the toolkit still spends
    the same memory on this, then the figure is its own baseline and nothing about the capture's
    content is responsible. Without this number, every content measurement is uninterpretable, which
    is precisely the position the earlier variants left us in.
    """
    meshes = deactivate_group(layer, "meshes")
    instances = deactivate_group(layer, "instances")
    return "deactivated %d mesh prims and %d instance prims; config and lights untouched" % (
        meshes, instances)


def build_bare(layer):
    """Geometry, lights and materials all off: only the stage-level configuration remains."""
    meshes = deactivate_group(layer, "meshes")
    instances = deactivate_group(layer, "instances")
    lights = deactivate_by_type(layer, ("SphereLight", "DistantLight", "DomeLight", "RectLight",
                                        "DiskLight", "CylinderLight"))
    dropped = unbind_materials(layer)
    return ("deactivated %d meshes, %d instances, %d lights and dropped %d bindings"
            % (meshes, instances, lights, dropped))


def build_nomaterial(layer):
    n = unbind_materials(layer)
    return "dropped %d material:binding relationships" % n


def build_smalltex(layer):
    # Needs the composed stage, so it reopens by path and saves the root layer itself.
    path = layer.realPath
    del layer
    swapped, total, stand_in, saved = repoint_large_textures(path)
    if stand_in is None:
        return "no textures found"
    return ("repointed %d of %d textures at %s, dropping %.1f MiB of texels"
            % (swapped, total, os.path.basename(stand_in), saved / 1048576.0))


BUILDERS = [
    ("empty", "CONTROL: all geometry off, config and lights kept", build_empty),
    ("bare", "CONTROL: geometry, lights and materials all off", build_bare),
    ("shared", "instance overrides removed AND marked instanceable", build_shared),
    ("nometa", "instance overrides removed only", build_nometa),
    ("smalltex", "textures over 4 MiB replaced with a tiny one", build_smalltex),
    ("nomaterial", "materials unbound: no MDL, no textures", build_nomaterial),
    ("noskel", "skeletons off", build_noskel),
    ("nolights", "lights off", build_nolights),
]

ORDER_NOTE = """
Load each in the toolkit and note peak VRAM. What each result would mean:

  shared      the proposed fix. If this collapses, the capture's per-instance metadata is the
              cause and the change belongs in rtx_game_capturer.cpp.
  nometa      separates "the override exists" from "instancing is enabled". If nometa alone
              already drops, composition of the overrides is the cost rather than instancing.
  smalltex    if only this drops, it is plain texture residency and the fix is compression.
  nomaterial  removes MDL compilation and all texture fetching at once.
  noskel      the other thing MGE-XE captures do not have.
  nolights    cheapest to rule out.

Note for the two instance variants: four of the twenty metadata fields do vary in this capture
(alphaTestEnabled, alphaTestCompareOp, alphaTestReferenceValue, alphaBlendEnabled), so alpha-tested
surfaces may render differently in those two. They are memory experiments, not candidate output.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--only", help="build just this variant")
    ap.add_argument("--clean", action="store_true", help="delete previously built variants and stop")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    if not os.path.isfile(stage_path):
        raise SystemExit("no such stage: %s" % stage_path)
    directory = os.path.dirname(stage_path)
    stem = os.path.splitext(os.path.basename(stage_path))[0]
    thumbs = os.path.join(directory, "thumbs")

    if args.clean:
        removed = 0
        for suffix, _description, _builder in BUILDERS:
            for candidate in (os.path.join(directory, "%s_%s.usd" % (stem, suffix)),):
                if os.path.exists(candidate):
                    os.remove(candidate)
                    removed += 1
            if os.path.isdir(thumbs):
                for name in os.listdir(thumbs):
                    if name.startswith("%s_%s." % (stem, suffix)):
                        os.remove(os.path.join(thumbs, name))
                        removed += 1
        print("removed %d files" % removed)
        return 0

    made = []
    for suffix, description, builder in BUILDERS:
        if args.only and args.only != suffix:
            continue
        target, layer = copy_layer(stage_path, suffix)
        summary = builder(layer)
        layer.Save()
        # Drop it from USD's cache so a later run re-reads from disk.
        del layer
        made.append(target)
        print("%-28s %s" % (os.path.basename(target), description))
        print("%-28s   %s  (%.0f KB)" % ("", summary, os.path.getsize(target) / 1024.0))

    # A thumbnail makes each variant show up in the toolkit's capture list next to the original.
    if os.path.isdir(thumbs) and made:
        source_thumb = None
        for name in os.listdir(thumbs):
            if name.startswith(stem + "."):
                source_thumb = os.path.join(thumbs, name)
                break
        if source_thumb:
            extension = os.path.splitext(source_thumb)[1]
            for target in made:
                variant_stem = os.path.splitext(os.path.basename(target))[0]
                copy_to = os.path.join(thumbs, variant_stem + extension)
                if not os.path.exists(copy_to):
                    shutil.copy2(source_thumb, copy_to)
            print("\ncopied thumbnails so the variants appear in the capture list")

    print(ORDER_NOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
