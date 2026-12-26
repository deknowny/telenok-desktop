#!/usr/bin/env python3
"""consent-shots.py <Telenok.app> <directory>: the sheet about servers other than Telegram's in the built app.

Only for a runner of CI. Nobody signs in. TELENOK_DIRECT_ROUTE=1 tells the app that Telegram refused, the network
itself is whole: so this shows the sheet and that the answer is kept, not which addresses the engine goes to.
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


def answer():
    """The kept answer: 1, 0 or None, wherever the system keeps the group's settings."""
    for where in (Path.home() / "Library/Group Containers" / GROUP / "Library/Preferences" / GROUP, GROUP):
        told = run("defaults", "read", where, KEY)
        if told in ("0", "1"):
            return int(told)
    return None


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

    start("3")
    expect("no sheet while Telegram answers", not wait(TITLE, 12))
    expect("a first start keeps a no", answer() == 0)
    shot("0-answers")

    start()
    expect("the sheet comes by itself", wait(TITLE, 25))
    shot("1-question")
    dark(True)
    shot("2-question-dark")
    dark(False)
    place = find("официальная технология Telegram.")
    if place:  # The link is the first two words of the line.
        run("cliclick", "c:%d,%d" % (int(place[0]) - 40, int(place[1])))
    expect("the explanation opens", wait("Как это работает", 6))
    shot("3-explanation")
    expect("the explanation closes", click("Понятно") and wait(TITLE, 6))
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
    time.sleep(16)
    expect("the sheet is gone", not find(TITLE))
    shot("6-after")

    start()
    expect("a yes outlives a restart", answer() == 1 and not wait(TITLE, 15))
    shot("7-restarted")
    expect("alive at the end", process.poll() is None)
    stop()
    for one in (Path.home() / "Library/Logs/DiagnosticReports").glob("Telenok*.ips"):
        frames = re.findall(r'"symbol":"([^"]+)"', one.read_text(errors="replace"))[:20]
        expect("no crash: %s %s" % (one.name, frames), False)
    print("%d wrong" % len(bad), flush=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
