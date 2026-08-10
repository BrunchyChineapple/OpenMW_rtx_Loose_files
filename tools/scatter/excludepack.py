"""Pull the Seyda Neen land textures out of a landscape pack before it is installed.

A landscape texture is one shared file, so a texture Seyda Neen paints with cannot be replaced anywhere
without being replaced there too. Keeping the town vanilla therefore means removing those files from the
pack entirely, which also removes them from every other cell that uses them -- unavoidable, and worth
stating plainly rather than discovering later.

Moves rather than deletes, into a sibling folder, so the pack can be put back together if the call turns
out to be wrong. The destination is a sibling and not a subfolder on purpose: a subfolder would be copied
into the install along with everything else.

Suffixes are stripped so a base texture takes its whole family with it -- the normal map, the specular map
and the glow map are useless on their own and would sit in the install shadowing nothing.
"""

import argparse
import shutil
from pathlib import Path

# Longest first, so _diffusespec is not mistaken for _spec's stem and _nh not for _n's.
SUFFIXES = ("_diffusespec", "_spec", "_nh", "_n", "_g", "_e")


def base_stem(stem):
    low = stem.lower()
    for suffix in SUFFIXES:
        if low.endswith(suffix):
            return low[: -len(suffix)]
    return low


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", default=str(Path.home() / "Desktop" / "00 core" / "Textures"))
    ap.add_argument("--list", default=str(Path(__file__).with_name("seyda_land_textures.txt")))
    ap.add_argument("--apply", action="store_true", help="actually move the files")
    args = ap.parse_args()

    pack = Path(args.pack)
    exclude = {
        line.strip().lower()
        for line in Path(args.list).read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    print(f"pack:      {pack}")
    print(f"exclude:   {len(exclude)} land textures from {Path(args.list).name}")

    files = sorted(p for p in pack.rglob("*.dds") if p.is_file())
    print(f"pack files: {len(files)}")

    hits, kept = [], []
    for f in files:
        (hits if base_stem(f.stem) in exclude else kept).append(f)

    # Grouped by the land texture responsible, which is what makes the list checkable at a glance.
    by_base = {}
    for f in hits:
        by_base.setdefault(base_stem(f.stem), []).append(f)

    print(f"\n=== {len(hits)} file(s) to remove, covering {len(by_base)} land texture(s)")
    total = 0
    for base in sorted(by_base):
        group = by_base[base]
        size = sum(f.stat().st_size for f in group)
        total += size
        print(f"  {base:<30} {len(group)} file(s), {size / 1048576:6.1f} MiB")
        for f in sorted(group):
            print(f"      {f.relative_to(pack)}")

    print(f"\n  total to remove: {total / 1048576:.1f} MiB")
    kept_size = sum(f.stat().st_size for f in kept)
    print(f"  remaining pack:  {len(kept)} file(s), {kept_size / 1048576:.1f} MiB")

    # Which excluded land textures the pack never covered anyway. Useful as a check on the list: an entry
    # here is one this pack was not going to touch.
    covered = set(by_base)
    print(f"\n  of the {len(exclude)} excluded textures, {len(covered)} appear in this pack")
    absent = sorted(exclude - covered)
    if absent:
        print(f"  not in the pack: {', '.join(absent)}")

    if not args.apply:
        print("\ndry run; pass --apply to move the files")
        return 0

    dest_root = pack.parent / "_excluded_seyda_neen"
    moved = 0
    for f in hits:
        dest = dest_root / f.relative_to(pack)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(dest))
        moved += 1
    print(f"\nmoved {moved} file(s) to {dest_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
