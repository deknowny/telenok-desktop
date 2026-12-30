#!/usr/bin/env python3
"""What a person changes in Appearance and in General, by hand, in a stored build: choices.py <app> <api.tl> <prime.cpp> <ru.strings> <out>.

Every choice has to show at once and stay after the app is started again, and our own look has to come back.
Pictures: <step>-now and <step>-again (after a new start); "SAME"/"OTHER" is the share of the window's points that differ.
"""
import asyncio
import os
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image, ImageChops

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / one) for one in ("stand", "looks")]
import run as stand  # noqa: E402
import scenes  # noqa: E402

X, Y, WIDE, HIGH = 220, 35, 1160, 775
PAPERS = (0x2F6B4F, 0xE9D8B4, 0x7A3B3B)


class Telegram(scenes.Telegram):
    def on_account_getWallPapers(self, session, query):
        return {"_": "account.wallPapers", "hash": 1, "wallpapers": [
            {"_": "wallPaperNoFile", "id": 500 + i, "settings": {"_": "wallPaperSettings", "background_color": one}} for i, one in enumerate(PAPERS)]}


def points(*what):
    subprocess.run(["cliclick", *what], check=False)


async def main(app, scheme, prime, russian, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    text = prime.read_text(encoding="utf-8")
    number = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log, app_log = (out / "server.log").open("w"), (out / "app.log").open("w")
    telegram = Telegram(scheme.read_text(encoding="utf-8"), number, lambda: [], lambda line: print(line, file=log, flush=True), russian=stand.strings(russian))
    for one in stand.ADDRESSES:
        subprocess.run(["sudo", "ifconfig", "lo0", "alias", one, "255.255.255.255"], check=True)
    server = await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    stand.fresh_mac("choices")
    target = Path(os.environ["RUNNER_TEMP"]) / "choices" / app.name
    target.parent.mkdir(parents=True)
    stand.with_key(app, telegram.pem, target)
    process, wrong = None, []
    wait = asyncio.sleep

    async def aside(call, *more):
        return await asyncio.to_thread(call, *more)

    def start():
        nonlocal process
        if process:  # As a person quits, so that everything is written down.
            stand.script('tell application "System Events" to tell (first process whose unix id is %d) to keystroke "q" using command down' % process.pid)
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                print("DID NOT QUIT", flush=True)
                process.kill()
                process.wait()
        process = subprocess.Popen([str(target / "Contents/MacOS/Telenok"), "-AppleLanguages", "(ru)", "-AppleLocale", "ru_RU"],
                                   stdout=app_log, stderr=subprocess.STDOUT)

    async def front(*commands):
        for one in commands:
            await aside(stand.script, 'tell application "System Events" to tell (first process whose unix id is %d) to %s' % (process.pid, one))

    async def shot(name):
        points("m:5,500")
        await wait(1.5)
        await aside(subprocess.run, ["screencapture", "-x", str(out / (name + ".png"))])

    async def ready():
        await aside(start)
        await wait(9)
        await front("set frontmost to true", "set position of window 1 to {%d, %d}" % (X, Y), "set size of window 1 to {%d, %d}" % (WIDE, HIGH))
        await wait(3)
        if await aside(stand.find, "Русский"):
            await aside(stand.click, "Русский")
            await wait(1)
            if not await aside(stand.click, "OK", "ОК"):
                points("c:%d,%d" % (X + WIDE // 2, Y + HIGH // 2 + 89))
            await wait(6)
        for attempt in range(4):
            if not await aside(stand.find, *stand.TIPS):
                break
            points("c:%d,%d" % (X + WIDE - 32, Y + (98 if attempt % 2 else 32)))
            await wait(2)

    async def settings(*names):
        await front('keystroke "," using command down')
        await wait(3)
        if not await aside(stand.click, *names):
            wrong.append("no row %s" % (names,))
        await wait(3)

    async def appearance():
        await settings("Оформление", "Внешний вид")

    async def general():
        await settings("Общие", "Основные")

    async def picture(step):
        """The open chat, Appearance and General: what a person sees of all the choices."""
        await front("key code 53")
        await wait(1)
        points("c:360,%d" % (Y + 735))  # The chats on the bar: their word is there only when they are open.
        await wait(2)
        await aside(stand.click, "Лена")
        await wait(4)
        await shot(step + "-chat")
        await appearance()
        await shot(step + "-appearance")
        await general()
        await shot(step + "-general")

    def other(one, two, what):
        """Nothing but the clock and the times of messages may differ."""
        a, b = (Image.open(out / ("%s-%s.png" % (name, what))).convert("RGB") for name in (one, two))
        k = a.width / 1600
        box = tuple(int(v * k) for v in (X, Y, X + WIDE, Y + HIGH))
        gone = ImageChops.difference(a.crop(box), b.crop(box)).convert("L").point(lambda v: 255 if v > 24 else 0)
        return 100 * gone.histogram()[255] / (gone.width * gone.height)

    def compare(one, two, same, *whats):
        for what in whats or ("chat", "appearance", "general"):
            part, limit = other(one, two, what), 1.0 if what == "chat" else 0.12  # One switch is more than that.
            good = part < limit if same else part >= 0.12
            print("%-9s %s / %s %s: %.2f %%" % ("SAME" if part < limit else "OTHER", one, two, what, part), "" if good else "WRONG", flush=True)
            if not good:
                wrong.append("%s/%s %s" % (one, two, what))

    async def agree():
        """A theme chosen by hand turns off the one that follows the system: the app asks."""
        await wait(2)
        if await aside(stand.click, "Отключить"):
            print("agreed to leave the system's theme", flush=True)
        await wait(3)

    async def theme(x):
        points("c:%d,%d" % (x, Y + 315))
        await agree()

    async def accent(x):
        points("c:%d,%d" % (x, Y + 401))
        await wait(3)

    async def toggle(y):
        points("c:1214,%d" % (Y + y))
        await wait(3)

    async def paper(y, name):
        """A wallpaper from the first column of the window with them; the first of all is the theme's own."""
        points("c:716,%d" % (Y + 594))
        await wait(5)
        await shot("paper-%s-list" % name)
        points("c:682,%d" % (Y + y))
        await wait(4)
        await shot("paper-%s-chosen" % name)
        if name == "own":  # It is set at once and the window closes itself.
            return
        if not await aside(stand.click, "Применить"):
            wrong.append("the wallpaper %s was not offered" % name)
        await wait(4)
        await shot("paper-%s-set" % name)

    async def again(step):
        await picture(step + "-now")
        await ready()
        await picture(step + "-again")
        compare(step + "-now", step + "-again", True)

    entered = False
    try:
        start()
        for _ in range(90):
            entered = any(one["event"] == "entered" for one in telegram.events)
            if entered or process.poll() is not None:
                break
            await wait(1)
        print("entered" if entered else "NOT ENTERED", flush=True)
        await wait(12)
        await ready()
        await picture("first")
        await ready()
        await picture("second")
        compare("first", "second", True)

        # One by one, each seen at once.
        await appearance()
        await shot("step-0")
        await accent(800)
        await shot("step-1-accent")
        await toggle(553)
        await shot("step-2-tails")
        points("c:1057,%d" % (Y + 721))
        await wait(3)
        await shot("step-3-size")
        await general()
        await toggle(472)
        await shot("step-5-contacts")
        await toggle(513)
        await shot("step-6-calls")
        await again("changed")
        compare("second", "changed-now", False)

        # A wallpaper: the green one of the three the stand has.
        await appearance()
        await paper(471, "green")
        await again("paper")
        compare("changed-again", "paper-again", False, "chat")

        # Another theme, then our look back: the first theme, its first accent, everything else as it was.
        await appearance()
        await theme(885)
        await shot("step-7-day")
        await again("day")
        compare("second", "day-now", False, "chat")
        await appearance()
        await theme(795)
        await accent(744)
        await toggle(553)
        points("c:838,%d" % (Y + 721))
        await wait(3)
        await paper(297, "own")
        await shot("step-8-ours")
        await general()
        await toggle(472)
        await toggle(513)
        await again("ours")
        compare("second", "ours-again", True)
        await appearance()
        await theme(975)
        await shot("step-9-night")
        await again("night")
        await appearance()
        await theme(795)
        await again("ours2")
        compare("second", "ours2-again", True)
    finally:
        print("WRONG" if wrong else "ALL RIGHT", wrong, "unanswered", telegram.unanswered, flush=True)
        stand.crashes(out, 20 if process.poll() is not None else 0)
        process.kill()
        server.close()
    return 0 if entered and not wrong else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(*map(Path, sys.argv[1:6]))))
