#!/usr/bin/env python3
"""why.py <xcodebuild's log>: the places where a build broke. A killed or fallen compiler leaves no "error:" of its own."""
import re
import sys

# Whole words: SwiftSignalKit and CrashReports are on hundreds of lines and used to take all the room.
SIGN = re.compile(r"error:|fatal|failed with|failed due|commands? failed|\bsignal\b|\bKilled\b|Stack dump|\bAssertion\b|LLVM ERROR|out of memory|\bcrash(ed)?\b", re.I)
SKIP = re.compile(r"warning:|note:|^\s*(cd|export|builtin-|/Applications/Xcode)|-D[A-Z]")
lines = open(sys.argv[1], errors="replace").read().split("\n")
errors = list(dict.fromkeys(line.strip()[:300] for line in lines if "error:" in line and not SKIP.search(line) and len(line) < 2000))
print("errors:", len(errors), *errors[:40], sep="\n")
told, last = 0, -9
for number, line in enumerate(lines):
    if told > 160:
        break
    if SIGN.search(line) and not SKIP.search(line) and len(line) < 2000:
        for one in range(max(last + 1, number - 1), min(len(lines), number + 4)):
            print(one + 1, lines[one][:300])
            told += 1
        last = number + 3
