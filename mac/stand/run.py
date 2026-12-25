#!/usr/bin/env python3
"""Chats in a Mac app without anybody's account: the stand's server stands in for Telegram on the runner itself.

usage: run.py <App.app> <api.tl of the app's layer> <mtproto_dh_utils.cpp> <ru.strings of macos> <out dir> <name>

The server and its invented chats come from claude-desktop-showcase. A copy of the app gets the run's own public key in
the place of Telegram's, and Telegram's addresses belong to this machine, so the app cannot reach the real one.
"""
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import telenok_stand_showcase  # noqa: E402

ADDRESSES = ("149.154.175.50", "149.154.167.50", "149.154.167.51", "95.161.76.100", "149.154.175.100",
             "149.154.167.91", "149.154.171.5")
TIPS = ("Тема оформления", "Оформление чата", "Дальше", "Дальше >", "Дальше>", "Next Tip", "Next Tip >")  # The cards a new account is shown.
FORMS = ("zero", "one", "two", "few", "many", "other")
BEGIN, END = b"-----BEGIN RSA PUBLIC KEY-----\nMIIBCgKCAQEA6LszBcC1LGzyr992", b"-----END RSA PUBLIC KEY-----"


def strings(path):
    """The macOS strings as Telegram sends them: the plural forms are keys with an ending there."""
    plain, plural = {}, {}
    for key, value in re.findall(r'^"([^"]+)" = "((?:[^"\\]|\\.)*)";$', path.read_text(encoding="utf-8"), re.M):
        value = re.sub(r"\\(.)", lambda one: "\n" if one[1] == "n" else one[1], value)
        base, _, form = key.rpartition("_")
        if base and form in FORMS:
            plural.setdefault(base, {})[form + "_value"] = value
        elif form != "countable":
            plain[key] = value
    result = {key: {"_": "langPackString", "key": key, "value": value} for key, value in plain.items()}
    for key, forms in plural.items():
        forms.setdefault("other_value", next(iter(forms.values())))
        result[key] = {"_": "langPackStringPluralized", "key": key, **forms}
    return result


# Minutes ago, whose (True is the account's own), the text; the fifth answers the third.
TALK = ((52, False, "Привет! Вы в субботу на каток идёте?"), (51, True, "Привет! Идём, если не растает"),
        (50, False, "Обещают минус четыре, так что лёд будет"),
        (49, False, "Коньки можно взять там, но лучше приехать к открытию: днём очередь"),
        (44, True, "Отлично, тогда к одиннадцати"), (43, True, "Возьму термос с чаем и мандарины"),
        (41, False, "А я испеку печенье, с корицей или с апельсином?"), (38, True, "С корицей, конечно"),
        (37, False, "Договорились 🙂"), (19, False, "Созвонимся вечером? Расскажу про билеты"),
        (12, True, "Давай в восемь, я наберу"))


class Telegram(telenok_stand_showcase.Telegram):
    began = int(time.time())

    def talk(self, person):
        lines = [{**self.text(person), "id": 1 + i, "out": mine == (person == self.people[0]),
                  "from_id": self.peer(self.people[0 if mine else 1]), "date": self.began - 60 * ago, "message": text}
                 for i, (ago, mine, text) in enumerate(TALK)]
        lines[4]["reply_to"] = {"_": "messageReplyHeader", "reply_to_msg_id": 3}
        return lines[::-1]

    def dialog(self, person):
        return {**super().dialog(person), "read_inbox_max_id": len(TALK), "read_outbox_max_id": len(TALK)}

    def crowd_message(self, i):
        return {**super().crowd_message(i), "date": self.began - 1500 * (i + 1)}

    def on_messages_getHistory(self, session, query):
        """This client bounds what it asks for by max_id, where the desktop's leaves it out."""
        result = super().on_messages_getHistory(session, {**query, "max_id": 0})
        high, low, offset = query["max_id"] or 1 << 31, query["min_id"], query["offset_id"]
        if offset and query["add_offset"] >= 0:
            high = min(high, offset)
        return {**result, "messages": [one for one in result["messages"] if low < one["id"] < high]}


