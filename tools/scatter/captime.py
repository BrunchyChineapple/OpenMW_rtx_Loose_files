"""Time-varying data in a capture stage, and the skeletal rig it declares.

Why this and not another size measurement. The capture references 592 MiB and costs 17 GB, and it
keeps growing while nothing in the scene changes. Growth in a static scene is not a footprint
problem, so file sizes cannot explain it -- something is being recomputed and retained per frame.

Anything time-sampled is a candidate, because a renderer given a time-varying attribute has to keep
a value per time code it evaluates. So is skeletal animation, which is the one structural feature
this host's captures have and the MGE-XE comparison's do not: Morrowind skins on the CPU and submits
static geometry, so an MGE-XE capture contains no Skeleton, no SkelAnimation and no SkelRoot at all.

Reports, for the root stage and every mesh layer it references:
  - the stage's time range and rate
  - which attributes carry time samples, and how many
  - the skeleton count, joint counts, and the size of each animation
  - whether any Mesh has time-sampled points, which would make it a deforming mesh
"""

import argparse
import collections
import os
import sys

from pxr import Usd, UsdGeom, UsdSkel, Sdf


def sample_survey(stage, label, limit_report=12):
    """Count time-sampled attributes by name, and total samples."""
    by_name = collections.Counter()
    samples_by_name = collections.Counter()
    worst = []
    animated_points = 0
    for prim in stage.TraverseAll():
        for attribute in prim.GetAttributes():
            count = attribute.GetNumTimeSamples()
            if count <= 0:
                continue
            name = attribute.GetName()
            by_name[name] += 1
            samples_by_name[name] += count
            worst.append((count, str(prim.GetPath()), name))
            if name == "points":
                animated_points += 1

    print("  [%s] attributes carrying time samples: %d distinct names, %d attributes, %d samples total"
          % (label, len(by_name), sum(by_name.values()), sum(samples_by_name.values())))
    if by_name:
        for name, count in by_name.most_common(limit_report):
            print("      %-34s on %5d prims, %7d samples total"
                  % (name, count, samples_by_name[name]))
    if animated_points:
        print("      NOTE: %d Mesh prims have time-sampled points (deforming geometry)"
              % animated_points)
    return by_name, samples_by_name, worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--follow-meshes", type=int, default=40,
                    help="how many referenced mesh layers to open and survey")
    args = ap.parse_args()

    stage_path = os.path.abspath(args.stage)
    stage = Usd.Stage.Open(stage_path)
    if not stage:
        raise SystemExit("could not open %s" % stage_path)

    print("stage: %s" % stage_path)
    print()
    print("time configuration:")
    print("  %-28s %s" % ("timeCodesPerSecond", stage.GetTimeCodesPerSecond()))
    print("  %-28s %s" % ("framesPerSecond", stage.GetFramesPerSecond()))
    print("  %-28s %s" % ("startTimeCode", stage.GetStartTimeCode()))
    print("  %-28s %s" % ("endTimeCode", stage.GetEndTimeCode()))
    print("  %-28s %s" % ("has authored time range", stage.HasAuthoredTimeCodeRange()))
    print()

    sample_survey(stage, "root stage")
    print()

    # --- skeletons ------------------------------------------------------------------------------
    skel_roots = []
    skeletons = []
    animations = []
    for prim in stage.TraverseAll():
        if prim.IsA(UsdSkel.Root):
            skel_roots.append(prim)
        if prim.IsA(UsdSkel.Skeleton):
            skeletons.append(prim)
        if prim.IsA(UsdSkel.Animation):
            animations.append(prim)

    print("skeletal rig:")
    print("  %-28s %d" % ("SkelRoot prims", len(skel_roots)))
    print("  %-28s %d" % ("Skeleton prims", len(skeletons)))
    print("  %-28s %d" % ("SkelAnimation prims", len(animations)))

    total_joints = 0
    for prim in skeletons:
        skel = UsdSkel.Skeleton(prim)
        joints = skel.GetJointsAttr().Get()
        if joints:
            total_joints += len(joints)
    print("  %-28s %d" % ("joints across skeletons", total_joints))

    anim_samples = 0
    anim_detail = []
    for prim in animations:
        anim = UsdSkel.Animation(prim)
        rot = anim.GetRotationsAttr()
        trans = anim.GetTranslationsAttr()
        scales = anim.GetScalesAttr()
        counts = [a.GetNumTimeSamples() for a in (rot, trans, scales) if a]
        joints = anim.GetJointsAttr().Get()
        njoints = len(joints) if joints else 0
        biggest = max(counts) if counts else 0
        anim_samples += sum(counts)
        anim_detail.append((biggest, njoints, str(prim.GetPath())))
    print("  %-28s %d" % ("animation time samples", anim_samples))
    if anim_detail:
        anim_detail.sort(reverse=True)
        print("  largest animations (samples x joints):")
        for biggest, njoints, path in anim_detail[:8]:
            print("      %5d samples  %4d joints  %s" % (biggest, njoints, path))

    # How many skinned meshes hang off those roots, and how big they are.
    skinned = 0
    skinned_points = 0
    for prim in stage.TraverseAll():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        binding = UsdSkel.BindingAPI(prim)
        if not binding:
            continue
        indices = binding.GetJointIndicesAttr()
        if indices and indices.HasAuthoredValue():
            skinned += 1
            points = UsdGeom.Mesh(prim).GetPointsAttr().Get()
            if points:
                skinned_points += len(points)
    print("  %-28s %d" % ("skinned Mesh prims", skinned))
    print("  %-28s %s" % ("points in skinned meshes", "{:,}".format(skinned_points)))
    print()

    # --- referenced mesh layers -----------------------------------------------------------------
    root = stage.GetRootLayer()
    mesh_layers = []
    for prim in stage.TraverseAll():
        arc = prim.GetMetadata("references")
        if not arc:
            continue
        items = arc.GetAddedOrExplicitItems() if hasattr(arc, "GetAddedOrExplicitItems") else []
        for item in items:
            target = getattr(item, "assetPath", None)
            if not target:
                continue
            absolute = os.path.normpath(root.ComputeAbsolutePath(target))
            if os.sep + "meshes" + os.sep in absolute and absolute not in mesh_layers:
                mesh_layers.append(absolute)

    print("referenced mesh layers: %d (surveying up to %d)"
          % (len(mesh_layers), args.follow_meshes))
    aggregate_names = collections.Counter()
    aggregate_samples = collections.Counter()
    animated_point_layers = 0
    for path in mesh_layers[:args.follow_meshes]:
        try:
            sub = Usd.Stage.Open(path)
        except Exception as exc:
            print("  could not open %s: %s" % (os.path.basename(path), exc))
            continue
        if not sub:
            continue
        for prim in sub.TraverseAll():
            for attribute in prim.GetAttributes():
                count = attribute.GetNumTimeSamples()
                if count <= 0:
                    continue
                aggregate_names[attribute.GetName()] += 1
                aggregate_samples[attribute.GetName()] += count
                if attribute.GetName() == "points":
                    animated_point_layers += 1
    if aggregate_names:
        print("  time-sampled attributes inside mesh layers:")
        for name, count in aggregate_names.most_common(12):
            print("      %-34s on %5d prims, %7d samples"
                  % (name, count, aggregate_samples[name]))
        if animated_point_layers:
            print("      NOTE: %d mesh prims in referenced layers have time-sampled points"
                  % animated_point_layers)
    else:
        print("  none carry time samples")


if __name__ == "__main__":
    sys.exit(main())
