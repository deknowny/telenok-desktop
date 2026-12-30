#!/usr/bin/env python3
"""consent-mute.py <Telenok.app> <api.tl> <mtproto_dh_utils.cpp> <directory>: the sheet closes on Telegram's answer only.

Only for a runner of CI. The stand's server stands in for Telegram and lets the first packet of every connection through;
the rest is held, as in some networks. The app is "connected" by then. Nobody signs in.

silent  held to the end: the sheet stays for its 15 seconds and says that it goes on trying
opens   what was held goes on in 4 seconds: the sheet closes by itself before that
Upstream's own engine is in this build, and it says "connected" only with a key. So a sheet that closes too early is not
found here; that its own question is asked, and answered late, is. Ours is tried elsewhere.
"""
import asyncio
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent / "stand"))
import run as stand  # noqa: E402
from telenok_stand_server import Late  # noqa: E402

TITLE, YES, TRYING = "Telegram не отвечает напрямую", "Усилить шифрование", "Пока не получается, пробуем дальше"
GROUP, KEY = "TQ9W23PU82.me.telenok.app", "telenok.otherRoutes"
bad = []


def expect(what, right):
    print("ok  " if right else "BAD ", what, flush=True)
    if not right:
        bad.append(what)


class Mute(stand.Telegram):
    """`muted`: what comes after a connection's first packet waits, as TCP keeps sending it until the way opens."""
    muted, firsts, asked = True, 0, 0

    def __init__(self, *more, **named):
        super().__init__(*more, **named)
        self.held = []

    def packet(self, data, put, state):
        if self.muted and state.get("first"):
            self.held.append((data, put, state))
            return
        if not state.get("first"):
            state["first"] = True
            self.firsts += 1
        super().packet(data, put, state)

    def open(self):
        self.muted, held, self.held = False, self.held, []
        for data, put, state in held:
            try:
                self.packet(data, put, state)
            except Exception as error:  # Its connection is gone.
                print("held packet:", repr(error), flush=True)

    def on_help_getNearestDc(self, session, query):
        self.asked += 1
        return super().on_help_getNearestDc(session, query)

    def on_auth_exportLoginToken(self, session, query):
        """The code would close the sheet too: only the answer to its own question is looked at here."""
        raise Late(3600, super().on_auth_exportLoginToken(session, query))


async def seen(*texts):
    return await asyncio.to_thread(stand.find, *texts)


async def main(app, scheme, prime, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    text = prime.read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log = (out / "mute-server.log").open("w")
    telegram = Mute(scheme.read_text(encoding="utf-8"), prime, lambda: [], lambda line: print(line, file=log, flush=True), russian={})
    for one in stand.ADDRESSES:
        subprocess.run(["sudo", "ifconfig", "lo0", "alias", one, "255.255.255.255"], check=True)
    server = await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    stand.fresh_mac("mute")
    target = Path(os.environ["RUNNER_TEMP"]) / "mute" / app.name
    target.parent.mkdir(parents=True)
    stand.with_key(app, telegram.pem, target)
    app_log = (out / "mute-app.log").open("w")

    def shot(name):
        subprocess.run(["screencapture", "-x", str(out / ("mute-%s.png" % name))], check=False)

    async def turn(name, opens):
        telegram.muted, telegram.firsts, telegram.asked, telegram.held = True, 0, 0, []
        folder = Path.home() / "Library/Group Containers" / GROUP / "Library/Preferences" / GROUP
        for place in (str(folder), GROUP):
            subprocess.run(["defaults", "write", place, KEY, "-bool", "false"], check=False, capture_output=True)
        process = subprocess.Popen([str(target / "Contents/MacOS/Telenok"), "-AppleLanguages", "(ru)", "-AppleLocale", "ru_RU"],
                                   stdout=app_log, stderr=subprocess.STDOUT, env={**os.environ, "TELENOK_DIRECT_ROUTE": "1"})
        try:
            await asyncio.sleep(8)
            stand.script('tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % process.pid)
            end = time.monotonic() + 30
            while not await seen(TITLE) and time.monotonic() < end:
                await asyncio.sleep(1)
            expect(name + ": the sheet is there", bool(await seen(TITLE)))
            shot(name + "-1-asks")
            expect(name + ": the first packets came through", telegram.firsts > 0)
            place = await seen(YES)
            subprocess.run(["cliclick", "c:%s,%s" % tuple(place[:2])] if place else ["true"], check=False)
            began, last, trying, opened = time.monotonic(), 0.0, None, None
            while time.monotonic() - began < 24:
                now = time.monotonic() - began
                if opens and opened is None and now >= 4:
                    telegram.open()
                    opened = now
                if await seen(TITLE):
                    last = time.monotonic() - began
                elif trying is None and await seen(TRYING):
                    trying = time.monotonic() - began
                    shot(name + "-3-trying")
                if last == 0.0 or 5 < now < 7:
                    shot(name + "-2-waits")
                await asyncio.sleep(0.3)
            shot(name + "-4-after")
            print(name, "last seen %.1f s, trying %s, opened %s, first packets %d, held %d, asked %d" % (
                last, trying and round(trying, 1), opened and round(opened, 1), telegram.firsts, len(telegram.held), telegram.asked), flush=True)
            if opens:
                expect(name + ": the sheet waits for the answer", last > 2.5)
                expect(name + ": it closes by itself once Telegram answers", last < 13 and trying is None)
                expect(name + ": Telegram was asked", telegram.asked > 0)
            else:
                expect(name + ": the sheet does not close before its time", last > 12)
                expect(name + ": it says that it goes on trying", trying is not None)
            expect(name + ": alive", process.poll() is None)
        finally:
            process.kill()
            await asyncio.sleep(2)

    try:
        await turn("silent", False)
        await turn("opens", True)
    finally:
        stand.crashes(out)
        server.close()
    print("%d wrong" % len(bad), flush=True)
    return bool(bad)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(*map(Path, sys.argv[1:5]))))
