#!/usr/bin/env python3
"""With the straight way to Telegram closed, does the app connect by itself: closed.py <Telenok.app> <directory>, on a runner of CI only.

The code to sign in with is made by Telegram's server, so a code on the screen means the app has reached it. Nobody signs in.
  open     nothing is closed: the code must come, or the check itself sees nothing
  shut     the straight way is closed and no other is allowed: no code may come, or closing closes nothing
  closed   the straight way is closed, everything else as people have it: the code must come
  again    the same after a new start, with what the first one has kept
Before the first three the Mac is as if it never had the app. Where the app connects to is never printed: only how many
of its connections are to Telegram's own addresses.
"""
import ipaddress
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stand"))
import run as stand  # noqa: E402

TELEGRAM = [ipaddress.ip_network(one) for one in (
    "91.105.192.0/23", "91.108.4.0/22", "91.108.8.0/21", "91.108.16.0/21", "91.108.56.0/22", "95.161.64.0/20",
    "149.154.160.0/20", "185.76.151.0/24", "2001:67c:4e8::/48", "2001:b28:f23c::/46", "2a0a:f280::/32")]
TOOL = Path(os.environ.get("RUNNER_TEMP", "/nonexistent")) / "find-qr"


def fresh(name):
    stand.fresh_mac("closed-" + name)
    subprocess.run(["defaults", "delete", "me.telenok.app"], capture_output=True, check=False)
    away = Path(os.environ["RUNNER_TEMP"]) / ("away-" + name)
    for folder in ("Application Support", "Caches", "Containers", "HTTPStorages", "Preferences", "Saved Application State"):
        place = Path.home() / "Library" / folder
        for one in list(place.iterdir()) if place.is_dir() else ():
            if re.search("telenok", one.name, re.I):
                (away / folder).mkdir(parents=True, exist_ok=True)
                shutil.move(str(one), str(away / folder / one.name))


def connections(pid):
    text = subprocess.run(["lsof", "-n", "-P", "-a", "-iTCP", "-sTCP:ESTABLISHED", "-p", str(pid)], capture_output=True, text=True, check=False).stdout
    ends = [ipaddress.ip_address(one) for one in re.findall(r"->\[?([0-9a-fA-F:.]+?)\]?:\d+ ", text)]
    return sum(any(one in net for net in TELEGRAM if net.version == one.version) for one in ends), len(ends)


def look(app, out, name, extra, limit):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("TELENOK_")}
    began = time.monotonic()
    process = subprocess.Popen([str(app / "Contents/MacOS/Telenok"), "-AppleLanguages", "(ru)", "-AppleLocale", "ru_RU"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**environment, **extra})
    took, straight, front = None, 0, False
    while time.monotonic() < began + limit and process.poll() is None:
        if not front and time.monotonic() > began + 4:
            stand.script('tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % process.pid)
            front = True
        straight = max(straight, connections(process.pid)[0])
        if subprocess.run([str(TOOL)], check=False).returncode == 0:
            took = time.monotonic() - began
            break
        time.sleep(1)
    straight = max(straight, connections(process.pid)[0])
    every = connections(process.pid)[1]
    fell = process.poll()
    subprocess.run(["screencapture", "-x", str(out / (name + ".png"))], check=False)
    print(name, "code in %.0f s" % took if took else "NO CODE in %d s" % limit, "| to Telegram's addresses", straight, "of", every,
          "" if fell is None else "| FELL %s" % fell, flush=True)
    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
    time.sleep(3)
    return took, straight, fell


def main(app, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    wrong = []
    for name, extra, limit, wanted in (("open", {}, 90, True), ("shut", {"TELENOK_BLOCK": "2", "TELENOK_ROUTES": "telegram"}, 60, False),
                                       ("closed", {"TELENOK_BLOCK": "2"}, 120, True), ("again", {"TELENOK_BLOCK": "2"}, 120, True)):
        if name != "again":
            fresh(name)
        took, straight, fell = look(app, out, name, extra, limit)
        if bool(took) != wanted:
            wrong.append("%s: %s" % (name, "no code" if wanted else "a code came with every way closed"))
        if name != "open" and straight:
            wrong.append("%s: %d connections to Telegram's own addresses, though they are closed" % (name, straight))
        if fell is not None:
            wrong.append("%s: the app fell" % name)
    stand.crashes(out)
    print("WRONG" if wrong else "ALL RIGHT", wrong, flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2])))
