#!/usr/bin/env python3
"""Somebody signed in long ago, and only the first bytes of each of Telegram's answers come through: the box, and when.

usage: telenok-signed-in-400.py <open|cut|later|hang|back|break|fresh|known|knowncut|out>-<number> <app> <sources> <work folder> <out dir>

A server of the stand in the place of Telegram, no real account. After the sign-in with an open network the server says
no more than 400 bytes in a connection (or BYTES in the environment), what does not fit is lost and all after it. `cut`: from the next start of the app
on. `later`: under the running app, all its connections break and the new ones are so; it still has its temporary key
there, and short answers of Telegram do come through, while after a start it makes a new one, which does not fit. `hang`:
under the running app its connections stay and are silent, the new ones are so; the count is from the first question with no
answer. `back`, Linux: under the running app the system says that there is no network, all connections are lost, then the
network is back and the new ones are so; the app looks at the network each ten seconds. `open`: the next start, nothing is
lost. Good: the box comes in ten seconds or later and within 12.5 (`back`: ten more), and stays for the minute after. Good
for `open`: the chats and no box. `break` is only looked at: under the running app each connection is broken right after its
first encrypted answer. Nobody is signed in: `fresh`, the very first start and Telegram is silent; `known`, a start with
Telegram there and nobody signs in, then another one and Telegram is silent; `knowncut`, the same, but the first bytes do
come through; `out`, Telegram ends the account's session, then the next start and Telegram is silent: only here the app
reads a key without an account, with no account it does not look for one. For these the count is from the start's first
connection, the very first start of an app on a cold machine takes seconds before it. The app keeps no list of chats on the disk. Only for a runner of CI: Linux after
`telenok-call-window.py prepare`, Windows after Telegram's addresses are given to the machine.
"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import telenok_stand_server
spec = importlib.util.spec_from_file_location("enter", HERE / "telenok-win-enter.py")
enter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(enter)
window = enter.window_stand()
WINDOWS = sys.platform == "win32"
BOX, BUTTON, FRIEND = "isn't responding directly", "strengthen encryption", "Stand B"
BYTES = int(os.environ.get("BYTES") or 400)
EARLY, SOON, STAYS, OPEN, PATIENCE = 10, 12.5, 60, 45, 100
LOOKS, NO_NETWORK = 10, 15  # How often the app looks at the network; so long there is none after the connections are lost.
ACKS = 0x62D6B459, 0x9299359F, 0x8CC0D131, 0x04DEB57D, 0x7D861A08  # Nobody answers them.


def say(what):
    """With the time of the app's own log, UTC."""
    now = time.time()
    print(time.strftime("[%H:%M:%S", time.gmtime(now)) + ".%03d]" % (now % 1 * 1000), what, flush=True)


class FirstBytes:
    """A connection's writer: what does not fit into the first bytes is lost and everything after it."""

    def __init__(self, writer, telegram):
        self.writer, self.telegram = writer, telegram
        self.left = 0 if telegram.is_silent else BYTES if telegram.is_cut else 1 << 40

    def write(self, data):
        self.telegram.wrote = self
        if len(data) <= self.left:
            self.left -= len(data)
            self.writer.write(data)
        else:
            self.left = 0

    def __getattr__(self, name):
        return getattr(self.writer, name)


