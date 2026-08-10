"""Find the exact prims to deactivate for the cattail and Bald Cypress performance overrides.

Authoring an override against a guessed prim path produces a layer that composes cleanly and changes nothing,
which is the worst failure mode here because it looks like it worked. So the paths come from the composed stage.

Two targets, and they want different treatment:

  * The cattails are PointInstancer groups. Deactivating the USD prototype itself would leave the instancer
    pointing at an invalid prototype, which Remix reports as an error per instancer and skips. Deactivating the
    wrapper Xform that owns the instancer removes the group cleanly instead, so this reports the wrapper.
  * The Bald Cypress children are ordinary sub-prims of a mesh replacement and can be deactivated directly.

Walks with Usd.PrimAllPrimsPredicate because the pack is built from overs, and the default predicate skips a
prim whose ancestors lack defining specifiers.
"""

from pathlib import Path

from pxr import Usd, UsdGeom

PROJECT = Path(r"C:\rtxgames\OpenMWRTX")
MOD = PROJECT / "mod.usda"
CYPRESS_HASH = "C4C05D2CF01AB815"


def main():
    print("=== mod.usda sublayer order (earlier is stronger)")
    inList = False
    for raw in MOD.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("subLayers"):
            inList = True
            continue
        if inList:
            if line.startswith("]"):
                break
            if line:
                print(f"  {line}")
    print()

    stage = Usd.Stage.Open(str(MOD))
    if stage is None:
        print("could not open the mod stage")
        return 1

    print("=== prims whose references pull in the cattail asset")
    wrappers = {}
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        stack = prim.GetPrimStack()
        hit = False
        for spec in stack:
            items = spec.referenceList.prependedItems or []
            for ref in items:
                if "cattail_plant_3d_model" in ref.assetPath:
                    hit = True
        if not hit:
            continue
        # Climb to the wrapper that owns the instancer, so deactivating it takes the whole group.
        owner = prim
        while owner and owner.GetParent() and owner.GetParent().GetPath() != stage.GetPseudoRoot().GetPath():
            parent = owner.GetParent()
            if parent.IsA(UsdGeom.PointInstancer):
                owner = parent.GetParent()
                break
            owner = parent
        wrappers.setdefault(str(owner.GetPath()), []).append(str(prim.GetPath()))

    for w, protos in sorted(wrappers.items()):
        print(f"  wrapper: {w}")
        for p in protos:
            print(f"      proto: {p}")
    print(f"  {len(wrappers)} wrapper prims own cattail prototypes")
    print()

    print(f"=== children under mesh_{CYPRESS_HASH}")
    cyp = stage.GetPrimAtPath(f"/RootNode/meshes/mesh_{CYPRESS_HASH}")
    if not cyp:
        print("  mesh prim not found in the composed stage")
    else:
        for d in Usd.PrimRange(cyp, Usd.PrimAllPrimsPredicate):
            depth = str(d.GetPath()).count("/") - 4
            if depth <= 2:
                mark = "  <- target" if d.GetName() in ("Clovers", "BarkMossHair") else ""
                print(f"  {'  ' * depth}{d.GetName()}  [{d.GetTypeName() or 'over'}]{mark}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
