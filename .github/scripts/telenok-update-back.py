#!/usr/bin/env python3
"""A bad version is taken back (docs/telenok-updates.md, "To take back") on a stored build.

usage: telenok-update-back.py <app> <Updater> <any .unsigned package of the build> <Telegram/Resources/update> <work folder>

1. The bad version gets into the app as any update does.
2. The previous `current` is on the server again: the app asks for it and takes nothing.
3. The good code comes with a number above the bad one: the app's file is byte for byte the first one again.

Only for a runner of CI. Every copy says it is the version it was built with: the numbers here are only the packages'.
"""
import hashlib
import importlib.util
import lzma
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time

from cryptography.hazmat.primitives import serialization
import psutil

spec = importlib.util.spec_from_file_location("check", Path(__file__).with_name("telenok-update-check.py"))
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
WINDOWS, SUFFIX = check.WINDOWS, check.SUFFIX


def compressed(data, work):
    """As Packer does: LZMA without the mark of the end on Windows, XZ on Linux."""
    size = struct.pack("<i", len(data))
    if not WINDOWS:
        return size + lzma.compress(data, check=lzma.CHECK_CRC64, preset=1)
    plain, archive = work / "payload", work / "payload.7z"
    plain.write_bytes(data)
    archive.unlink(missing_ok=True)
    subprocess.run(["7z", "a", "-t7z", "-mx=1", "-m0=LZMA:d=64m:lc=3:lp=0:pb=2", "-mf=off", "-mhc=off",
                    str(archive), str(plain)], check=True, stdout=subprocess.DEVNULL)
    raw = archive.read_bytes()
    end = 32 + struct.unpack_from("<Q", raw, 12)[0]  # One file: its stream is all between the two headers.
    props = re.search(rb"\x23\x03\x01\x01\x05(.{5})", raw[end:], re.DOTALL)[1]
    return props + size + raw[32:end]


def package(like, version, files, keys, key_id, work):
    inner = struct.pack(">II", version, len(files))
    for name, data in files.items():
        text = name.encode("utf-16-be")
        inner += struct.pack(">I", len(text)) + text + struct.pack(">II", len(data), len(data)) + data
        if not WINDOWS:
            inner += b"\1"
    payload = compressed(inner, work)
    manifest = (keys / "manifest.min.json").read_bytes()
    signed = like[:11] + struct.pack("<QQI", version << 32, int(time.time()), len(manifest)) + manifest
    own = serialization.load_pem_private_key((keys / "own.pem").read_bytes(), None)
    proof = own.sign(signed + hashlib.sha256(payload).digest())
    root = (keys / "manifest.sig").read_bytes()
    name = key_id.encode()
    return b"".join((signed, struct.pack("<I", len(root)), root, struct.pack("<II", 1, len(name)), name,
                     struct.pack("<I", len(proof)), proof, struct.pack("<I", len(payload)), payload))


def main(app, updater, unsigned, resources, work):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    work.mkdir(parents=True)
    keys, home = work / "keys", work / "app"
    key_id = check.stand_keys(resources, keys)
    home.mkdir()
    exe = home / ("Telenok" + SUFFIX)
    good = check.with_keys(app, resources, keys)
    bad = good + check.MARK
    exe.write_bytes(good)
    shutil.copy2(updater, home / ("Updater" + SUFFIX))
    for one in home.iterdir():
        one.chmod(0o755)
    like = unsigned.read_bytes()
    if like[:4] != b"TDUP":
        sys.exit("not a package: %s" % unsigned)
    now = struct.unpack_from("<Q", like, 11)[0] >> 32
    feed = check.Feed()

    def data(name):
        folder = work / name
        (folder / "tdata").mkdir(parents=True, exist_ok=True)
        (folder / "tdata/telenok-prefix").write_text(feed.address)
        return folder

    def start(folder):
        return subprocess.Popen([str(exe.resolve()), "-workdir", str(folder.resolve())])

    def running():
        return [one for one in psutil.process_iter(["exe"])
                if one.info["exe"] and Path(one.info["exe"]).name == exe.name and home.name in Path(one.info["exe"]).parts]

    def stop():
        found = running()
        for one in found:
            one.kill()
        psutil.wait_procs(found, 30)

    def until(what, seconds, done):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                if done():
                    print("ok:", what, flush=True)
                    return
            except OSError:  # Windows: the updater is still writing the file.
                pass
            time.sleep(0.5)
        for log in sorted(work.glob("data*/log*.txt")):
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            print(log, *[line for line in lines if "pdate" in line][-40:], sep="\n")
        print("asked:", feed.asked[-10:])
        sys.exit("failed: " + what)

    def update(folder, version, code, what):
        """The way of telenok-update-check.py, to the started new app."""
        files = {"Telegram" + SUFFIX: code, "Updater" + SUFFIX: updater.read_bytes()}
        feed.package, feed.version, given = package(like, version, files, keys, key_id, work), version, feed.given
        before, waiting = check.digest(exe), folder / "tupdates" / feed.name(version)
        waiting.parent.mkdir(exist_ok=True)
        waiting.write_bytes(b"")  # The next check would come in hours, a started download is gone on with at once.
        process = start(folder)
        until(what + " is downloaded", 180, lambda: feed.given > given)
        until(what + " is taken", 180, lambda: not waiting.exists())
        time.sleep(5)
        if check.digest(exe) != before:
            sys.exit("failed: the app was changed while running")
        process.kill()
        process.wait()
        feed.version = now
        start(folder).wait(120)
        until(what + " is in the app's place", 120, lambda: check.digest(exe) == hashlib.sha256(code).hexdigest())
        until(what + " is started", 60, running)
        time.sleep(8)
        if not running():
            sys.exit("failed: %s ended" % what)
        stop()

    mine = data("data")
    update(mine, now + 1, bad, "the bad version")

    # Nobody's first start: an app asks at once only when it never has.
    feed.version, given, asked = now - 1, feed.given, len(feed.asked)
    start(data("data-new"))
    until("the previous list is asked for", 120, lambda: any("current" in one for one in feed.asked[asked:]))
    time.sleep(20)
    if feed.given != given or not running() or exe.read_bytes() != bad:
        sys.exit("failed: something was taken from the previous list")
    print("ok: nothing is taken from the previous list", flush=True)
    stop()

    update(mine, now + 2, good, "the good code with a higher number")
    print("BACK: the app is the first one, byte for byte")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