class Telegram(enter.Telegram):
    lines = ()
    is_cut = is_silent = is_over = measured = breaks = False
    first = None  # The first connection since the measure begins.
    wrote = None
    met = 0

    def __init__(self, *args):
        super().__init__(*args)
        self.questions = {}  # A session's first question since the measure begins.

    def on_help_getConfig(self, session, query):
        self.event("config asked")
        return super().on_help_getConfig(session, query)

    def me(self, session):
        if self.is_over:
            error = telenok_stand_server.RpcError("AUTH_KEY_UNREGISTERED")
            error.code = 401
            raise error
        return super().me(session)

    def ends_session(self):
        self.is_over = True
        for session in list(self.sessions.values()):
            if session.updates:
                self.send(session, struct.pack("<I", 0xE317AF7E), False)  # updatesTooLong: the app asks what is new.

    def handshake(self, reader, state):
        if self.measured and self.first is None:
            self.first = time.monotonic()
        if "met" not in state:
            self.met += 1
            state["met"] = self.met
        answer = super().handshake(reader, state)
        if self.measured:
            say("server: connection %d asks for a key, answered with %d bytes" % (state["met"], len(answer or b"")))
        return answer

    def message(self, session, number, body):
        if self.measured:
            say("server: an encrypted message came, %d bytes" % len(body))
            what = int.from_bytes(body[:4], "little")
            if what != telenok_stand_server.CONTAINER and what not in ACKS:
                self.questions.setdefault((session.key.id, session.number), time.monotonic())
        return super().message(session, number, body)

    def send(self, session, body, answer=True):
        self.wrote = None
        super().send(session, body, answer)
        if self.breaks and self.wrote and not self.wrote.is_closing():
            say("server: answered, the connection is broken")
            self.wrote.close()

    async def serve(self, reader, writer):
        writer = FirstBytes(writer, self)
        self.lines = [one for one in self.lines if not one.is_closing()] + [writer]
        await super().serve(reader, writer)


class OnLinux:
    port, host = window.MTPROTO, "127.0.0.1"

    def __init__(self, target, folder, out):
        self.target, self.out = target, out
        self.screen, self.app = window.Screen(out), window.App("A", target, folder, out)
        self.data = self.app.folder / "data"

    @property
    def process(self):
        return self.app.process

    async def start(self):
        await self.app.start(0)

    def again(self):
        self.app.process = self.app.spawn(
            str(self.target), "-debug", "-noupdate", "-workdir", str(self.data) + "/",
            env={"PULSE_SERVER": self.app.pulse, "ALSOFT_DRIVERS": "pulse", "QT_QPA_PLATFORM": "xcb", "LANG": "C.UTF-8",
                 "TZ": "UTC", "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1", "HOME": str(self.app.folder)}, log="app-again.log")

    def names(self):
        return [name for _, _, name, box, showing in self.screen.nodes(self.process.pid) if showing and box.width > 0]

    def place(self, *texts):
        return next((place for place in (self.screen.place(self.app, one) for one in texts) if place), None)

    def key(self, *what):
        subprocess.run(["xdotool", *what], check=True)

    def click(self, place):
        self.key("mousemove", str(place[0]), str(place[1]), "sleep", "0.15", "click", "1")

    def number(self):
        self.key("key", "--delay", "60", *["BackSpace"] * 5)
        self.key("type", "--delay", "90", enter.NUMBER)
        time.sleep(0.7)
        self.key("key", "Return")

    def code(self):
        self.key("type", "--delay", "90", enter.RIGHT)

    def shot(self, name):
        self.screen.shot(name)

    def stop(self):
        self.app.stop()


class OnWindows:
    port, host = 443, "0.0.0.0"

    def __init__(self, target, folder, out):
        self.target, self.data, self.process = target, folder / "data", None
        self.data.mkdir()
        self.screen = enter.Screen(None, out)

    async def start(self):
        self.again()

    def again(self):
        self.process = self.screen.process = subprocess.Popen(
            [str(self.target), "-debug", "-noupdate", "-workdir", str(self.data)])

    def names(self):
        return [name for name, _ in self.screen.nodes()]

    def place(self, *texts):
        return self.screen.place(*texts)

    def click(self, place):
        self.screen.click(place)

    def number(self):
        self.screen.keys(enter.TYPED)
        time.sleep(1)
        self.screen.keys("{ENTER}")

    def code(self):
        self.screen.keys(enter.RIGHT)

    def shot(self, name):
        self.screen.shot(name)

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.kill()


# The screen's own work must not stop the server, which lives in the same loop.
async def off(call, *args):
    return await asyncio.to_thread(call, *args)


