#!/usr/bin/env python3
"""recolor.py <Telenok.app>: today's colours of looks/make.py in a finished build, before it is signed.

The app carries them as one line of JSON (look.py's telenokUsualLook); a line of the same length takes its place."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "looks"))
sys.dont_write_bytecode = True
import make  # noqa: E402

START = b'{"light":{"background":"#'


def recolor(app):
    new, places = json.dumps(make.look(), separators=(",", ":")).encode(), 0
    if not new.startswith(START):
        sys.exit("the colours begin otherwise")
    for path in Path(app).rglob("*"):
        if path.is_symlink() or not path.is_file() or path.stat().st_size < 1 << 16:
            continue
        data, at, before = path.read_bytes(), 0, places
        while (at := data.find(START, at)) >= 0:
            end = data.index(b"\0", at)
            old = json.loads(data[at:end])
            if end - at != len(new) or [list(old[side]) for side in ("light", "dark", "loom")] != [list(make.look()[side]) for side in ("light", "dark", "loom")]:
                sys.exit("%s: another set of colours, %d bytes and %d" % (path.name, end - at, len(new)))
            data, at, places = data[:at] + new + data[end:], end, places + 1
        if places > before:
            path.write_bytes(data)
    if not places:
        sys.exit("no colours in the app")
    print("colours put in, places:", places)


if __name__ == "__main__":
    recolor(sys.argv[1])
