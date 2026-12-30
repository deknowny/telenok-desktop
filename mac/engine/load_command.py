#!/usr/bin/env python3
"""load_command.py <Telenok.app/Contents/PlugIns/TelegramShare.appex/Contents/MacOS/TelegramShare>, before signing.

"Share" runs in a sandbox that lets it open files of the program only from /Applications, so from any other folder the
loader of split.py was refused the engine and the window fell at its start. With this command the system
itself takes the library in before the sandbox is on, and the loader finds it there. A second run changes nothing.
"""
import struct
import sys
from pathlib import Path

NAME = b"@rpath/libTelenokEngine.dylib"
LOAD, RPATH, SEGMENT = 0xC, 0x8000001C, 0x19
KINDS = (0xC, 0x80000018, 0x8000001F)  # Plain, weak, given further.
SIGNATURE = 32  # Room for the signature's own command.


def commands(data):
    at = 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        kind, size = struct.unpack_from("<II", data, at)
        yield at, kind, size
        at += size


def sections(data, at):
    return [struct.unpack_from("<I", data, at + 72 + 80 * i + 48)[0] for i in range(struct.unpack_from("<I", data, at + 64)[0])]


def add(path, name=NAME):
    data = bytearray(path.read_bytes())
    if data[:4] != b"\xcf\xfa\xed\xfe":
        sys.exit("%s is not for one 64-bit processor" % path)

    def text(at, size):
        return bytes(data[at + struct.unpack_from("<I", data, at + 8)[0]:at + size]).split(b"\0")[0]

    every = list(commands(data))
    if any(kind in KINDS and text(at, size) == name for at, kind, size in every):
        print("the system loads the engine already")
        return
    if not any(kind == RPATH and text(at, size).endswith(b"/../../../../Frameworks") for at, kind, size in every):
        sys.exit("%s does not know where the program's Frameworks are" % path)
    first = min(place for at, kind, _ in every if kind == SEGMENT for place in sections(data, at) if place)
    count, whole = struct.unpack_from("<II", data, 16)
    size, end = (24 + len(name) + 1 + 7) & ~7, 32 + whole
    if end + size + SIGNATURE > first or any(data[end:end + size]):
        sys.exit("no room in the header: %d bytes, %d needed" % (first - end, size + SIGNATURE))
    data[end:end + size] = (struct.pack("<6I", LOAD, size, 24, 2, 0x10000, 0x10000) + name).ljust(size, b"\0")
    struct.pack_into("<II", data, 16, count + 1, whole + size)
    path.write_bytes(data)
    print("the system loads the engine for", path.name)


if __name__ == "__main__":
    add(Path(sys.argv[1]), *(one.encode() for one in sys.argv[2:3]))
