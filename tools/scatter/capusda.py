"""Print the authored USDA for a few prims, straight from the layer.

The composed view says an instance prim "is" a Mesh with inline points, which is what a reference
looks like once it has been composed and does not distinguish an internal reference from a copy. The
difference decides whether the geometry can be shared, so it has to be read from the layer as
authored rather than from the composed stage.
"""

import argparse
import os
import sys

from pxr import Sdf


def show(layer, path, depth=0, max_depth=2):
    spec = layer.GetPrimAtPath(path)
    if spec is None:
        print("  (no spec at %s)" % path)
        return
    pad = "  " * (depth + 1)
    print("%sdef %s \"%s\"" % (pad, spec.typeName or "", spec.name))
    if spec.referenceList.GetAddedOrExplicitItems():
        for item in spec.referenceList.GetAddedOrExplicitItems():
            print("%s    references = @%s@<%s>" % (pad, item.assetPath, item.primPath))
    if spec.inheritPathList.GetAddedOrExplicitItems():
        print("%s    inherits = %s" % (pad, spec.inheritPathList.GetAddedOrExplicitItems()))
    if spec.specializesList.GetAddedOrExplicitItems():
        print("%s    specializes = %s" % (pad, spec.specializesList.GetAddedOrExplicitItems()))
    if spec.payloadList.GetAddedOrExplicitItems():
        print("%s    payload = %s" % (pad, spec.payloadList.GetAddedOrExplicitItems()))
    if spec.HasInfo("instanceable"):
        print("%s    instanceable = %s" % (pad, spec.GetInfo("instanceable")))
    for name in spec.properties.keys():
        prop = spec.properties[name]
        summary = ""
        if isinstance(prop, Sdf.AttributeSpec):
            default = prop.default
            if default is None:
                summary = "(no default)"
            elif hasattr(default, "__len__") and not isinstance(default, str):
                summary = "%s[%d]" % (prop.typeName, len(default))
            else:
                summary = "%s = %s" % (prop.typeName, str(default)[:70])
        elif isinstance(prop, Sdf.RelationshipSpec):
            summary = "rel -> %s" % list(prop.targetPathList.GetAddedOrExplicitItems())
        print("%s    %-28s %s" % (pad, name, summary))
    if depth < max_depth:
        for child in spec.nameChildren.keys():
            show(layer, path.AppendChild(child), depth + 1, max_depth)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--paths", nargs="*", default=None)
    args = ap.parse_args()

    layer = Sdf.Layer.FindOrOpen(os.path.abspath(args.stage))
    if layer is None:
        raise SystemExit("could not open layer")

    paths = args.paths
    if not paths:
        # One mesh definition and one instance, chosen from the layer itself.
        paths = []
        meshes = layer.GetPrimAtPath("/RootNode/meshes")
        if meshes:
            names = list(meshes.nameChildren.keys())
            if names:
                paths.append("/RootNode/meshes/%s" % names[0])
        instances = layer.GetPrimAtPath("/RootNode/instances")
        if instances:
            names = list(instances.nameChildren.keys())
            for name in names[:3]:
                paths.append("/RootNode/instances/%s" % name)

    for path in paths:
        print("=" * 78)
        print(path)
        show(layer, Sdf.Path(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