def with_key(app, pem, target):
    new, changed = pem.strip(), 0
    if os.environ.get("TELENOK_STAND_KEY") and app.name == "Telenok.app":
        subprocess.run(["ditto", str(app), str(target)], check=True)
        if not any(new in one.read_bytes() for one in target.rglob("*") if one.is_file() and not one.is_symlink() and one.stat().st_size >= 1 << 16):
            sys.exit("the signed app has another key than the stand")
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(target)], check=True)
        print("ours keeps its own signature", flush=True)
        return
    shutil.copytree(app, target, symlinks=True)
    for path in target.rglob("*"):
        if path.is_symlink() or not path.is_file() or path.stat().st_size < 1 << 16:
            continue
        data = path.read_bytes()
        at = data.find(BEGIN)
        while at >= 0:
            end = data.index(END, at) + len(END)
            if end - at != len(new):
                sys.exit("the key takes %d bytes in %s, ours %d" % (end - at, path.name, len(new)))
            data = data[:at] + new + data[end:]
            changed += 1
            at = data.find(BEGIN, at + 1)
            path.write_bytes(data)
    print("Telegram's key replaced", changed, flush=True)
    if not changed:
        sys.exit("no key of Telegram in the app")
    subprocess.run(["bash", str(Path(__file__).with_name("sign.sh")), str(target)], check=True)


def fresh_mac(name):
    """No keychain items or settings of the app signed before: a new signature is asked for a password over them."""
    chain = Path(os.environ["RUNNER_TEMP"]) / (name + ".keychain-db")
    for command in (["create-keychain", "-p", "", chain], ["set-keychain-settings", chain],
                    ["unlock-keychain", "-p", "", chain], ["list-keychains", "-d", "user", "-s", chain],
                    ["default-keychain", "-d", "user", "-s", chain]):
        subprocess.run(["security", *map(str, command)], check=True)
    groups = Path.home() / "Library/Group Containers"
    for one in list(groups.iterdir()) if groups.is_dir() else ():
        if not re.search("telenok|keepcoder", one.name, re.I):
            continue
        one.rename(Path(os.environ["RUNNER_TEMP"]) / ("before-%s-%s" % (name, one.name)))
        print("put away", one.name, flush=True)


def crashes(out, wait=0):
    """The system's own reports of our crashes: kept beside the pictures, the reason and the place printed."""
    folder = Path.home() / "Library/Logs/DiagnosticReports"
    end = time.monotonic() + wait
    while True:
        reports = sorted(folder.glob("Telenok*.ips")) if folder.is_dir() else []
        if reports or time.monotonic() > end:
            break
        time.sleep(2)
    for one in reports:
        if (out / one.name).exists():
            continue
        shutil.copy(one, out / one.name)
        try:
            report = json.loads(one.read_text(encoding="utf-8").split("\n", 1)[1])
            print("CRASH", one.name, report.get("exception"), report.get("termination"), report.get("asi"), flush=True)
            images = report["usedImages"]
            for frame in report["threads"][report["faultingThread"]]["frames"][:25]:
                print("  ", images[frame["imageIndex"]].get("name"), frame.get("symbol") or frame["imageOffset"],
                      frame.get("sourceFile", ""), frame.get("sourceLine", ""), flush=True)
        except (ValueError, KeyError, IndexError) as error:
            print("CRASH", one.name, "not read", repr(error), flush=True)
    return len(reports)


def find(*texts):
    return subprocess.run([str(Path(os.environ["RUNNER_TEMP"]) / "find-text"), *texts], capture_output=True, text=True,
                          check=False).stdout.split()


def click(*texts):
    """Click on a text seen on the screen."""
    found = find(*texts)
    print("click", texts, found, flush=True)
    if found:
        subprocess.run(["cliclick", "c:%s,%s" % tuple(found)], check=False)
    return bool(found)


def script(text):
    done = subprocess.run(["osascript", "-e", text], capture_output=True, text=True, check=False)
    if done.returncode:
        print("osascript:", done.stderr.strip()[:200], flush=True)
    return done.stdout.strip()


