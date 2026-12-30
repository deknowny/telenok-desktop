#!/usr/bin/env python3
"""Every screen the owner looks at, in our build with invented people: scenes.py <app> <api.tl> <prime.cpp> <ru.strings> <out>.

Chats, an empty place, a profile, a call, the settings with their switches; light and dark, the whole desktop at 100 %.
The stand is mac/stand/run.py's. Only on a runner of CI; nobody signs in.
"""
import asyncio
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stand"))
import run as stand  # noqa: E402

X, Y, WIDE, HIGH = 220, 60, 1160, 730
LENA = 1000007


class Telegram(stand.Telegram):
    """The other one's telephone rings: the call's window then has its ordinary words."""

    def on_help_getCountriesList(self, session, query):
        """The invented numbers are written as people write them."""
        code = {"_": "help.countryCode", "country_code": "999", "patterns": ["XX XXX XXX"]}
        return {"_": "help.countriesList", "hash": 1, "countries": [{"_": "help.country", "iso2": "FT", "default_name": "Test", "country_codes": [code]}]}

    def __init__(self, *more, **named):
        """The circle of the one who is online is not green, or the green point is lost on it: its colour is the number's."""
        super().__init__(*more, **named)
        stand.telenok_stand_showcase.NAMES[LENA] = "Лена"
        self.people[1] = self.waiting[1] = LENA

    def on_phone_requestCall(self, session, query):
        result = super().on_phone_requestCall(session, query)
        result["phone_call"]["receive_date"] = int(time.time())
        return result


def cliclick(*what):
    subprocess.run(["cliclick", *what], check=False)


def microphone():
    """The runner's own list of what an app may hear: without it the system's question stands over the call."""
    base = Path.home() / "Library/Application Support/com.apple.TCC/TCC.db"
    for service in ("kTCCServiceMicrophone", "kTCCServiceCamera"):
        done = subprocess.run(["sqlite3", str(base), "INSERT OR REPLACE INTO access (service, client, client_type, auth_value, auth_reason, "
                               "auth_version, indirect_object_identifier, flags) VALUES ('%s', 'me.telenok.app', 0, 2, 3, 1, 'UNUSED', 0);" % service],
                              capture_output=True, text=True, check=False)
        print("may use", service, done.returncode, done.stderr.strip()[:200], flush=True)


