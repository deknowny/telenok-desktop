#!/usr/bin/env python3
"""check.py <mtproto_engine.h>: split.py tried in seconds on an engine whose every function only answers its own number."""
import pathlib
import subprocess
import sys
import tempfile

import split

HOST = r'''
#include <stdio.h>
DECLARED
int main(void) {
    int wrong = 0;
    CALLS
    printf("wrong: %d\n", wrong);
    return wrong != 0;
}
'''


def tried(*command):
    return subprocess.run([str(c) for c in command], capture_output=True, text=True)


header = pathlib.Path(sys.argv[1]).read_text()
theirs = split.functions(header)
with tempfile.TemporaryDirectory() as directory:
    work = pathlib.Path(directory).resolve()
    ffi = work / "src" / split.FFI / "macos-arm64"
    ffi.mkdir(parents=True)
    (ffi / "mtproto_engine.h").write_text(header)
    (work / "e.s").write_text(".text\n" + "".join(".globl _%s\n.p2align 2\n_%s: mov w0, #%d\nret\n" % (n, n, i + 100) for i, n in enumerate(theirs)))
    split.run("clang", "-arch", "arm64", "-mmacosx-version-min=11.0", "-c", work / "e.s", "-o", work / "e.o")
    split.run("libtool", "-static", "-o", ffi / "libengine.a", work / "e.o")
    split.link(work / "src", work / "out")

    app = work / "Telenok.app"
    (app / "Contents/Frameworks").mkdir(parents=True)
    calls = "".join('if (f%d() != %d) { wrong++; puts("%s"); }\n' % (i, i + 100, n) for i, n in enumerate(theirs))
    (work / "host.c").write_text(HOST.replace("DECLARED", "".join('extern int f%d(void) __asm__("_%s");\n' % (i, n) for i, n in enumerate(theirs))).replace("CALLS", calls))
    hosts = [app / "Contents/MacOS/Telenok", app / "Contents/PlugIns/TelegramShare.appex/Contents/MacOS/TelegramShare"]
    for host in hosts:
        host.parent.mkdir(parents=True)
        split.run("clang", "-arch", "arm64", "-mmacosx-version-min=11.0", work / "host.c", ffi / "libengine.a", "-o", host)
    split.put(work / "out", app)
    for host in hosts:
        done = tried(host)
        assert done.returncode == 0, (host.name, done.stdout[-500:], done.stderr[-500:])

    # A program written for Telegram's open header finds nothing to link to and nothing to look up.
    foreign = tried("clang", "-arch", "arm64", "-mmacosx-version-min=11.0", work / "host.c", work / "out" / split.NAME, "-o", work / "foreign")
    assert foreign.returncode != 0 and "_mt_engine_create" in foreign.stderr, foreign.stderr[-500:]
    left = [line for line in split.run("nm", "-a", work / "out" / split.NAME).splitlines() if " _mt_" in line]
    assert not left, left[:5]

    # A library made for another list of functions is refused, by put and by the program itself.
    placed = app / "Contents/Frameworks" / split.NAME
    data = placed.read_bytes()
    at = data.index(b"slots-") + 6
    placed.write_bytes(data[:at] + bytes([ord("0") if data[at] != ord("0") else ord("1")]) + data[at + 1:])
    split.run("codesign", "--force", "-s", "-", placed)
    done = tried(hosts[0])
    assert done.returncode != 0 and "does not answer" in done.stderr, (done.returncode, done.stderr[-300:])
print("one entry: %d functions reach the engine, a foreign program and another list are refused" % len(theirs))
