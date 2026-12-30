#!/usr/bin/env python3
"""Chats in a Mac app without anybody's account: the stand's server stands in for Telegram on the runner itself.

usage: run.py <App.app> <api.tl of the app's layer> <mtproto_dh_utils.cpp> <ru.strings of macos> <out dir> <name>

The server and its invented chats come from the showcase. A copy of the app gets the run's own public key in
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
import telenok_stand_server  # noqa: E402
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
    checks_device = countries_wait = russia = codes = False
    CODE = "22222"

    def on_help_getCountriesList(self, session, query):
        """The sign-in's check has it after the number is typed, as on a slow network."""
        self.event("countries", given=not self.countries_wait, russia=self.russia)
        if self.countries_wait:
            raise telenok_stand_server.RpcError("NOT_YET")
        code = {"_": "help.countryCode", "country_code": "999", "patterns": ["XX XXX XXX"]}
        countries = [{"_": "help.country", "iso2": "FT", "default_name": "Test", "country_codes": [code]}]
        if self.russia:
            countries.append({"_": "help.country", "iso2": "RU", "default_name": "Russia", "country_codes": [
                {"_": "help.countryCode", "country_code": "7", "patterns": ["XXX XXX XX XX"]}]})
            countries.append({"_": "help.country", "iso2": "GB", "default_name": "United Kingdom", "country_codes": [
                {"_": "help.countryCode", "country_code": "44", "patterns": ["XXXX XXXXXX"]}]})
            countries.append({"_": "help.country", "iso2": "DK", "default_name": "Denmark", "country_codes": [
                {"_": "help.countryCode", "country_code": "45", "patterns": ["XXXX XXXX"]}]})
        return {"_": "help.countriesList", "hash": 1, "countries": countries}

    def on_auth_sendCode(self, session, query):
        """Telegram may ask for a check of the device before it sends a code. No Mac client passes it."""
        if self.codes:  # An ordinary sign-in: a code comes to the person's other devices.
            self.event("number", number=query["phone_number"])
            return {"_": "auth.sentCode", "type": {"_": "auth.sentCodeTypeApp", "length": len(self.CODE)}, "phone_code_hash": "stand"}
        if not self.checks_device:
            return super().on_auth_sendCode(session, query)
        self.event("number", number=query["phone_number"])
        raise self.check("signup")

    def on_auth_signIn(self, session, query):
        self.event("code", number=query["phone_number"], right=query.get("phone_code") == self.CODE)
        if not self.codes or query.get("phone_code") != self.CODE:
            raise telenok_stand_server.RpcError("PHONE_CODE_INVALID")
        person = session.key.permanent.person = self.people[0]
        self.event("entered", person=person)
        return {"_": "auth.authorization", "user": self.user(person, person)}

    @staticmethod
    def check(method):
        error = telenok_stand_server.RpcError("RECAPTCHA_CHECK_%s__stand" % method)
        error.code = 403
        return error

    def on_auth_exportLoginToken(self, session, query):
        """A code that lives ten seconds: the app comes for the next one, and enters when somebody has scanned it."""
        result = super().on_auth_exportLoginToken(session, query)
        return {**result, "expires": int(time.time()) + 10} if self.checks_device and "expires" in result else result

    def ordinary(self, name):
        """After the sign-in Telegram may ask for the same check on any request: that one fails, the others go on."""
        self.unanswered[name] = self.unanswered.get(name, 0) + 1
        raise self.check("ordinary") if self.checks_device else telenok_stand_server.RpcError("STAND_NOT_SUPPORTED")

    def on_messages_getDefaultHistoryTTL(self, session, query):
        self.ordinary("messages.getDefaultHistoryTTL")

    def on_account_getThemes(self, session, query):
        self.ordinary("account.getThemes")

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
        return subprocess.run([str(Path(os.environ["RUNNER_TEMP"]) / "circles"), str(out / ("%s-%s.png" % (name, what)))],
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
        subprocess.run(["cliclick", "c:333,742"], check=False)  # The chats.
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
        subprocess.run(["cliclick", "c:333,742"], check=False)
        await asyncio.sleep(3)
        await asyncio.to_thread(click, "Лена")
        await asyncio.sleep(4)
        await shot("switch-chat-again")
        print(name, "switches", "found" if done else "NOT ALL FOUND", flush=True)
        return done

    async def number_page():
        start()
        for _ in range(12):
            await asyncio.sleep(5)
            await window("set frontmost to true")
            if await asyncio.to_thread(click, "Вход по номеру телефона"):
                break
        await asyncio.sleep(5)

    async def early():
        """A number of a real country typed while the server has no list of countries yet; nothing is sent. The +999 of the
        other check says nothing of it: that country is inside the app."""
        async def read():
            text = " ".join(await asyncio.to_thread(find, "--all"))
            return "79121234567" in re.sub(r"\D", "", text), bool(re.search("Росси|Russia", text)), text

        def lists(given):
            return sum(one["event"] == "countries" and one["given"] is given for one in telegram.events)

        telegram.russia = telegram.countries_wait = True
        await number_page()
        subprocess.run(["cliclick", "-w", "80", "t:79121234567"], check=False)
        await asyncio.sleep(2)
        await shot("early")
        before, asked, none = await read(), lists(False), lists(True) == 0
        telegram.countries_wait = False
        for _ in range(20):
            await asyncio.sleep(1)
            if lists(True):
                break
        await asyncio.sleep(3)
        await shot("early-countries")
        after = await read()
        good = asked > 0 and none and before[0] and not before[1] and lists(True) > 0 and after[0] and after[1]
        print(name, "early", "ok" if good else "WRONG", "| refused before", asked, "| none given before", none, "| digits, country before", before[:2],
              "| given after", lists(True), "| digits, country after", after[:2], flush=True)
        if not good:
            print("   before:", before[2][:400], "\n   after:", after[2][:400], flush=True)
        # The next check starts from nothing: with Russia known the field would open with +7.
        process.terminate()
        await asyncio.to_thread(process.wait)
        await asyncio.to_thread(fresh_mac, name + "-again")
        telegram.russia = False
        return good

    async def by_number():
        """The ordinary sign-in by a number and a code, the number given in several ways; the numbers and the code are the stand's."""
        telegram.russia = telegram.codes = True
        telegram.waiting, good = [], True
        # A number from 8 is typed; the others are pasted over a number that is there already, "beside" with the cursor after it, "part" over some digits in its middle.
        for way, given, wanted in (("typed", "89121234567", "79121234567"), ("plus", "+44 7911 123456", "447911123456"), ("zeros", "0044 7911 123456", "447911123456"),
                                   ("short", "+45 12 34 56 78", "4512345678"), ("beside", "tel:+45 12 34 56 78", "4512345678"), ("part", "0045 12 34 56 78", "4512345678")):
            del telegram.events[:]
            await number_page()
            subprocess.run(["cliclick", "-w", "80", "t:" + (given if way == "typed" else "9121234567")], check=False)
            await asyncio.sleep(2)
            if way != "typed":
                subprocess.run(["pbcopy"], input=given.encode(), check=False)
                if way == "part":
                    await asyncio.to_thread(script, 'tell application "System Events"\nrepeat 3 times\nkey code 123\nend repeat\nrepeat 4 times\nkey code 123 using shift down\nend repeat\nend tell')
                    await asyncio.sleep(1)
                    await shot(way + "-chosen")
                for key in "v" if way in ("beside", "part") else "av":
                    await asyncio.to_thread(script, 'tell application "System Events" to keystroke "%s" using command down' % key)
                    await asyncio.sleep(2)
            await shot(way + "-number")
            for _ in range(2):  # The number, then the app's own question whether it is right.
                await asyncio.to_thread(script, 'tell application "System Events" to key code 36')
                await asyncio.sleep(3)
            await shot(way + "-code")
            subprocess.run(["cliclick", "-w", "80", "t:" + telegram.CODE], check=False)
            for _ in range(20):
                await asyncio.sleep(1)
                if any(one["event"] == "entered" for one in telegram.events):
                    break
            await asyncio.sleep(8)
            await shot(way + "-entered")
            heard = [re.sub(r"\D", "", one["number"]) for one in telegram.events if one["event"] == "number"]
            codes = [one["right"] for one in telegram.events if one["event"] == "code"]
            await russian_chosen()
            opened = await look(way)
            right = heard == [wanted] and codes == [True] and bool(opened) and process.poll() is None
            print(name, way, "ok" if right else "WRONG", "| number", heard, "| code", codes, "| chats", opened, "| app", process.poll(), flush=True)
            good = good and right
            process.terminate()
            await asyncio.to_thread(process.wait)
            await asyncio.to_thread(fresh_mac, "%s-%s" % (name, way))
        return good

    async def sign_in():
        """The number is refused for a check of the device: the app says what works, and the QR code is one click away."""
        early_ok = await early()
        await number_page()
        await shot("number")
        # An invented number, and only this machine's server hears it: Telegram's addresses and key are the stand's here.
        subprocess.run(["cliclick", "-w", "80", "t:9990001122"], check=False)
        await asyncio.sleep(2)
        await shot("typed")
        for step in ("asked", "sent"):  # The number, then the app's own question whether it is right.
            await asyncio.to_thread(script, 'tell application "System Events" to key code 36')
            await asyncio.sleep(3)
            await shot(step)
        heard = any(one["event"] == "number" for one in telegram.events)
        told = await asyncio.to_thread(find, "Не получилось. Войдите по QR-коду с телефона")  # At once, "sent" is three seconds after the click.
        await asyncio.sleep(24)  # The app itself used to wait 20 s for the check and to say that the server is unavailable.
        await shot("refused")
        silent = await asyncio.to_thread(find, "Сервер недоступен")
        asked = sum(one["event"] == "number" for one in telegram.events)
        pressed = await asyncio.to_thread(click, "Вход по QR-коду")
        await asyncio.sleep(6)
        await shot("qr")
        back = await asyncio.to_thread(find, "Вход по номеру телефона")
        print(name, "number heard", heard, asked, "| told", told, "| unavailable", silent, "| pressed", pressed, "| QR page", back, flush=True)
        if not (heard and asked == 1 and told and not silent and pressed and back):
            return False
        telegram.waiting = list(telegram.people)  # Somebody scans the code.
        end = time.monotonic() + 40
        while time.monotonic() < end and not any(one["event"] == "entered" for one in telegram.events):
            await asyncio.sleep(1)
        entered = any(one["event"] == "entered" for one in telegram.events)
        await asyncio.sleep(12)
        await shot("entered")
        await russian_chosen()
        opened = await look("checked")
        again = {one: telegram.unanswered.get(one, 0) for one in ("messages.getDefaultHistoryTTL", "account.getThemes")}
        print(name, "entered by the code", entered, "| chats", opened, "| app", process.poll(), "| refused after it", again, flush=True)
        # Without the check the same requests come 50 to 90 times in three starts.
        return bool(early_ok and entered and opened and process.poll() is None and any(again.values()) and max(again.values()) < 150)

    try:
        if name == "number":
            entered = opened = await by_number()
            return 0 if opened else 1
        if name == "signin":
            telegram.checks_device = telegram.countries_wait = True
            telegram.waiting = []
            entered = opened = await sign_in()
            return 0 if opened else 1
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
