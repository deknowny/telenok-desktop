#!/usr/bin/env python3
"""consent-shots.py <Telenok.app> <directory>: the sheet about servers other than Telegram's in the built app.

Only for a runner of CI. Nobody signs in. Telegram's addresses are closed to the whole runner by its firewall: with them
open the QR code comes at once and the sheet has nothing to ask. TELENOK_DIRECT_ROUTE=1 says so to the app in place of
Telegram's own engine, which does not tell. Which addresses our engine goes to is not seen here.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import time

TEMP = Path(os.environ["RUNNER_TEMP"])
GROUP, KEY = "TQ9W23PU82.me.telenok.app", "telenok.otherRoutes"
TITLE = "Telegram не отвечает напрямую"
TELEGRAM = ("149.154.160.0/20", "91.108.0.0/16", "91.105.192.0/23", "185.76.151.0/24", "95.161.64.0/20",
            "2001:b28:f23c::/47", "2001:b28:f23f::/48", "2001:67c:4e8::/48", "2a0a:f280::/32")
bad = []


def run(*command):
    return subprocess.run([str(one) for one in command], capture_output=True, text=True, check=False).stdout.strip()


def expect(what, right):
    print("ok  " if right else "BAD ", what, flush=True)
    if not right:
        bad.append(what)


def find(*texts):
    return run(TEMP / "find-text", *texts).split()


def wait(text, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if find(text):
            return True
        time.sleep(1)
    return False


def click(text):
    place = find(text)
    if place:
        run("cliclick", "c:%s,%s" % tuple(place))
    time.sleep(3)
    return bool(place)


def telegram(opened):
    """Telegram's addresses answer with a refusal, or as before."""
    rules = "" if opened else "block return out quick to { %s }\n" % ", ".join(TELEGRAM)
    subprocess.run(["sudo", "pfctl", "-q", "-f", "-"], input=rules, text=True, check=True)
    subprocess.run(["sudo", "pfctl", "-q", "-E"], check=False, capture_output=True)
    if not opened:
        subprocess.run(["sudo", "pfctl", "-q", "-k", "0.0.0.0/0", "-k", "149.154.160.0/20"], check=False, capture_output=True)
    answered = subprocess.run(["nc", "-z", "-G", "4", "149.154.167.51", "443"], check=False, capture_output=True).returncode == 0
    expect("Telegram is %s to the runner" % ("open" if opened else "closed"), answered == opened)


def where_kept():
    """The file of the group's settings: the group's folder, or the usual place for an app without the right to it."""
    folder = Path.home() / "Library/Group Containers" / GROUP / "Library/Preferences" / GROUP
    return folder if run("defaults", "read", folder, KEY) else GROUP


def answer():
    """The kept answer: 1, 0 or None."""
    told = run("defaults", "read", where_kept(), KEY)
    return int(told) if told in ("0", "1") else None


def main(app, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "consent-app.log").open("w")
    process = None

    def stop():
        if process:
            process.terminate()
            try:
                process.wait(8)
            except subprocess.TimeoutExpired:
                process.kill()

    def start(route="1"):
        nonlocal process
        stop()
        process = subprocess.Popen([str(app / "Contents/MacOS/Telenok"), "-AppleLanguages", "(ru)", "-AppleLocale", "ru_RU"],
                                   stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "TELENOK_DIRECT_ROUTE": route})
        time.sleep(8)
        front()

    def front():
        run("osascript", "-e", 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true'
            % process.pid)

    def shot(name):
        run("screencapture", "-x", out / ("consent-%s.png" % name))

    def dark(on):
        run("osascript", "-e", 'tell application "System Events" to tell appearance preferences to set dark mode to %s'
            % ("true" if on else "false"))
        time.sleep(4)

    def link(when):
        """Opens the explanation by the link in the text; tells what helped."""
        whole = find("официальная технология Telegram.")
        if not whole:
            print("link not seen", when, flush=True)
            return False
        x, y = map(int, whole)
        run("cliclick", "m:%d,%d" % (x - 60, y), "w:900")
        run("screencapture", "-x", "-C", out / ("consent-link-%s.png" % when.replace(" ", "-")))
        for dx, dy in ((-60, 0), (-100, 0), (0, 0), (-60, -5), (-60, 5)):
            run("cliclick", "m:%d,%d" % (x + dx, y + dy), "w:200", "c:.")
            if wait("Как это работает", 4):
                print("link opened", when, dx, dy, flush=True)
                return True
        told = run("osascript", "-e", 'tell application "System Events" to tell (first process whose unix id is %d) to get '
                   '{role, description, name, position, size} of entire contents of window 1' % process.pid)
        print("link did not open", when, told[:3000], flush=True)
        return False

    start("3")
    expect("no sheet while Telegram answers", not wait(TITLE, 12))
    expect("a first start keeps a no", answer() == 0)
    shot("0-answers")

    telegram(False)
    start()
    expect("the sheet comes by itself", wait(TITLE, 25))
    shot("1-question")
    opened = link("before the dark look")
    if opened:
        shot("3-explanation")
        expect("the explanation closes", click("Понятно") and wait(TITLE, 6))
    dark(True)
    shot("2-question-dark")
    dark(False)
    again = link("after the dark look")
    expect("the explanation opens after a change of the look", again)
    opened = opened or again
    expect("the explanation opens", opened)
    if again:
        expect("the explanation closes again", click("Понятно") and wait(TITLE, 6))
    expect("no answer is kept yet", answer() == 0)
    run("cliclick", "kp:esc")
    time.sleep(3)
    expect("the sheet closes without an answer", not find(TITLE))
    expect("closing is not a yes", answer() == 0)
    shot("4-closed")

    start()
    expect("asked again after a restart", wait(TITLE, 25))
    expect("the button is there", click("Усилить шифрование"))
    shot("5-agreed")
    expect("a yes is kept", answer() == 1)
    expect("the sheet looks for a connection", wait(TITLE, 5))
    shot("5-looking")
    late = wait("Пока не получается, пробуем дальше", 20)
    shot("5-still-trying")
    expect("it says that it goes on trying", late)
    time.sleep(3)
    expect("the sheet is gone", not find(TITLE))
    shot("6-after")

    start()
    expect("a yes outlives a restart", answer() == 1 and not wait(TITLE, 15))
    shot("7-restarted")

    # Telegram answers again while the sheet asks: the QR code comes and the sheet goes by itself.
    run("defaults", "write", where_kept(), KEY, "-bool", "false")
    start()
    expect("a no in the settings asks again", wait(TITLE, 25))
    telegram(True)
    end = time.monotonic() + 60
    while find(TITLE) and time.monotonic() < end:
        time.sleep(1)
    expect("the sheet goes when the code comes", not find(TITLE))
    shot("8-telegram-is-back")
    expect("alive at the end", process.poll() is None)
    stop()
    for one in (Path.home() / "Library/Logs/DiagnosticReports").glob("Telenok*.ips"):
        frames = re.findall(r'"symbol":"([^"]+)"', one.read_text(errors="replace"))[:20]
        expect("no crash: %s %s" % (one.name, frames), False)
    print("%d wrong" % len(bad), flush=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