async def signs_in(app, telegram):
    """A clean start and a sign-in by number and code: the chats are there and kept."""
    async def until(what, seconds, check):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if app.process.poll() is not None:
                raise window.Failed("the app ended with %s, waiting for %s" % (app.process.returncode, what))
            found = await off(check)
            if found:
                return found
            await asyncio.sleep(0.2)
        raise window.Failed("no %s in %d s" % (what, seconds))

    def happened(name):
        return lambda: any(one["event"] == name for one in telegram.events)

    await app.start()
    ways = "Log in by phone number", "Log in using phone number", "Start Messaging"
    await until("start screen", 60, lambda: app.place("Your Phone Number", *ways))
    for _ in range(4):
        if await off(app.place, "Your Phone Number"):
            break
        place = await off(app.place, *ways)
        if place:
            await off(app.click, place)
        await asyncio.sleep(3)
    await until("number's screen", 20, lambda: app.place("Your Phone Number"))
    await asyncio.sleep(1.5)
    await off(app.number)
    await until("request for a code", 30, happened("code asked"))
    await asyncio.sleep(3)
    await off(app.code)
    await until("request for the chats", 40, happened("chats given"))
    await asyncio.sleep(12)  # What it keeps is written.
    await off(app.shot, "signed-in")


async def meets(app, telegram):
    """A clean start with Telegram there, nobody signs in: the app has its key and keeps it."""
    await app.start()
    end = time.monotonic() + 60
    while not (any(one["event"] == "config asked" for one in telegram.events) and await off(app.place, "Start Messaging")):
        if app.process.poll() is not None or time.monotonic() > end:
            raise window.Failed("no start screen with an answer of Telegram")
        await asyncio.sleep(0.2)
    await asyncio.sleep(12)  # What it keeps is written.
    await off(app.shot, "met")


async def leaves(app, telegram):
    """The account's session is over: the app is at its start screen again. It does not ask for the config anew."""
    telegram.ends_session()
    end = time.monotonic() + 60
    while not await off(app.place, "Start Messaging"):
        if app.process.poll() is not None or time.monotonic() > end:
            raise window.Failed("the app is not at its start screen after the session's end")
        await asyncio.sleep(0.2)
    await asyncio.sleep(12)  # What it keeps is written.
    await off(app.shot, "left")


def keys_kept(data):
    """How many of Telegram's keys the start has read, by the app's own log."""
    found = re.search(r"read keys, current: (\d+)", (data / "log.txt").read_text(encoding="utf-8", errors="replace"))
    return int(found[1]) if found else 0


def network(there):
    """Whether the system tells the stand's user of a way out. This machine's own addresses stay."""
    for one in "-4", "-6":
        subprocess.run(["sudo", "ip", one, "rule", "del" if there else "add", "pref", "100",
                        "uidrange", "%d-%d" % (os.getuid(), os.getuid()), "unreachable"], check=one == "-4")


