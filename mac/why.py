#!/usr/bin/env python3
"""why.py <xcodebuild's log>: the places where a build broke. A killed or fallen compiler leaves no "error:" of its own."""
import re
import sys

SIGN = re.compile(r"error:|fatal|failed with|failed due|signal|Killed|Stack dump|Assertion|LLVM ERROR|out of memory|crash", re.I)
SKIP = re.compile(r"warning:|note:|^\s*(cd|export|builtin-|/Applications/Xcode)|-D[A-Z]")
lines = open(sys.argv[1], errors="replace").read().split("\n")
told, last = 0, -9
for number, line in enumerate(lines):
    if told > 160:
        break
    if SIGN.search(line) and not SKIP.search(line) and len(line) < 2000:
        for one in range(max(last + 1, number - 1), min(len(lines), number + 4)):
            print(one + 1, lines[one][:300])
            told += 1
        last = number + 3
