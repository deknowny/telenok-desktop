#!/usr/bin/env python3
"""Telegram's own app and ours on one Mac: nothing of Telegram's may change while ours starts, quits and is removed.

usage: apart.py <Telegram.app> <Telenok.app> <api.tl> <mtproto_dh_utils.cpp> <ru.strings> <out dir>      only on a runner of CI

Both enter an invented account on the stand's server (mac/stand), which stands in for Telegram on the runner itself: it
is at the entrance that the database and the keys are written. Nobody's own account is used. Ours is then started again,
put out of its account by the server, and removed; Telegram's must still be in its own.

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
import asyncio
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stand"))
import run as stand  # noqa: E402
import telenok_stand_server  # noqa: E402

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
            if change == "new" and path.endswith(".metadata.plist"):  # The system's own mark? Its contents tell.
                print("new", path, subprocess.run(["plutil", "-p", path], capture_output=True, text=True, check=False).stdout[:1500], flush=True)
            wrong.append("%s: %s %s" % (what, change, path.replace(str(HOME), "~")))
    for item in sorted(set(before["keychain"]) | set(after["keychain"]), key=str):
        old, new = before["keychain"].get(item, "none"), after["keychain"].get(item, "none")
        if old != new and not OURS.search(item):
            wrong.append("%s: keychain item %s: %s -> %s" % (what, item, old, new))
    if before["tg"] != after["tg"]:
        wrong.append("%s: tg:// links went from %s to %s" % (what, before["tg"], after["tg"]))


SCROLL = """import CoreGraphics
let far = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: -3000, wheel2: 0, wheel3: 0)
far?.post(tap: .cghidEventTap)
"""


def compiled(name, text):
    tool = Path(os.environ["RUNNER_TEMP"]) / name
    tool.with_suffix(".swift").write_text(text)
    subprocess.run(["swiftc", "-o", str(tool), str(tool.with_suffix(".swift"))], check=True)
    return tool


class Revoked(telenok_stand_server.RpcError):
    code = 401


class Server(stand.Telegram):
    """Who asked last and when; a revoked person is sent out of the account, as when a session is ended elsewhere."""

    def me(self, session):
        person = super().me(session)
        self.seen[person] = time.time()
        if person in self.revoked:
            raise Revoked("SESSION_REVOKED")
        return person

    def run(self):
        async def serve():
            server = await asyncio.start_server(self.serve, "0.0.0.0", 443)
            self.ready.set()
            await server.serve_forever()
        asyncio.run(serve())


def stand_server(scheme, prime, russian, out):
    text = prime.read_text(encoding="utf-8")
    number = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log = (out / "server.log").open("w")
    server = Server(scheme.read_text(encoding="utf-8"), number, lambda: [], lambda line: print(line, file=log, flush=True),
                    russian=stand.strings(russian))
    server.seen, server.revoked, server.ready = {}, set(), threading.Event()
    for one in stand.ADDRESSES:
        subprocess.run(["sudo", "ifconfig", "lo0", "alias", one, "255.255.255.255"], check=True)
    threading.Thread(target=server.run, daemon=True).start()
    if not server.ready.wait(20):
        sys.exit("the stand's server did not start")
    return server


def enter(app, server, out, name):
    """Starts the app and waits until the server lets it in; the chats then have time to be written."""
    before = sum(one["event"] == "entered" for one in server.events)
    process, alive = launch(app, 5, out, name + "-start")
    end = time.monotonic() + 90
    while alive and time.monotonic() < end and process.poll() is None:
        if sum(one["event"] == "entered" for one in server.events) > before:
            time.sleep(30)
            subprocess.run(["screencapture", "-x", str(out / (name + "-entered.png"))], check=False)
            print(name, "entered", flush=True)
            return process, True
        time.sleep(1)
    subprocess.run(["screencapture", "-x", str(out / (name + "-not-entered.png"))], check=False)
    if process.poll() is not None:
        print(name, "FELL", process.returncode, "let in by the server:",
              sum(one["event"] == "entered" for one in server.events) > before, flush=True)
        stand.crashes(out, 30)
        return process, False
    opened = subprocess.run(["lsof", "-n", "-P", "-a", "-i", "-p", str(process.pid)], capture_output=True, text=True, check=False).stdout
    print(name, "NOT ENTERED", opened[-1500:], flush=True)
    return process, False


def button_out(app, server, out, scroll):
    """Out of the account as a person goes: Settings, Edit, Log Out, Log Out, and yes. True when the server was told."""
    process, alive = launch(app, 15, out, "4-telenok-before-out")
    left = lambda: any(one["event"] == "left" for one in server.events)
    front = 'tell application "System Events" to tell (first process whose unix id is %d) to ' % process.pid
    for one in ("set frontmost to true", "set position of window 1 to {120, 30}", "set size of window 1 to {780, 700}"):
        stand.script(front + one)
    time.sleep(3)
    stand.click("OK", "ОК")  # The offer of a language.
    time.sleep(4)
    for _ in range(3):  # The first start shows a tip over everything, with a cross in the corner.
        if not stand.find("Appearance", *stand.TIPS):
            break
        subprocess.run(["cliclick", "c:868,62"], check=False)
        time.sleep(2)
    # The last tab of the list, Settings: a picture, no text. The runner's screen is 1024 by 768.
    subprocess.run(["cliclick", "c:366,682"], check=False)
    time.sleep(4)
    subprocess.run(["screencapture", "-x", str(out / "4-telenok-out-0.png")], check=False)
    words = ("Log Out", "Выйти", "Выход")
    # Edit stands over the settings; the menu bar has the same word, so by its place and not by the text.
    subprocess.run(["cliclick", "c:391,63"], check=False)
    time.sleep(4)
    subprocess.run(["screencapture", "-x", str(out / "4-telenok-out-edit.png")], check=False)
    for step, texts in enumerate((words, words, ("OK", "ОК", *words), ("OK", "ОК")), 1):
        if left():
            break
        for place in (None, "m:270,400", "m:650,400"):  # The row is the last one of a long list.
            if place:
                subprocess.run(["cliclick", place], check=False)
                subprocess.run([str(scroll)], check=False)
                time.sleep(2)
            if stand.click(*texts):
                break
        time.sleep(4)
        subprocess.run(["screencapture", "-x", str(out / ("4-telenok-out-%d.png" % step))], check=False)
    time.sleep(12)
    subprocess.run(["screencapture", "-x", str(out / "4-telenok-out.png")], check=False)
    print("left by the button", left(), flush=True)
    stop(process)
    return left()


def main(theirs_from, ours_from, scheme, prime, russian, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    tool = compiled("tg-handler", HANDLER)
    scroll = compiled("scroll-down", SCROLL)
    subprocess.run("defaults write com.apple.dock autohide -bool true; killall Dock", shell=True, check=False)
    server = stand_server(scheme, prime, russian, out)
    stand.fresh_mac("apart")
    theirs, ours = Path("/Applications/Telegram.app"), Path("/Applications/Telenok.app")
    stand.with_key(theirs_from, server.pem, theirs)
    wrong = []
    him, her = server.people

    process, entered = enter(theirs, server, out, "1-telegram")
    if not entered:
        sys.exit("Telegram's own app did not enter: the check would prove nothing")
    stop(process)
    time.sleep(20)
    early = state(tool)
    # A folder of nobody's comes and goes beside Telegram's, as ours will: what the system does then is not ours.
    stranger = HOME / "Library/Group Containers/ABCDE12345.invalid.stranger"
    stranger.mkdir(parents=True)
    (stranger / "one").write_text("one")
    time.sleep(3)
    shutil.rmtree(stranger)
    # The system's mark in Telegram's folder came some five minutes after Telegram was closed, in every run while ours was
    # going out of its account. Whether it comes by itself is seen only without ours: the same time with nobody's app open.
    mark = HOME / "Library/Group Containers/6N38VWS5BX.ru.keepcoder.Telegram/.com.apple.containermanagerd.metadata.plist"
    began = time.monotonic()
    while time.monotonic() < began + 420 and not mark.exists():
        time.sleep(5)
    print("the system's mark without ours:", "came after %d s" % (time.monotonic() - began) if mark.exists() else "did not come in 420 s", flush=True)
    time.sleep(20)
    first = state(tool)
    # What changes with neither app running is the system's own doing: told by name and left out below.
    for path in sorted(set(early["files"]) | set(first["files"])):
        if early["files"].get(path) != first["files"].get(path) and THEIRS.search(path) and not OURS.search(path):
            NOISE.add(path)
            print("changes by itself:", path.replace(str(HOME), "~"), flush=True)
    mine = [one for one in first["files"] if THEIRS.search(one) and "/Applications/" not in one]
    keys = [one for one in first["keychain"] if THEIRS.search(one)]
    print("Telegram's files", len(mine), "keychain", keys, "tg", first["tg"], flush=True)
    if not mine or not keys or first["tg"].lower() != "ru.keepcoder.telegram":
        sys.exit("Telegram left no files or keys, or does not open tg://: the check would prove nothing")

    stand.with_key(ours_from, server.pem, ours)
    compare("ours was put beside", first, state(tool), wrong)
    process, entered = enter(ours, server, out, "2-telenok")
    if not entered:
        wrong.append("ours did not enter: its database and keys were not written, the check is not whole")
    compare("ours is open", first, state(tool), wrong)
    stop(process)
    compare("ours was closed", first, state(tool), wrong)
    if entered:
        process, alive = launch(ours, 25, out, "3-telenok-again")
        stop(process)
        compare("ours was started again", first, state(tool), wrong)
        if button_out(ours, server, out, scroll):
            compare("ours left its account by the button", first, state(tool), wrong)
            server.waiting.append(her)
            process, entered = enter(ours, server, out, "4-telenok-back")
            if not entered:
                wrong.append("ours did not enter again after the button")
            stop(process)
            compare("ours entered again", first, state(tool), wrong)
        else:
            wrong.append("the button did not lead out of the account: that way out is not checked")
        server.revoked.add(her)
        process, alive = launch(ours, 40, out, "4-telenok-signed-out")
        stop(process)
        if not alive:
            wrong.append("ours did not stay open when signed out")
        compare("ours left its account", first, state(tool), wrong)
    closed = state(tool)
    own = sorted(one.replace(str(HOME), "~") for one in closed["files"] if OURS.search(one) and one not in first["files"])
    print("our files", len(own), *sorted({"/".join(one.split("/")[:4]) for one in own}), sep="\n  ", flush=True)
    print("our keychain items", [one for one in closed["keychain"] if OURS.search(one)], flush=True)
    if not any("/Library/" in one for one in own):
        wrong.append("ours keeps no files under its own name")

    subprocess.run(["/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister",
                    "-u", str(ours)], check=False)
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

    server.seen.pop(him, None)
    process, alive = launch(theirs, 30, out, "5-telegram-after")
    if not alive or him not in server.seen:
        wrong.append("Telegram's own app is no longer in its account after ours")
    # Both at once: neither closes the other.
    stand.with_key(ours_from, server.pem, ours)
    other, stays = launch(ours, 25, out, "6-both")
    if not stays or process.poll() is not None:
        wrong.append("the two do not stay open together")
    other.kill()
    process.kill()
    # Ours alone on a Mac: it opens tg://, and once removed it must not be left as the one who does.
    register = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
    for one in (theirs, theirs_from, ours_from):
        subprocess.run([register, "-u", str(one)], check=False)
    shutil.rmtree(theirs)
    process, _ = launch(ours, 20, out, "7-alone")
    alone = subprocess.run([tool], capture_output=True, text=True, check=False).stdout.strip()
    stop(process)
    subprocess.run([register, "-u", str(ours)], check=False)
    shutil.rmtree(ours)
    time.sleep(5)
    after = subprocess.run([tool], capture_output=True, text=True, check=False).stdout.strip()
    print("ours alone: tg", alone, "and once removed", after, flush=True)
    if not OURS.search(alone):
        wrong.append("ours alone does not open tg:// links")
    if OURS.search(after):
        wrong.append("ours is removed and is still the one who opens tg:// links")
    if stand.crashes(out):
        wrong.append("ours fell")
    wrong = list(dict.fromkeys(wrong))
    (out / "result.json").write_text(json.dumps({"wrong": wrong, "ours": own}, ensure_ascii=False, indent=1))
    print("WRONG %d" % len(wrong) if wrong else "APART: nothing of Telegram's changed", flush=True)
    for one in wrong[:80]:
        print("  " + one, flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    sys.exit(main(*map(Path, sys.argv[1:7])))
