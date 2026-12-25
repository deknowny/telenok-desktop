#!/usr/bin/env python3
"""Telegram's own app and ours on one Mac: nothing of Telegram's may change while ours starts, quits and is removed.

usage: apart.py <Telegram.app> <Telenok.app> <out dir>      only on a runner of CI; nobody signs in

What is compared: every file whose path names Telegram (contents and the time of change), Telegram's items in the
keychain (names and times, never the secrets) and who opens tg:// links. Files of ours outside our own names are
listed too: a folder both apps would use is a mistake even before anything in it changes.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

HOME = Path.home()
THEIRS = re.compile(r"keepcoder|6N38VWS5BX|telegram", re.I)
OURS = re.compile(r"telenok|TQ9W23PU82", re.I)
SKIP = re.compile(r"/Library/(Caches/(Homebrew|com\.apple)|Developer|Logs/DiagnosticReports|Biome|Metadata|Trial)|/actions-runner|/\.cache|/work/")
NOISE = set()
HANDLER = """import Foundation
import CoreServices
print((LSCopyDefaultHandlerForURLScheme("tg" as CFString)?.takeRetainedValue() as String?) ?? "nobody")
"""


def files():
    """Every file under ~/Library and the apps, by path: size, time and, for Telegram's, the contents."""
    seen = {}
    for root in (HOME / "Library", Path("/Applications/Telegram.app"), HOME / "Downloads", Path("/Users/Shared")):
        for folder, folders, names in os.walk(root, onerror=lambda one: print("not read", one, flush=True)):
            folders[:] = [one for one in folders if not SKIP.search(folder + "/" + one + "/")]
            for name in names:
                path = os.path.join(folder, name)
                try:
                    state = os.lstat(path)
                    mark = [state.st_size, state.st_mtime_ns]
                    if THEIRS.search(path) and not OURS.search(path) and os.path.isfile(path):
                        mark.append(hashlib.sha256(Path(path).read_bytes()).hexdigest())
                    seen[path] = mark
                except OSError as error:
                    seen[path] = [str(error.errno)]
    return seen


def keychain():
    """Names and times of the items; without -d the tool prints no secret."""
    text = subprocess.run(["security", "dump-keychain"], capture_output=True, text=True, check=False).stdout
    items = {}
    for one in text.split("keychain: ")[1:]:
        field = dict(re.findall(r'"(svce|acct|mdat|labl)"<\w+>=(.*)', one))
        items["%s / %s" % (field.get("svce"), field.get("acct"))] = field.get("mdat")
    return items


def state(tool):
    return {"files": files(), "keychain": keychain(),
            "tg": subprocess.run([tool], capture_output=True, text=True, check=False).stdout.strip()}


