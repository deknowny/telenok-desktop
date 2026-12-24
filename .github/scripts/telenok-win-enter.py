#!/usr/bin/env python3
"""A sign-in by phone number and code in the real Windows build, with the stand's server as Telegram.

usage: telenok-win-enter.py <Telenok.exe> <sources> <work folder> <out dir>

Only for a runner of CI, after telenok-win-enter.yml has given Telegram's addresses to this machine and closed the
way out to the app. With TELENOK_ISCC (Inno Setup's compiler) in the environment the app is put on the machine by
the installer, and the installer is checked too: over the running app, away, and back again. The app is the stored
build with mthell inside, its Updater.exe is next to it; its copy with the stand's public key in the place of Telegram's stays on this machine. The
out dir gets screenshots and result.json: no app, no logs.
"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import telenok_stand_server  # noqa: E402

TYPED, NUMBER = "89123456780", "79123456780"  # As people in Russia type it, and as Telegram wants it.
WRONG, RIGHT = "11111", "24680"
HASH = "stand-code"


def window_stand():
    spec = importlib.util.spec_from_file_location("call_window", HERE / "telenok-call-window.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Failed(Exception):
    pass


class Telegram(telenok_stand_server.Telegram):
    """The same server, but nobody enters by a QR code: a number and a code are asked for."""

    def on_help_getNearestDc(self, session, query):
        return {**super().on_help_getNearestDc(session, query), "country": "RU"}

    def on_auth_exportLoginToken(self, session, query):
        return {"_": "auth.loginToken", "expires": int(time.time()) + 30, "token": b"stand"}

    def on_auth_sendCode(self, session, query):
        self.event("code asked", number_is_right=re.sub(r"\D", "", query["phone_number"]) == NUMBER)
        return {"_": "auth.sentCode", "type": {"_": "auth.sentCodeTypeApp", "length": len(RIGHT)},
                "phone_code_hash": HASH}

    def on_auth_cancelCode(self, session, query):
        return True

    def on_auth_signIn(self, session, query):
        if query["phone_code_hash"] != HASH or query.get("phone_code") != RIGHT:
            self.event("wrong code")
            raise telenok_stand_server.RpcError("PHONE_CODE_INVALID")
        permanent = session.key.permanent
        permanent.person = self.waiting.pop(0)
        self.event("entered")
        return {"_": "auth.authorization", "user": self.user(permanent.person, permanent.person)}

    def on_messages_getDialogs(self, session, query):
        result = super().on_messages_getDialogs(session, query)
        self.event("chats given")
        return result


class Screen:
    def __init__(self, process, out):
        self.process, self.out, self.shots = process, out, 0
        from pywinauto import Desktop
        self.desktop = Desktop(backend="uia")

    def window(self):
        found = [one for one in self.desktop.windows(process=self.process.pid) if one.is_visible()]
        return max(found, key=lambda one: one.rectangle().width() * one.rectangle().height()) if found else None

    def nodes(self):
        try:
            window = self.window()
            items = window.descendants() if window else []
        except Exception:  # The window is being changed.
            return
        for one in items:
            try:
                box, name = one.rectangle(), one.window_text() or ""
                if name and box.width() > 0 and box.height() > 0 and one.is_visible():
                    yield name, box
            except Exception:
                continue

    def place(self, *texts):
        """The first of the texts that is there: what another widget covers is listed as visible too."""
        found = {}
        for name, box in self.nodes():
            found.setdefault(name.strip().split("\n")[0].lower(), box)
        for text in texts:
            # A chat's row is named with its state: "Stand B, Online, ...".
            box = next((found[name] for name in found if name == text.lower() or name.startswith(text.lower() + ",")),
                       None)
            if box:
                return (box.left + box.right) // 2, (box.top + box.bottom) // 2
        return None

    def shot(self, name):
        from PIL import ImageGrab
        self.shots += 1
        ImageGrab.grab().save(self.out / ("%02d-%s.png" % (self.shots, name)))

    def click(self, place):
        from pywinauto import mouse
        mouse.click(coords=place)

    def keys(self, text):
        from pywinauto import keyboard
        self.window().set_focus()
        keyboard.send_keys(text, pause=0.12)


class Setup:
    """Telenok's installer with the stand's app inside, put on this machine without a question."""

    def __init__(self, compiler, app, updater, sources, folder):
        self.folder = Path(os.environ["APPDATA"]) / "Telenok"
        if self.folder.exists():
            sys.exit("Telenok is on this machine already")
        subprocess.run([compiler, "/Q", "/DTelenokExe=%s" % app.resolve(),
                        "/DTelenokUpdater=%s" % updater.resolve(), "/DTelenokVersion=0.1.0",
                        "/DTelenokOut=%s" % folder.resolve(),
                        str((sources / "Telegram/build/telenok-setup.iss").resolve())], check=True, timeout=300)
        self.file, self.exe = folder / "Telenok-setup-x64.exe", self.folder / "Telenok.exe"
        self.link = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Телёнок.lnk"

    def put(self):
        subprocess.run([str(self.file), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=180)
        return self.exe.exists() and self.link.exists()

    def away(self):
        """The uninstaller goes on in a copy of its own after the first process ends."""
        subprocess.run([str(self.folder / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                       check=True, timeout=180)
        end = time.monotonic() + 60
        while time.monotonic() < end and (self.exe.exists() or (self.folder / "unins000.exe").exists()):
            time.sleep(0.5)
        return not self.exe.exists() and not self.link.exists()


async def run(exe, sources, folder, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    stand = window_stand()
    folder.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    text = (sources / "Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp").read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    telegram = Telegram((sources / "Telegram/SourceFiles/mtproto/scheme/api.tl").read_text(encoding="utf-8"), prime,
                        lambda: [], lambda line: print("server:", line, flush=True))
    await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    for address in ("149.154.167.51", "149.154.175.50"):
        with socket.socket() as own:  # Fails when the address is not this machine's.
            own.bind((address, 0))
        _, probe = await asyncio.wait_for(asyncio.open_connection(address, 443), 5)
        probe.close()

    app = folder / "Telenok.exe"
    stand.with_key(exe, sources, telegram.pem, app)
    setup = None
    if os.environ.get("TELENOK_ISCC"):
        setup = Setup(os.environ["TELENOK_ISCC"], app, exe.with_name("Updater.exe"), sources, folder)
        if not setup.put():
            sys.exit("the installer did not put the app or its link")
        data, start = setup.folder, [str(setup.exe), "-noupdate"]
    else:
        data = folder / "data"
        data.mkdir()
        start = [str(app), "-noupdate", "-workdir", str(data)]
    process = subprocess.Popen(start)
    screen, wrong, result = Screen(process, out), [], {}

    async def until(what, seconds, check):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if process.poll() is not None:
                raise Failed("the app ended with %s, waiting for %s" % (process.returncode, what))
            found = check()
            if found:
                return found
            await asyncio.sleep(0.3)
        raise Failed("no %s in %d s" % (what, seconds))

    def event(name):
        return lambda: next((one for one in telegram.events if one["event"] == name), None)

    # The screen's own work must not stop the server, which lives in the same loop.
    async def off(call, *args):
        return await asyncio.to_thread(call, *args)

    async def find(seconds, *texts):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            place = await off(screen.place, *texts)
            if place:
                return place
            if process.poll() is not None:
                raise Failed("the app ended with %s" % process.returncode)
            await asyncio.sleep(0.3)
        raise Failed("the app does not show %s" % " / ".join(texts))

    try:
        await until("window", 60, screen.window)
        await asyncio.sleep(3)
        await off(screen.shot, "start")
        # The start screen leads to the number at once or by the QR code.
        for _ in range(4):
            if await off(screen.place, "Your Phone Number"):
                break
            await off(screen.click, await find(30, "Log in by phone number", "Log in using phone number",
                                               "Start Messaging"))
            await asyncio.sleep(3)
        await find(20, "Your Phone Number")
        await off(screen.shot, "phone")
        await off(screen.keys, TYPED)
        await asyncio.sleep(1)
        await off(screen.shot, "phone-typed")
        await off(screen.keys, "{ENTER}")
        if not (await until("request for a code", 60, event("code asked")))["number_is_right"]:
            wrong.append("the number typed with 8 was sent as another one")
        await asyncio.sleep(3)
        await off(screen.shot, "code")
        await off(screen.keys, WRONG)
        await until("wrong code at the server", 20, event("wrong code"))
        await asyncio.sleep(1.5)
        await off(screen.shot, "wrong-code")
        if telegram.people[0] not in telegram.waiting:
            wrong.append("a wrong code let in")
        await off(screen.keys, "{BACKSPACE 5}" + RIGHT)
        await until("sign-in", 20, event("entered"))
        await until("request for the chats", 30, event("chats given"))
        chat = await find(30, "Stand B")
        await asyncio.sleep(2)
        await off(screen.shot, "chats")
        await off(screen.click, chat)
        await asyncio.sleep(3)
        await off(screen.shot, "chat")
        # Signed in for good: the app starts again with its chats.
        process.terminate()
        process.wait(15)
        process = screen.process = subprocess.Popen(start)
        await find(60, "Stand B")
        await asyncio.sleep(2)
        await off(screen.shot, "started-again")
        if setup:
            steps = result["installer"] = []
            # Over the running app: the installer closes it, the sign-in stays.
            if not await off(setup.put):
                wrong.append("the installer over the running app did not put it")
            if process.poll() is None:
                wrong.append("the installer left the old app running")
                process.kill()
            process = screen.process = subprocess.Popen(start)
            await find(60, "Stand B")
            await off(screen.shot, "after-an-update")
            steps.append("over the running app: signed in")
            # Away, with the app running again.
            if not await off(setup.away):
                wrong.append("the uninstaller left the app or its link")
            if process.poll() is None:
                wrong.append("the uninstaller left the app running")
                process.kill()
            if not (data / "tdata").exists():
                wrong.append("the uninstaller deleted the sign-in without a question")
            steps.append("away: the data stays")
            if not await off(setup.put):
                wrong.append("the installer did not put the app back")
            process = screen.process = subprocess.Popen(start)
            await find(60, "Stand B")
            await off(screen.shot, "installed-again")
            steps.append("back again: signed in")
    except Failed as failure:
        wrong.append(str(failure))
        await off(screen.shot, "failed")
        result["on the screen"] = [name[:80] for name, _ in await off(lambda: list(screen.nodes()))][:60]
    finally:
        if process.poll() is None:
            process.kill()

    log = data / "log.txt"
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []
    result["mthell"] = [line.split("] ", 1)[-1] for line in lines if "Telenok Net:" in line][:20]
    if not any("the router runs" in line for line in result["mthell"]):
        wrong.append("the app went without mthell")
    result.update({"events": [one["event"] for one in telegram.events], "unanswered": telegram.unanswered,
                   "wrong": wrong})
    (out / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=1), flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    sys.exit(asyncio.run(run(*map(Path, sys.argv[1:]))))
