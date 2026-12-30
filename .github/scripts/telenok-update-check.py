#!/usr/bin/env python3
"""The whole way of an update in a fresh build: found, downloaded, checked, put in the place of the app, started.

usage: telenok-update-check.py <app> <Updater> <Packer> <Telegram/Resources/update> <work folder>

Only for a runner of CI, where the build is. The app's copy gets the stand's keys in the place of Telenok's, which
are not on GitHub, and the stand's address of updates. A package with one byte changed comes first and must be
refused, then the right one. Nobody signs in.
"""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import psutil

WINDOWS = os.name == "nt"
KEY = {"win64": "win64", "linux": "linux"}["win64" if WINDOWS else "linux"]
SUFFIX = ".exe" if WINDOWS else ""
MARK = b"telenok-update-check"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{AE7958A1-F883-4B41-8C34-35B08DEF37FE}_is1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stand_keys(resources, folder):
    """Files of the same length as Telenok's: they are changed inside the app."""
    folder.mkdir()
    root, own = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    pem = root.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    manifest = json.loads((resources / "manifest.min.json").read_text())
    raw = own.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    manifest["keys"][0]["x"] = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    text = json.dumps(manifest, separators=(",", ":")).encode()
    if b"\r\n" in (resources / "root-public.pem").read_bytes():
        pem = pem.replace(b"\n", b"\r\n")
    (folder / "root-public.pem").write_bytes(pem)
    (folder / "manifest.min.json").write_bytes(text)
    (folder / "manifest.sig").write_bytes(root.sign(text))
    (folder / "own.pem").write_bytes(own.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return manifest["keys"][0]["id"]


def with_keys(app, resources, keys):
    data = app.read_bytes()
    for name in ("root-public.pem", "manifest.min.json", "manifest.sig"):
        old, new = (resources / name).read_bytes(), (keys / name).read_bytes()
        if len(old) != len(new) or old not in data:
            sys.exit("no place for the stand's %s in the app" % name)
        data = data.replace(old, new)
    return data


class Feed:
    def __init__(self):
        self.version, self.package, self.asked, self.given = 0, b"", [], 0
        feed = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                feed.asked.append(self.path)
                if re.fullmatch(r"/current\d{0,2}", self.path):  # As the server does.
                    return self.give(200, json.dumps({KEY: {"stable": {
                        "released": str(feed.version), "link": "/" + feed.name("{version}")}}}).encode())
                if self.path != "/" + feed.name(feed.version):
                    return self.give(404, b"")
                start = int((re.match(r"bytes=(\d+)-", self.headers.get("Range", "")) or [0, 0])[1])
                size = len(feed.package)
                if start >= size:
                    return self.give(416, b"")
                self.give(206, feed.package[start:], "bytes %d-%d/%d" % (start, size - 1, size))
                feed.given += 1

            def give(self, status, body, part=None):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                if part:
                    self.send_header("Content-Range", part)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = "http://127.0.0.1:%d" % self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @staticmethod
    def name(version):
        return "td-update-%s-x64-%s" % ("win" if WINDOWS else "linux", version)


def main(app, updater, packer, resources, work):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    work.mkdir(parents=True)
    keys, package, home, data = work / "keys", work / "package", work / "app", work / "data"
    key_id = stand_keys(resources, keys)
    for one in (package, home, data / "tdata"):
        one.mkdir(parents=True)
    exe = home / ("Telenok" + SUFFIX)
    exe.write_bytes(with_keys(app, resources, keys))
    fresh = package / ("Telegram" + SUFFIX)  # The updater gives it the name of the running app.
    fresh.write_bytes(exe.read_bytes() + MARK)
    shutil.copy2(updater, home / ("Updater" + SUFFIX))
    shutil.copy2(updater, package / ("Updater" + SUFFIX))
    for one in (exe, fresh):
        one.chmod(0o755)
    old, new = digest(exe), digest(fresh)

    # The app itself still says it is the old version, so the next number is one more than its own.
    text = (resources.parents[1] / "SourceFiles/core/version.h").read_text(encoding="utf-8")
    now = int(re.search(r"TelenokVersion = (\d+)", text)[1])
    version = now + 1
    subprocess.run([str(packer.resolve()), "-path", str(fresh.resolve()),
                    "-path", str((package / ("Updater" + SUFFIX)).resolve()),
                    "-target", "win64", "-version", str(version), "-channel", "stable", "-keys-loc", str(keys.resolve()),
                    "-local-key", str((keys / "own.pem").resolve()), "-local-key-id", key_id],
                   cwd=work, check=True, timeout=900)
    right = (work / Feed.name(version)).read_bytes()
    print("package: %d bytes" % len(right), flush=True)

    feed = Feed()
    (data / "tdata/telenok-prefix").write_text(feed.address)
    if WINDOWS:  # As the installer leaves it.
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(home.resolve()) + "\\")
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "old")

    def start():
        return subprocess.Popen([str(exe.resolve()), "-workdir", str(data.resolve())])

    def logs():
        return "\n".join(one.read_text(encoding="utf-8", errors="replace") for one in sorted(data.glob("log*.txt")))

    def running():
        found = []
        for one in psutil.process_iter(["exe"]):
            if one.info["exe"] and Path(one.info["exe"]).name == exe.name and home.name in Path(one.info["exe"]).parts:
                found.append(one)
        return found

    def until(what, seconds, check):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                done = check()
            except OSError:  # Windows: the updater is still writing the file.
                done = False
            if done:
                print("ok:", what, flush=True)
                return
            time.sleep(0.5)
        print("\n".join(line for line in logs().splitlines() if "pdate" in line)[-6000:])
        for one in data.rglob("*"):
            if "tupdates" in one.parts or "DebugLogs" in one.parts:
                print(one)
        print("asked:", feed.asked[-10:])
        sys.exit("failed: " + what)

    # One byte of the app inside the package is not the signed one.
    feed.version = version
    feed.package = right[:-1000] + bytes([right[-1000] ^ 1]) + right[-999:]
    process = start()
    until("the changed package is refused", 180, lambda: "v2 update rejected" in logs())
    time.sleep(3)
    process.kill()
    process.wait()
    if digest(exe) != old:
        sys.exit("failed: the changed package got into the app")

    # The next check would come in hours, a started download is gone on with at once.
    feed.package, given = right, feed.given
    folder = data / "tupdates"
    folder.mkdir(exist_ok=True)
    (folder / Feed.name(version)).write_bytes(b"")
    process = start()
    until("the right package is downloaded", 180, lambda: feed.given > given)
    until("the right package is taken", 180, lambda: not (folder / Feed.name(version)).exists())
    time.sleep(5)
    if digest(exe) != old:
        sys.exit("failed: the app was changed while running")
    process.kill()
    process.wait()

    feed.version = now
    start().wait(120)
    until("the new app is in the old one's place", 120, lambda: digest(exe) == new)
    until("the new app is started", 60, running)
    time.sleep(8)
    if not running():
        sys.exit("failed: the new app ended")
    if WINDOWS:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
            shown = winreg.QueryValueEx(key, "DisplayVersion")[0]
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL)
        expected = "%d.%d.%d" % (version // 1000000, version // 1000 % 1000, version % 1000)
        if shown != expected:
            sys.exit("failed: Windows shows the version %s, not %s" % (shown, expected))
        print("ok: Windows shows", shown)
    for one in running():
        one.kill()
    print("asked:", sorted(set(feed.asked)))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