async def run(app, scheme, prime, russian, out, name):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    text = prime.read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log = (out / (name + "-server.log")).open("w")
    telegram = Telegram(
        scheme.read_text(encoding="utf-8"), prime, lambda: [],
        lambda line: print(line, file=log, flush=True), russian=strings(russian))
    for one in ADDRESSES:
        subprocess.run(["sudo", "ifconfig", "lo0", "alias", one, "255.255.255.255"], check=True)
    server = await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    fresh_mac(name)
    target = Path(os.environ["RUNNER_TEMP"]) / ("stand-" + name) / app.name
    target.parent.mkdir(parents=True)
    with_key(app, telegram.pem, target)
    binary = next(one for one in (target / "Contents/MacOS").iterdir() if one.name in ("Telenok", "Telegram"))
    app_log = (out / (name + "-app.log")).open("w")
    process = None
    entered = opened = False

    def start():
        nonlocal process
        if process:
            process.terminate()
            try:
                process.wait(8)
            except subprocess.TimeoutExpired:
                process.kill()
        process = subprocess.Popen([str(binary), "-AppleLanguages", "(ru)", "-AppleLocale", "ru_RU"],
                                   stdout=app_log, stderr=subprocess.STDOUT, env={**os.environ, "TELENOK_TRACE": "1"})

    async def window(what):
        return await asyncio.to_thread(script, 'tell application "System Events" to tell (first process whose unix id '
                                       "is %d) to %s" % (process.pid, what))

    async def shot(what):
        await asyncio.to_thread(subprocess.run, ["screencapture", "-x", str(out / ("%s-%s.png" % (name, what)))])
        # The version as the system wrote it down when this very process started.
        told = await asyncio.to_thread(subprocess.run, ["lsappinfo", "info", str(process.pid)], capture_output=True, text=True)
        build = re.search(r'Version="([^"]+)"', told.stdout)
        path = re.search(r'bundle path="([^"]+)"', told.stdout)
        short = await asyncio.to_thread(subprocess.run, ["defaults", "read", (path[1] if path else "") + "/Contents/Info",
                                        "CFBundleShortVersionString"], capture_output=True, text=True)
        line = "%s-%s.png %s build %s" % (name, what, short.stdout.strip() or "?", build[1] if build else "?")
        print("version", line, flush=True)
        with (out / "versions.txt").open("a") as versions:
            print(line, file=versions)

    async def dark(on):
        await asyncio.to_thread(script, 'tell application "System Events" to tell appearance preferences to set dark mode to %s'
                                % ("true" if on else "false"))
        await asyncio.sleep(5)

    async def russian_chosen():
        """The offer of a language, over everything, comes when it comes: now or after a restart."""
        for _ in range(3):
            row = await asyncio.to_thread(find, "Русский")
            if not row:
                return
            print(name, "the offer of a language", row, flush=True)
            subprocess.run(["cliclick", "c:%s,%s" % tuple(row)], check=False)
            await asyncio.sleep(1)
            # The button is not always read, white on blue: it stands at the same place under the row in both versions.
            if not await asyncio.to_thread(click, "OK", "ОК"):
                subprocess.run(["cliclick", "c:%d,%d" % (int(row[0]) + 87, int(row[1]) + 105)], check=False)
            await asyncio.sleep(6)

    def count(what):
        return subprocess.run([str(Path(os.environ["RUNNER_TEMP"]) / "circles"), str(out / ("%s-%s.png" % (name, what))),
                               *(() if name.startswith(("native", "store")) else ("185", "54"))],  # Our rows are lower.
                              capture_output=True, text=True, check=False).stdout.strip()

    async def look(kind):
        """The list and an open chat, in an app started in this look: a change on the go leaves traces on a runner."""
        await asyncio.to_thread(start)
        await asyncio.sleep(9)
        await window("set frontmost to true")
        await window("set position of window 1 to {220, 60}")
        await window("set size of window 1 to {1160, 730}")
        await asyncio.sleep(3)
        place = await window("get (position of window 1) & (size of window 1)")
        print(name, kind, "window", place, flush=True)
        await russian_chosen()
        for attempt in range(4):
            if len(place.split(", ")) != 4 or not await asyncio.to_thread(find, *TIPS):
                break
            x, y, wide, _ = map(int, place.split(", "))
            down = 98 if attempt % 2 else 32  # Lower when a strip is over the window's contents.
            print(name, kind, "closing a tip", down, flush=True)
            subprocess.run(["cliclick", "c:%d,%d" % (x + wide - 32, y + down)], check=False)
            await asyncio.sleep(2)
        subprocess.run(["cliclick", "m:5,500"], check=False)
        await asyncio.sleep(3)
        await shot("list-" + kind)
        circles = count("list-" + kind)
        print(name, kind, "circles", circles or "not counted", flush=True)
        if "-" in circles[1:]:  # Late or lost?
            await asyncio.sleep(10)
            await shot("list-%s-later" % kind)
            print(name, kind, "circles in 10 s", count("list-%s-later" % kind), flush=True)
        done = await asyncio.to_thread(click, "Лена")
        await asyncio.sleep(4)
        subprocess.run(["cliclick", "m:5,500"], check=False)
        await asyncio.sleep(2)
        await shot("chat-" + kind)
        print(name, kind, "circles beside the chat", count("chat-" + kind), flush=True)
        return done

    async def press(step, *texts):
        """A row of the settings: looked for down the list too. The picture after it tells whether it was the right one."""
        for down in range(4):
            if await asyncio.to_thread(click, *texts):
                await asyncio.sleep(3)
                await shot("switch-" + step)
                return True
            subprocess.run(["cliclick", "m:%d,400" % (370 if step.startswith("open") else 950)], check=False)
            await asyncio.to_thread(subprocess.run, [str(Path(os.environ["RUNNER_TEMP"]) / "scroll-down")])
            await asyncio.sleep(2)
        print(name, "NOT FOUND", step, texts, flush=True)
        await shot("switch-%s-not-found" % step)
        return False

    async def switches():
        """What a person turns on and off by hand: the tails of messages. The saving mode is opened too."""
        subprocess.run(["cliclick", "c:454,750"], check=False)  # The account on the bar under the list.
        await asyncio.sleep(4)
        await shot("switch-settings")
        done = await press("open-appearance", "Оформление", "Внешний вид")
        done = await press("tails-off", "Хвостики у сообщений") and done
        subprocess.run(["cliclick", "c:362,750"], check=False)  # The chats.
        await asyncio.sleep(3)
        await asyncio.to_thread(click, "Лена")
        await asyncio.sleep(4)
        await shot("switch-tails-chat")
        subprocess.run(["cliclick", "c:454,750"], check=False)
        await asyncio.sleep(4)
        done = await press("open-general", "Основные", "Общие") and done
        done = await press("saving", "Режим энергосбережения", "Энергосбережение") and done
        # The flat grey is there instead of the glass, so the glass has no switch: the list is read, the row is not in it.
        if not await asyncio.to_thread(find, "Анимации в меню"):
            print(name, "NOT FOUND the list of the saving mode", flush=True)
            done = False
        elif await asyncio.to_thread(find, "Стекло Telegram"):
            print(name, "THE SWITCH OF THE GLASS IS BACK", flush=True)
            done = False
        subprocess.run(["cliclick", "c:362,750"], check=False)
        await asyncio.sleep(3)
        await asyncio.to_thread(click, "Лена")
        await asyncio.sleep(4)
        await shot("switch-chat-again")
        print(name, "switches", "found" if done else "NOT ALL FOUND", flush=True)
        return done

    try:
        start()
        end = time.monotonic() + 90
        while time.monotonic() < end and process.poll() is None:
            if any(one["event"] == "entered" for one in telegram.events):
                break
            await asyncio.sleep(1)
        entered = any(one["event"] == "entered" for one in telegram.events)
        print(name, "entered" if entered else "NOT ENTERED", "app", process.poll(), flush=True)
        if not entered:
            files = subprocess.run(["lsof", "-n", "-P", "-p", str(process.pid)], capture_output=True, text=True, check=False)
            for line in files.stdout.splitlines():
                if re.search(r"\.dylib|/Contents/|TCP", line) and "/System/" not in line and "/usr/lib/" not in line:
                    print(name, "open", line[-200:], flush=True)
        await asyncio.sleep(12)
        await window("set frontmost to true")
        await shot("start")
        await russian_chosen()
        opened = await look("light")
        # A circle lost for good: that picture stays as "-lost", the look is taken again and the log says so.
        if "-" in count("list-light")[1:] + count("chat-light")[1:]:
            print(name, "LOST A CIRCLE, light again", flush=True)
            for kind in ("list-light", "chat-light"):
                (out / ("%s-%s.png" % (name, kind))).rename(out / ("%s-%s-lost.png" % (name, kind)))
            opened = await look("light")
        await dark(True)
        opened = await look("dark") and opened
        await dark(False)
        if name == "telenok":
            await look("light-switches")
            opened = await switches() and opened
        if name.startswith("store"):  # 13.3.0's first light start had a strip over its contents, the next one none.
            for kind in ("list-light", "chat-light"):
                (out / ("%s-%s.png" % (name, kind))).rename(out / ("%s-%s-first.png" % (name, kind)))
            opened = await look("light") and opened
    finally:
        print(name, "unanswered", telegram.unanswered, flush=True)
        crashes(out, 20 if process.poll() is not None else 0)
        process.kill()
        server.close()
    return 0 if entered and opened else 1


if __name__ == "__main__":
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    sys.exit(asyncio.run(run(*map(Path, sys.argv[1:6]), sys.argv[6])))