async def main(app, scheme, prime, russian, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    text = prime.read_text(encoding="utf-8")
    number = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log = (out / "server.log").open("w")
    telegram = Telegram(scheme.read_text(encoding="utf-8"), number, lambda: [], lambda line: print(line, file=log, flush=True),
                        russian=stand.strings(russian))
    for one in stand.ADDRESSES:
        subprocess.run(["sudo", "ifconfig", "lo0", "alias", one, "255.255.255.255"], check=True)
    server = await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    stand.fresh_mac("scenes")
    microphone()
    target = Path(os.environ["RUNNER_TEMP"]) / "scenes" / app.name
    target.parent.mkdir(parents=True)
    stand.with_key(app, telegram.pem, target)
    app_log = (out / "app.log").open("w")
    process, missing = None, []

    def start():
        nonlocal process
        stop()
        process = subprocess.Popen([str(target / "Contents/MacOS/Telenok"), "-AppleLanguages", "(ru)", "-AppleLocale", "ru_RU"],
                                   stdout=app_log, stderr=subprocess.STDOUT,
                                   # A shell drops this name on the way, so it is given here.
                                   env={**os.environ, **({"DYLD_INSERT_LIBRARIES": os.environ["PREVIEW"]} if os.environ.get("PREVIEW") else {})})

    def stop():
        if process:
            process.terminate()
            try:
                process.wait(8)
            except subprocess.TimeoutExpired:
                process.kill()

    async def wait(seconds):
        await asyncio.sleep(seconds)

    async def click(*texts):
        return await asyncio.to_thread(stand.click, *texts)

    async def shot(name, park=True):
        if park:
            cliclick("m:5,500")
            await wait(1.5)
        await asyncio.to_thread(subprocess.run, ["screencapture", "-x", str(out / (name + ".png"))])
        print("shot", name, flush=True)

    async def front(*commands):
        for one in commands:
            await asyncio.to_thread(stand.script, 'tell application "System Events" to tell (first process whose unix id is %d) to %s'
                                    % (process.pid, one))

    async def ready():
        await asyncio.to_thread(start)
        await wait(9)
        await front("set frontmost to true", "set position of window 1 to {%d, %d}" % (X, Y), "set size of window 1 to {%d, %d}" % (WIDE, HIGH))
        await wait(3)
        if await asyncio.to_thread(stand.find, "Русский"):
            await click("Русский")
            await wait(1)
            if not await click("OK", "ОК"):  # White letters on our colour are not always read: the button stands under the window's middle.
                cliclick("c:%d,%d" % (X + WIDE // 2, Y + HIGH // 2 + 89))
            await wait(6)
            if await asyncio.to_thread(stand.find, "Выберите язык"):
                sys.exit("the question about the language stays")
        for attempt in range(4):
            if not await asyncio.to_thread(stand.find, *stand.TIPS):
                break
            cliclick("c:%d,%d" % (X + WIDE - 32, Y + (98 if attempt % 2 else 32)))
            await wait(2)

    async def scene(name, *texts, wait_for=3):
        """A press on a text, then the picture; what was not found is told and does not stop the rest."""
        found = await click(*texts)
        await wait(wait_for)
        await shot(name if found else name + "-not-found")
        if not found:
            missing.append(name)
        return found

    async def settings():
        await front('keystroke "," using command down')
        await wait(3)

    async def walk(kind):
        await ready()
        await shot("empty-" + kind)  # No chat is chosen yet.
        await scene("chat-" + kind, "Лена", wait_for=4)
        for turn in range(6):  # The end of the list: the last chat has to stand clear of the bar.
            cliclick("m:374,450")
            await asyncio.to_thread(subprocess.run, [str(Path(os.environ["RUNNER_TEMP"]) / "scroll-down")])
            await wait(0.4)
        await wait(1)
        await shot("end-" + kind)
        if os.environ.get("PREVIEW"):
            cliclick("c:275,758")  # The calls, the first on the bar.
            await wait(3)
            await shot("calls-" + kind)
            await settings()
            await shot("settings-" + kind)
            await scene("settings-appearance-" + kind, "Оформление", "Внешний вид")
            return
        await ready()
        await click("Лена")
        await wait(3)
        cliclick("c:640,85")  # The name over the chat: the profile.
        await wait(4)
        await shot("profile-" + kind)
        await ready()
        cliclick("c:374,133")  # The search: nothing under such a name.
        await wait(2)
        cliclick("t:qzwx")
        await wait(4)
        await shot("search-empty-" + kind)
        await ready()
        await settings()
        await shot("settings-" + kind)
        for name, texts in (("notifications", ("Уведомления и звук", "Уведомления и звуки", "Уведомления")), ("general", ("Основные", "Общие", "Основные настройки")),
                            ("appearance", ("Оформление", "Внешний вид"))):
            await scene("settings-%s-%s" % (name, kind), *texts)
        await ready()
        await click("Лена")
        await wait(4)
        cliclick("c:1264,92")  # The telephone over the chat.
        await wait(5)
        await click("Разрешить", "OK", "ОК")
        await wait(3)
        await shot("call-" + kind)
        if not any(one["event"] == "requested" for one in telegram.events):
            missing.append("call-" + kind)
        telegram.events[:] = [one for one in telegram.events if one["event"] != "requested"]

    async def dark(on):
        await asyncio.to_thread(stand.script, 'tell application "System Events" to tell appearance preferences to set dark mode to %s'
                                % ("true" if on else "false"))
        await wait(4)

    entered = False
    try:
        start()
        end = time.monotonic() + 90
        while time.monotonic() < end and process.poll() is None and not entered:
            entered = any(one["event"] == "entered" for one in telegram.events)
            await wait(1)
        print("entered" if entered else "NOT ENTERED", process.poll(), flush=True)
        await wait(12)
        await shot("start")
        if entered:
            await walk("light")
            await dark(True)
            await walk("dark")
            await dark(False)
    finally:
        print("NOT TAKEN", missing, "unanswered", telegram.unanswered, flush=True)
        stand.crashes(out, 20 if process.poll() is not None else 0)
        process.kill()
        server.close()
    return 0 if entered and not missing else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(*map(Path, sys.argv[1:6]))))