def launch(app, seconds, out, name):
    binary = next(one for one in (app / "Contents/MacOS").iterdir() if one.name in ("Telenok", "Telegram"))
    process = subprocess.Popen([str(binary), "-AppleLanguages", "(ru)"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(seconds)
    alive = process.poll() is None
    subprocess.run(["screencapture", "-x", str(out / (name + ".png"))], check=False)
    print(name, "alive" if alive else "EXITED %s" % process.poll(), flush=True)
    return process, alive


def stop(process):
    """As ⌘Q does; by force only when it does not listen."""
    subprocess.run(["osascript", "-e", 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true'
                    % process.pid, "-e", 'tell application "System Events" to keystroke "q" using command down'],
                   capture_output=True, check=False)
    for way in (None, signal.SIGTERM, signal.SIGKILL):
        if way:
            process.send_signal(way)
        try:
            process.wait(10)
            print("left by", way or "quit", flush=True)
            break
        except subprocess.TimeoutExpired:
            pass
    time.sleep(6)


def compare(what, before, after, wrong):
    """Telegram's: any change is wrong. Everything else new that has none of our names: only told."""
    for path in sorted(set(before["files"]) | set(after["files"])):
        old, new = before["files"].get(path), after["files"].get(path)
        if old == new or path in NOISE or OURS.search(path):
            continue
        change = "new" if old is None else "gone" if new is None else "changed"
        if THEIRS.search(path):
            wrong.append("%s: %s %s" % (what, change, path.replace(str(HOME), "~")))
    for item in sorted(set(before["keychain"]) | set(after["keychain"]), key=str):
        old, new = before["keychain"].get(item, "none"), after["keychain"].get(item, "none")
        if old != new and not OURS.search(item):
            wrong.append("%s: keychain item %s: %s -> %s" % (what, item, old, new))
    if before["tg"] != after["tg"]:
        wrong.append("%s: tg:// links went from %s to %s" % (what, before["tg"], after["tg"]))


def main(theirs, ours, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    tool = Path(os.environ["RUNNER_TEMP"]) / "tg-handler"
    tool.with_suffix(".swift").write_text(HANDLER)
    subprocess.run(["swiftc", "-o", str(tool), str(tool.with_suffix(".swift"))], check=True)
    wrong = []
    process, alive = launch(theirs, 40, out, "1-telegram")
    if not alive:
        sys.exit("Telegram's own app did not start: nothing to compare")
    stop(process)
    time.sleep(20)
    early = state(tool)
    time.sleep(45)
    first = state(tool)
    # What changes with neither app running is the system's own doing: told by name and left out below.
    for path in sorted(set(early["files"]) | set(first["files"])):
        if early["files"].get(path) != first["files"].get(path) and THEIRS.search(path) and not OURS.search(path):
            NOISE.add(path)
            print("changes by itself:", path.replace(str(HOME), "~"), flush=True)
    mine = [one for one in first["files"] if THEIRS.search(one) and "/Applications/" not in one]
    print("Telegram's files", len(mine), "keychain", [one for one in first["keychain"] if THEIRS.search(one)], "tg", first["tg"], flush=True)
    if not mine or first["tg"].lower() != "ru.keepcoder.telegram":
        sys.exit("Telegram left no files or does not open tg://: the check would prove nothing")

    process, alive = launch(ours, 40, out, "2-telenok")
    if not alive:
        wrong.append("ours did not stay open")
    running = state(tool)
    compare("ours is open", first, running, wrong)
    if alive:
        stop(process)
    closed = state(tool)
    compare("ours was closed", first, closed, wrong)
    own = sorted(one.replace(str(HOME), "~") for one in closed["files"] if OURS.search(one) and one not in first["files"])
    print("our files", len(own), *sorted({"/".join(one.split("/")[:4]) for one in own}), sep="\n  ", flush=True)
    if not own:
        wrong.append("ours keeps no files under its own name")

    subprocess.run(["/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister", "-u", str(ours)], check=False)
    shutil.rmtree(ours)
    # What a person or a cleaner takes away with the app: everything under our names, and nothing else.
    for folder in ("Application Support", "Caches", "Containers", "Group Containers", "HTTPStorages", "Preferences",
                   "Saved Application State", "WebKit", "Logs"):
        place = HOME / "Library" / folder
        for one in list(place.iterdir()) if place.is_dir() else ():
            if OURS.search(one.name):
                shutil.rmtree(one, ignore_errors=True) if one.is_dir() else one.unlink()
    time.sleep(5)
    compare("ours was removed", first, state(tool), wrong)

    process, alive = launch(theirs, 25, out, "3-telegram-after")
    if not alive:
        wrong.append("Telegram's own app does not start after ours")
    else:
        stop(process)
    wrong = list(dict.fromkeys(wrong))
    (out / "result.json").write_text(json.dumps({"wrong": wrong, "ours": own}, ensure_ascii=False, indent=1))
    print("WRONG %d" % len(wrong) if wrong else "APART: nothing of Telegram's changed", flush=True)
    for one in wrong[:60]:
        print("  " + one, flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*map(Path, sys.argv[1:4])))
