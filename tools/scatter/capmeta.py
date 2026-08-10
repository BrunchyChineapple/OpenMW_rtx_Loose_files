"""Are the per-instance _remix_metadata primvars different from the mesh they reference?

This decides whether the capture's instance format is merely verbose or actively harmful.

Each inst_* Xform internally references a shared mesh prim and then authors a child "mesh" spec
carrying about twenty primvars. If those values differ per instance, they are real data and the
structure is forced. If they repeat the referenced mesh's own values, they are redundant -- and
expensive, because a local opinion inside a referenced subtree is exactly what makes a prim
un-instanceable, so USD has to compose separate geometry for every one of them.

Compares, per instance, every authored primvar against the value on the referenced mesh, and reports
how many instances differ in any field and which fields ever differ.
"""

import argparse
import collections
import os
import sys

from pxr import Sdf


def authored_primvars(spec):
    """name -> default value, for attributes authored directly on this spec."""
    if spec is None:
        return {}
    out = {}
    for name in spec.properties.keys():
        prop = spec.properties[name]
        if isinstance(prop, Sdf.AttributeSpec) and prop.default is not None:
            out[name] = prop.default
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    args = ap.parse_args()

    layer = Sdf.Layer.FindOrOpen(os.path.abspath(args.stage))
    if layer is None:
        raise SystemExit("could not open layer")

    instances_root = layer.GetPrimAtPath("/RootNode/instances")
    if instances_root is None:
        raise SystemExit("no /RootNode/instances in this stage")

    differing_instances = 0
    identical_instances = 0
    no_override = 0
    missing_target = 0
    field_differs = collections.Counter()
    field_seen = collections.Counter()
    value_sets = collections.defaultdict(set)
    example_diffs = []

    total = 0
    for name in instances_root.nameChildren.keys():
        total += 1
        inst_path = Sdf.Path("/RootNode/instances").AppendChild(name)
        inst = layer.GetPrimAtPath(inst_path)
        if inst is None:
            continue

        # Which mesh prim does it reference?
        target_path = None
        for item in inst.referenceList.GetAddedOrExplicitItems():
            if not item.assetPath and item.primPath:
                target_path = item.primPath
        if target_path is None:
            missing_target += 1
            continue

        child_override = layer.GetPrimAtPath(inst_path.AppendChild("mesh"))
        if child_override is None:
            no_override += 1
            continue

        base = layer.GetPrimAtPath(Sdf.Path(target_path).AppendChild("mesh"))
        override_values = authored_primvars(child_override)
        base_values = authored_primvars(base)

        differs = False
        for field, value in override_values.items():
            field_seen[field] += 1
            value_sets[field].add(str(value))
            if field not in base_values:
                field_differs[field + " (absent on base)"] += 1
                differs = True
            elif str(base_values[field]) != str(value):
                field_differs[field] += 1
                differs = True
                if len(example_diffs) < 6:
                    example_diffs.append("%s.%s: instance=%s base=%s"
                                         % (name, field, value, base_values[field]))
        if differs:
            differing_instances += 1
        else:
            identical_instances += 1

    print("instances examined: %d" % total)
    print("  %-46s %6d" % ("carry a child 'mesh' override", identical_instances + differing_instances))
    print("  %-46s %6d" % ("no child override", no_override))
    print("  %-46s %6d" % ("no internal reference target", missing_target))
    print()
    print("  %-46s %6d" % ("override is IDENTICAL to the referenced mesh", identical_instances))
    print("  %-46s %6d" % ("override differs in at least one field", differing_instances))
    print()

    if field_differs:
        print("fields that ever differ from the base mesh:")
        for field, count in field_differs.most_common():
            print("  %-56s %6d instances" % (field, count))
        print()
        print("examples:")
        for line in example_diffs:
            print("  %s" % line)
    else:
        print("no field on any instance differs from the mesh it references.")

    print()
    print("distinct values authored across all instances, per field:")
    for field in sorted(field_seen):
        values = value_sets[field]
        marker = "" if len(values) > 1 else "   <- constant"
        shown = ", ".join(sorted(values)[:4])
        print("  %-52s %2d distinct%s  %s" % (field, len(values), marker, shown[:60]))

    return 0


if __name__ == "__main__":
    sys.exit(main())
