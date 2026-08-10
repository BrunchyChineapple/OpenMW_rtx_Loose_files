"""Is this mp3 the same audio concatenated N times?

The keytar mod declares its music as 195.9 s long while the shipped file decodes to 789.5 s -- almost
exactly four times that. If the file is a literal concatenation of four copies of one encoded song, the
byte ranges are identical and the file can be trimmed to one copy with no audible change and a quarter of
the decoded memory. If they differ, it is four different pieces of audio and trimming would remove music.

Compares raw bytes rather than decoded audio deliberately: a literal concatenation is byte-identical, and
anything that is not byte-identical needs a listen rather than a script.
"""

import hashlib
import sys


def report(path: str, parts: int) -> None:
    with open(path, "rb") as handle:
        data = handle.read()

    size = len(data)
    span = size // parts
    print(f"{path}\n  size {size} bytes, comparing {parts} spans of {span}")

    digests = []
    for i in range(parts):
        chunk = data[i * span : (i + 1) * span]
        digests.append(hashlib.sha256(chunk).hexdigest())
        print(f"  span {i}: {digests[-1][:24]}")

    if len(set(digests)) == 1:
        print(f"  IDENTICAL: the file is {parts} copies of the same {span} bytes")
        return

    # A concatenation can still be off by a tag or a partial frame at each join, so say how far the first
    # divergence is rather than only that there is one.
    first = data[:span]
    for i in range(1, parts):
        chunk = data[i * span : (i + 1) * span]
        common = 0
        for a, b in zip(first, chunk):
            if a != b:
                break
            common += 1
        print(f"  span 0 vs {i}: first {common} bytes match ({100.0 * common / span:.2f}% of the span)")
    print("  NOT identical")


if __name__ == "__main__":
    report(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 4)
