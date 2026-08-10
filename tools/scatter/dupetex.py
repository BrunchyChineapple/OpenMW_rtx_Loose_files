"""How much of a capture's texture set is byte-identical duplicates?

The capture exports one image per material, named after the material, while the host deliberately creates
several materials per texture -- one per distinct surface state (roughness, alpha test, blend, normal map).
If that is what is happening, the same albedo is written out once per material that references it, and the
duplicates are exact: same source image, same export path, same bytes.

Hashes file content rather than comparing names, because the names are material keys and would not match
even for identical pixels. Reads in chunks so a 2 GB directory does not have to fit in memory.
"""

import hashlib
import os
import sys
from collections import defaultdict


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def main(directory: str) -> None:
    by_hash = defaultdict(list)
    total = 0

    for root, _dirs, files in os.walk(directory):
        for name in files:
            path = os.path.join(root, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            total += size
            by_hash[digest(path)].append((name, size))

    unique_bytes = sum(entries[0][1] for entries in by_hash.values())
    files = sum(len(entries) for entries in by_hash.values())

    print(f"  files            {files}")
    print(f"  distinct content {len(by_hash)}")
    print(f"  on disk          {total / (1 << 20):.1f} MB")
    print(f"  if deduplicated  {unique_bytes / (1 << 20):.1f} MB")
    if total:
        print(f"  wasted           {(total - unique_bytes) / (1 << 20):.1f} MB "
              f"({100.0 * (total - unique_bytes) / total:.1f}%)")

    worst = sorted(by_hash.values(), key=lambda e: len(e) * e[0][1], reverse=True)
    print("\n  worst offenders (copies x size):")
    for entries in worst[:8]:
        if len(entries) < 2:
            break
        name, size = entries[0]
        print(f"    {len(entries):4d} copies x {size / (1 << 20):7.2f} MB = "
              f"{len(entries) * size / (1 << 20):8.1f} MB   e.g. {name}")


if __name__ == "__main__":
    main(sys.argv[1])
