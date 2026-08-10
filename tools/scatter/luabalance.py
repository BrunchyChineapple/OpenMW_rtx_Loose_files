"""Crude Lua block-balance check.

Not a parser. It strips comments and string literals, then counts the tokens that open a block against
the 'end'/'until' that close one. A balanced file can still be invalid Lua, but an unbalanced one is
certainly invalid -- which is the mistake an edit that moves a block of code is actually liable to make,
and the one that would silently disable a mod at load.
"""

import re
import sys

OPEN = ("function", "if", "for", "while", "do", "repeat")
CLOSE = ("end", "until")


def strip(src: str) -> str:
    # Long brackets first, so a --[[ ]] comment is not mistaken for two short ones.
    src = re.sub(r"--\[(=*)\[.*?\]\1\]", " ", src, flags=re.S)
    src = re.sub(r"\[(=*)\[.*?\]\1\]", ' "" ', src, flags=re.S)
    src = re.sub(r"--[^\n]*", " ", src)
    src = re.sub(r'"(\\.|[^"\\])*"', ' "" ', src)
    src = re.sub(r"'(\\.|[^'\\])*'", ' "" ', src)
    return src


def check(path: str) -> int:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        src = handle.read()

    depth = 0
    line_no = 1
    worst = None
    # 'do' after 'for'/'while' opens no new block of its own, so those are counted once.
    text = strip(src)
    text = re.sub(r"\b(for|while)\b((?:(?!\bdo\b|\bend\b).)*?)\bdo\b", r"for\2", text, flags=re.S)
    # 'elseif ... then' likewise continues the current 'if'.
    text = re.sub(r"\belseif\b", "XX", text)

    for token in re.finditer(r"\b\w+\b|\n", text):
        word = token.group(0)
        if word == "\n":
            line_no += 1
            continue
        if word in OPEN:
            depth += 1
        elif word in CLOSE:
            depth -= 1
            if depth < 0 and worst is None:
                worst = line_no

    name = path.rsplit("\\", 1)[-1]
    if depth == 0 and worst is None:
        print(f"  OK       {name}")
        return 0
    where = f" first unmatched close near line {worst}" if worst else ""
    print(f"  UNBALANCED {name}: depth {depth:+d}{where}")
    return 1


if __name__ == "__main__":
    sys.exit(sum(check(p) for p in sys.argv[1:]))