async def run(turn, binary, sources, folder, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    kind, folder, out = turn.split("-")[0], folder / turn, out / turn
    folder.mkdir(parents=True)
    out.mkdir(parents=True)
    text = (sources / "Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp").read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    telegram = Telegram((sources / "Telegram/SourceFiles/mtproto/scheme/api.tl").read_text(encoding="utf-8"), prime,
                        lambda: [], lambda line: say("server: " + line))
    host = OnWindows if WINDOWS else OnLinux
    await asyncio.start_server(telegram.serve, host.host, host.port)
    target = folder / ("Telenok.exe" if WINDOWS else "Telenok")
    window.with_key(binary, sources, telegram.pem, target)
    app = host(target, folder, out)

    def looks():
        """What is on the screen, by the names for screen readers: the box, the chats."""
        names = [name.replace("\u2019", "'") for name in app.names()]
        return (any(BOX in name or name.strip().lower() == BUTTON for name in names), any(FRIEND in name for name in names))

    try:
        stranger = kind in ("fresh", "known", "knowncut", "out")
        if kind in ("known", "knowncut"):
            await meets(app, telegram)
        elif kind != "fresh":
            await signs_in(app, telegram)
        if kind == "out":
            await leaves(app, telegram)
        early = []
        if kind == "back":
            say("no network")
            await off(network, False)
            await asyncio.sleep(LOOKS + 2)
        telegram.is_silent = kind in ("fresh", "known", "out")
        telegram.measured, telegram.is_cut, telegram.breaks = kind != "open", kind in ("later", "hang", "back"), kind == "break"
        if kind == "hang":
            say("connections silent: %d" % len(telegram.lines))
            for line in telegram.lines:
                line.left = 0
        elif kind in ("later", "back", "break"):
            say("connections broken: %d" % len(telegram.lines))
            for line in telegram.lines:
                line.transport.abort()
            lost = time.monotonic()
            while kind == "back" and time.monotonic() - lost < NO_NETWORK:
                if (await off(looks))[0]:
                    early.append(round(time.monotonic() - lost, 1))
                await asyncio.sleep(0.2)
            if kind == "back":
                await off(network, True)
                say("the network is back")
        elif kind == "fresh":
            await app.start()
        else:
            app.process.terminate()
            app.process.wait(20)
            (app.data / "log.txt").replace(app.data / "log-first.txt")
            await asyncio.sleep(2)
            telegram.is_cut, telegram.first = kind in ("cut", "knowncut"), None
            app.again()
        say("the measure begins, %d bytes in a connection" % (0 if telegram.is_silent else BYTES))
        began, seconds = time.monotonic(), OPEN if kind == "open" else PATIENCE
        came, gone, chats = [], [], None
        while time.monotonic() - began < (came[0] + STAYS if came else seconds):
            if app.process.poll() is not None:
                raise window.Failed("the app ended with %s" % app.process.returncode)
            is_box, is_chat = await off(looks)
            now = round(time.monotonic() - began, 1)
            if is_chat and chats is None:
                chats = now
            if is_box and len(came) == len(gone):
                came.append(now)
                await off(app.shot, "box")
            elif not is_box and len(came) > len(gone):
                gone.append(now)
                await off(app.shot, "box-gone")
            await asyncio.sleep(0.2)
        await off(app.shot, "end")
        asked = sorted(round(one - began, 1) for one in telegram.questions.values())
        since = asked[0] if kind == "hang" and asked else 0
        if (stranger or kind == "cut") and telegram.first:  # A start: a cold machine opens the app for seconds.
            since = round(telegram.first - began, 1)
        good = (chats is not None and not came) if kind == "open" else (
            bool(came) and not early and not gone
            and EARLY <= round(came[0] - since, 1) <= SOON + (LOOKS if kind == "back" else 0))
        keys = keys_kept(app.data) if stranger else None
        if kind == "out" and not keys:
            good = False  # Not the start it was meant to be.
        print("SIGNED IN, %s: %s | %s" % (turn, "seen" if kind == "break" else "good" if good else "BAD", json.dumps(
            {"chats of the account, s": chats, "the box came, s": came, "went, s": gone, "with no network, s": early[:1],
             "keys kept": keys, "first questions, s": asked[:6], "from the question or the connection, s": came and round(came[0] - since, 1)})), flush=True)
        return 0 if good or kind == "break" else 1
    except window.Failed as failure:
        await off(app.shot, "failed")
        print("FAILED %s: %s | on the screen: %s" % (turn, failure, sorted(set(await off(app.names)))[:40]), flush=True)
        return 2
    finally:
        app.stop()
        for log in sorted(app.data.rglob("*.txt")):
            # Only what the app says of the way, not the engine's own lines: everybody reads this log.
            lines = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
                     if ("Telenok" in line or "read keys, current" in line) and "Telenok Net: [" not in line]
            print("== %s" % log.relative_to(app.data), *lines[-60:], sep="\n", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    result = asyncio.run(run(sys.argv[1], *(Path(one).resolve() for one in sys.argv[2:])))
    sys.stdout.flush()
    os._exit(result)
