#!/usr/bin/env python3
"""One large picture of a stored Windows build in Russian or, with SHOWCASE_LANGUAGE=en, in English, with the stand's server as Telegram.

usage: telenok-win-showcase.py <Telenok.exe> <sources> <work folder> <out dir> <strings of the language>
"""
import asyncio
import ctypes
from ctypes import wintypes
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import telenok_stand_showcase  # noqa: E402

ENGLISH = telenok_stand_showcase.LANGUAGE == "en"
WHOM = telenok_stand_showcase.NAMES[1000002]
CHATS = tuple(one + "," for one in ("Лена", "Аня", "Папа", "Костя", "Марина", "Игорь", "Соня", "Тимур", "Бабушка", "Олег", "Даша", "Миша", "Вера", "Гриша", "Ника"))


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def larger_screen():
    """1920x1080 when the machine's screen can."""
    script = ("Set-DisplayResolution -Width 1920 -Height 1080 -Force; Set-Culture " + ("en-US" if ENGLISH else "ru-RU"))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=False, timeout=60)
    time.sleep(3)
    user = ctypes.windll.user32
    user.SetProcessDPIAware()
    return user.GetSystemMetrics(0), user.GetSystemMetrics(1)


def usual_desktop(out):
    """The wallpaper of Windows, its taskbar and a window of files, as on anybody's screen."""
    from PIL import ImageGrab
    from pywinauto import Desktop
    user = ctypes.windll.user32
    found = [one for one in (Path(r"C:\Windows\Web\Wallpaper\Windows\img0.jpg"),
                             *Path(r"C:\Windows\Web").rglob("*.jpg")) if one.exists()]
    print("wallpapers", [str(one) for one in found][:8], flush=True)
    if found:
        subprocess.run(["reg", "add", r"HKCU\Control Panel\Desktop", "/v", "WallpaperStyle", "/d", "10", "/f"], check=False)
        user.SystemParametersInfoW(20, 0, str(found[0]), 3)
    for title in ("Virtual Memory", "Performance Options", "System Properties"):  # One over another.
        for window in Desktop(backend="win32").windows(title=title):
            user.PostMessageW(wintypes.HWND(window.handle), 0x10, 0, 0)
            time.sleep(1)
    for window in Desktop(backend="win32").windows():  # The runner's own console and what greets on the server.
        if window.is_visible() and window.window_text() and window.class_name() not in ("Shell_TrayWnd", "Progman"):
            print("window", window.class_name(), window.window_text()[:60], flush=True)
            if window.window_text() == "System Properties":
                user.PostMessageW(wintypes.HWND(window.handle), 0x10, 0, 0)
            else:
                user.ShowWindow(wintypes.HWND(window.handle), 6)
    for folder in (Path(r"C:\Users\Public\Desktop"), Path.home() / "Desktop"):
        for link in folder.glob("*.lnk"):
            if link.stem.startswith(("R ", "Firefox")):
                link.unlink()
    subprocess.Popen(["explorer.exe", r"C:\Users\Public"])
    time.sleep(6)
    for window in Desktop(backend="win32").windows(class_name="CabinetWClass"):
        user.SetWindowPos(wintypes.HWND(window.handle), 0, 1120, 90, 700, 560, 0x0004)
    user.SetCursorPos(1910, 700)
    time.sleep(2)
    ImageGrab.grab().save(out / "desktop.png")
    if found:
        from PIL import Image
        Image.open(found[0]).resize((1920, 1200)).crop((0, 60, 1920, 1140)).save(out / "wallpaper.png")


def notices(path):
    """Three notices as the server sends them, for TELENOK_NOTICE_FIXTURE: with a button, urgent, one that stays."""
    now = int(time.time())

    def one(name, priority, style, icon, dismissible, ru, en, button=None):
        return {"id": name, "priority": priority, "style": style, "icon": icon, "dismissible": dismissible,
                "starts_at": now - 60, "ends_at": now + 86400, "action": "https://telenok.me/",
                "ru": dict(zip(("title", "text"), ru)), "en": dict(zip(("title", "text"), en)),
                **({"button": dict(zip(("ru", "en"), button))} if button else {}),
                "targeting": {"platforms": ["desktop"], "audience_percent": 100}}
    path.write_text(json.dumps({"format": 2, "version": 1, "notices": [
        one("first", 3, "important", {"kind": "symbol", "value": "megaphone.fill"}, True,
            ("Вышла новая версия", "Звонки соединяются быстрее, а чаты открываются сразу"),
            ("A new version is out", "Calls connect faster, and chats open at once"), ("Обновить", "Update")),
        one("second", 2, "critical", {"kind": "symbol", "value": "bell.fill"}, True,
            ("Сегодня возможны перебои", "Мы уже чиним"), ("Expect interruptions today", "We are fixing it")),
        one("third", 1, "info", {"kind": "emoji", "value": "\U0001F389"}, False,
            ("С наступающим!", "Эту плашку закрыть нельзя"), ("Happy New Year!", "This one cannot be closed"),
            ("Подробнее", "More"))]}), encoding="utf-8")


class Again:
    """The app after its own restart is another process."""

    def __init__(self, pid):
        self.pid = pid

    @staticmethod
    def poll():
        return None


async def run(exe, sources, folder, out, russian):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    enter, stand = load("telenok-win-enter"), load("telenok-call-window")
    folder.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    text = (sources / "Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp").read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    telegram = telenok_stand_showcase.Telegram(
        (sources / "Telegram/SourceFiles/mtproto/scheme/api.tl").read_text(encoding="utf-8"), prime, lambda: [],
        lambda line: print("server:", line, flush=True), russian=telenok_stand_showcase.strings(russian))
    await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    width, height = await asyncio.to_thread(larger_screen)
    print("screen %dx%d" % (width, height), flush=True)
    large = width >= 1600
    desktop, store = (os.environ.get("SHOWCASE") == one for one in ("desktop", "store"))
    usual_size = os.environ.get("SHOWCASE") == "notices" and os.environ["BAR_SCALE"] == "100"
    unit = 1.5 if large and not desktop and not usual_size else 1
    if desktop or store:
        await asyncio.to_thread(usual_desktop, out)

    app = folder / "Telenok.exe"
    stand.with_key(exe, sources, telegram.pem, app)
    data = folder / "data"
    data.mkdir()
    if os.environ.get("SHOWCASE") == "notices":
        notices(folder / "notices.json")
        os.environ["TELENOK_NOTICE_FIXTURE"] = str(folder / "notices.json")
        usual = telegram.user
        telegram.user = lambda person, viewer: {**usual(person, viewer), **(
            {"status": {"_": "userStatusOffline", "was_online": int(time.time()) - 7200}} if person != viewer and
            person in telegram.people else {})}

    def start(work):
        work.mkdir(exist_ok=True)
        return subprocess.Popen([str(app), "-noupdate", "-scale", os.environ["BAR_SCALE"], "-workdir", str(work)])

    if os.environ.get("SHOWCASE") == "screens":
        import telenok_stand_screens
        telenok_stand_screens.prepare(telegram)
    process = start(data)
    screen = enter.Screen(process, out)

    async def press(*texts, seconds=40):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            place = await asyncio.to_thread(screen.place, *texts)
            if place:
                # A list takes a row only after the mouse has moved over it, a jump is not enough.
                ctypes.windll.user32.SetCursorPos(place[0] - 4, place[1] - 2)
                await asyncio.sleep(0.1)
                ctypes.windll.user32.SetCursorPos(place[0], place[1])
                await asyncio.sleep(0.1)
                await asyncio.to_thread(screen.click, place)
                await asyncio.sleep(3)
                return
            if screen.process.poll() is not None:
                raise enter.Failed("the app ended with %s" % process.returncode)
            await asyncio.sleep(0.3)
        raise enter.Failed("the app does not show %s" % " / ".join(texts))

    async def away():
        ctypes.windll.user32.SetCursorPos(width - 5, height // 2)
        await asyncio.sleep(1.5)

    async def end_of_list(name):
        """The list scrolled to its last chat, and back."""
        box = (await asyncio.to_thread(screen.window)).rectangle()
        user = ctypes.windll.user32
        user.SetCursorPos(box.left + 150, box.top + 400)
        for step in (-120, 120):
            for _ in range(12):
                user.mouse_event(0x0800, 0, 0, ctypes.c_uint32(step).value, 0)
                await asyncio.sleep(0.1)
            if step < 0:
                await away()
                await asyncio.to_thread(screen.shot, name)
                user.SetCursorPos(box.left + 150, box.top + 400)

    async def for_store(name):
        """The app's window as it is on this screen, over the wallpaper of Windows, for the page in Store."""
        from PIL import Image, ImageFilter, ImageGrab
        box = (await asyncio.to_thread(screen.window)).rectangle()
        window = ImageGrab.grab(bbox=(box.left, box.top, box.right, box.bottom))
        picture = Image.open(out / "wallpaper.png").convert("RGB")
        place = ((picture.width - window.width) // 2, (picture.height - window.height) // 2)
        shadow = Image.new("L", picture.size)
        shadow.paste(110, (place[0], place[1] + 12, place[0] + window.width, place[1] + 12 + window.height))
        picture.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(24)))
        picture.paste(window, place)
        picture.save(out / ("store-%s.png" % name))

    async def store_pictures():
        await away()
        await for_store("1-dark")
        await chat_settings()
        await for_store("3-look")
        await asyncio.to_thread(screen.keys, "{ESC}")
        await asyncio.to_thread(screen.keys, "{ESC}")
        await asyncio.sleep(1)
        await night()
        await press(WHOM)
        await away()
        await for_store("2-light")

    async def night():
        """Day becomes night or the other way round: the button in the main menu."""
        box = (await asyncio.to_thread(screen.window)).rectangle()
        await asyncio.to_thread(screen.click, (box.left + int(24 * unit), box.top + int(47 * unit)))
        await asyncio.sleep(2)
        await asyncio.to_thread(screen.shot, "menu")
        await press(telegram.russian["lng_menu_night_mode"]["value"], "Night Mode", seconds=15)
        off = telegram.russian["lng_settings_auto_night_disable"]["value"]
        if await asyncio.to_thread(screen.place, off):  # The night has followed the system.
            await asyncio.to_thread(screen.shot, "night-question")
            await press(off)
        await asyncio.to_thread(screen.keys, "{ESC}")
        await away()

    async def chat_settings():
        await press(*(("Profile", "Settings") if ENGLISH else ("Профиль", "Настройки")), seconds=15)
        await press(telegram.russian["lng_settings_section_chat_settings"]["value"], seconds=15)
        await away()

    async def bar(window):
        """The bar in windows of any width: whole, with its count, and the last chat stops above it."""
        user, scale, bad = ctypes.windll.user32, int(os.environ["BAR_SCALE"]) / 100, []

        async def look(name, wanted):
            for end in (False, True):
                box = (await asyncio.to_thread(screen.window)).rectangle()
                user.SetCursorPos(box.left + int(100 * scale), box.top + int(300 * scale))
                for _ in range(25):
                    user.mouse_event(0x0800, 0, 0, ctypes.c_uint32(-120 if end else 120).value, 0)
                    await asyncio.sleep(0.05)
                user.SetCursorPos(width - 5, height // 2)
                await asyncio.sleep(1.5)
                what = name + ("-end" if end else "-top")
                await asyncio.to_thread(screen.shot, what)
                nodes = await asyncio.to_thread(lambda: list(screen.nodes()))
                keys = {title: one for text, one in nodes for title in ("Звонки", "Чаты", "Профиль") if text.strip() == title}
                rows = [(text.split(",")[0], one) for text, one in nodes if text.startswith(CHATS)]
                print("LOOK", what, "window", (box.left, box.top, box.right, box.bottom), flush=True)
                for title, one in [*keys.items(), *rows[-3:]]:
                    print("   ", title, (one.left, one.top, one.right, one.bottom), flush=True)
                if bool(keys) != wanted or (wanted and len(keys) != 3):
                    bad.append(what + ": the bar's keys are %s" % sorted(keys))
                elif keys:
                    if any(one.left < box.left or one.right > box.right or one.bottom > box.bottom for one in keys.values()):
                        bad.append(what + ": a key is cut")
                    top = min(one.top for one in keys.values())
                    if end and (not rows or max(one.bottom for _, one in rows) > top):
                        bad.append(what + ": the last chat is under the bar, or no chats are named")

        async def size(wide, high):
            handle = wintypes.HWND((await asyncio.to_thread(screen.window)).handle)
            user.SetWindowPos(handle, 0, 100, 60, int(wide * scale), int(high * scale), 0x0004)
            await asyncio.sleep(2)

        await size(660, 600)
        await look("two-columns", True)
        await size(380, 600)
        await look("one-column", True)
        await size(380, 480)
        await look("smallest", True)
        await size(1000, 600)
        await look("wide", True)
        print("BAR, %s %%: %s" % (os.environ["BAR_SCALE"], bad or "all is right"), flush=True)
        return 1 if bad else 0

    async def noticed():
        """The server's notices over the chats, the line after a refused call, the invitation among attachments."""
        from PIL import ImageGrab, ImageChops
        user, scale, bad = ctypes.windll.user32, int(os.environ["BAR_SCALE"]) / 100, []

        async def named(*texts):
            nodes = await asyncio.to_thread(lambda: list(screen.nodes()))
            return next((one for text, one in nodes for wanted in texts if wanted.lower() in text.lower()), None)

        async def expect(wanted, *texts):
            if bool(await named(*texts)) != wanted:
                bad.append(("no " if wanted else "still there: ") + texts[0])

        async def shot(name):
            await asyncio.to_thread(screen.shot, name)
            print("NODES", name, [text[:70].replace("\n", " | ") for text, _ in await asyncio.to_thread(
                lambda: list(screen.nodes()))][:70], flush=True)

        def in_call(*texts):
            """The call has a window of its own, with its big buttons at the bottom."""
            main, found = screen.window().handle, []
            for window in screen.desktop.windows(process=screen.process.pid):
                if window.handle == main or not window.is_visible():
                    continue
                box = window.rectangle()
                for one in window.descendants():
                    name = (one.window_text() or "").strip()
                    print("CALL", name[:60], one.rectangle(), flush=True)
                    if name in texts:
                        found.append(one.rectangle())
                if not found and box.width() > 400 * scale:  # Nothing is named: right of the middle one.
                    return (box.left + box.right) // 2 + int(68 * scale), box.bottom - int(53 * scale)
            if not found:
                return None
            # The words under the button have the same name and take no press: the round part is what is pressed.
            button = max(found, key=lambda one: one.height())
            return (button.left + button.right) // 2, button.top + int(34 * scale)

        async def close():
            """The cross at the right end of the card, which is right above the first chat."""
            row = await named(WHOM + ",", *CHATS)
            if not row:
                bad.append("no chats are named")
                return
            area = (row.left, row.top - int(60 * scale), row.right, row.top)
            before = await asyncio.to_thread(ImageGrab.grab, area)
            for up in (30, 42, 22, 54):
                user.SetCursorPos(row.right - int(18 * scale), row.top - int(up * scale))
                await asyncio.sleep(0.3)
                await asyncio.to_thread(screen.click, (row.right - int(18 * scale), row.top - int(up * scale)))
                await away()
                if ImageChops.difference(before, await asyncio.to_thread(ImageGrab.grab, area)).getbbox():
                    print("closed with a press %d above the list" % up, flush=True)
                    return
            bad.append("a notice does not close")

        await away()
        await shot("notice-important")
        await close()
        await shot("notice-critical")
        await close()
        await shot("notice-info")
        await night()
        await shot("notice-info-light")
        await press(WHOM)
        await away()
        await shot("chat-before")
        telegram.refusal = "PARTICIPANT_VERSION_OUTDATED"
        await press(telegram.russian["lng_profile_action_short_call"]["value"], "Call", seconds=15)
        await shot("call-question")
        place = await asyncio.to_thread(in_call, telegram.russian["lng_call_start"]["value"], "Start Call")
        if not place:
            raise enter.Failed("no button that starts the call")
        user.SetCursorPos(place[0] - 4, place[1] - 2)
        await asyncio.sleep(0.2)
        await asyncio.to_thread(screen.click, place)
        end = time.monotonic() + 20
        while not any(one["event"] == "refused" for one in telegram.events):
            if time.monotonic() > end:
                raise enter.Failed("the call was not refused")
            await asyncio.sleep(0.3)
        await asyncio.sleep(4)
        await shot("invitation")
        await press(*(("Cancel",) if ENGLISH else ("Отмена",)), seconds=15)
        await asyncio.sleep(5)
        await away()
        await shot("line")
        place = await asyncio.to_thread(screen.place, telegram.russian["lng_attach"]["value"], "Add attachment")
        if place:
            for shift in (0, 2, -1):  # The menu comes under the mouse, a press chooses a file at once.
                user.SetCursorPos(place[0] + shift, place[1])
                await asyncio.sleep(0.7)
            await shot("attach")
            await expect(True, *(("Invite a Friend",) if ENGLISH else ("Пригласить друга",)))
            await expect(False, *(("Money",) if ENGLISH else ("Деньги",)))  # No wallet in Telenok.
        else:
            bad.append("no button of attachments")
        await away()

        async def sent(name, since):
            end = time.monotonic() + 20
            while time.monotonic() < end:
                events = [one for one in telegram.events[since:] if one["event"] == "invitation sent"]
                if events:
                    asked = [one["query"] for one in telegram.events[since:] if one["event"] == "invitation asked"]
                    await asyncio.sleep(3)
                    count = sum(one["event"] == "invitation sent" for one in telegram.events[since:])
                    print("SENT", name, count, asked, events[0], flush=True)
                    wanted = "invite-app en" if ENGLISH else "invite-app ru"
                    if count != 1 or asked != [wanted] or events[0]["peer"] != 1000002 or not events[0]["asked"]:
                        bad.append(name + ": sent %d, asked %s, %s" % (count, asked, events[0]))
                    return
                await asyncio.sleep(0.2)
            bad.append(name + ": the invitation was not sent")

        # Nothing has been sent without a press.
        if any(one["event"] == "invitation sent" for one in telegram.events):
            bad.append("sent without a press")
        line = await named(*(("isn't on Telenok yet",) if ENGLISH else ("пока не в Телёнке",)))
        since = len(telegram.events)
        if line:
            print("LINE", (line.left, line.top, line.right, line.bottom), flush=True)
            # The second line of the bubble is the link, the bubble is at the bottom of the chat.
            for up in (20, 14, 26, 32):
                await asyncio.to_thread(screen.click, ((line.left + line.right) // 2, line.bottom - int(up * scale)))
                await asyncio.sleep(4)
                if len(telegram.events) > since and any(one["event"].startswith("invitation") for one in telegram.events[since:]):
                    break
            await sent("the line", since)
            await away()
            await shot("line-pressed")
            await expect(True, "Stand invitation 1")
        else:
            bad.append("no line in the chat")
        print("NOTICES, %s %%: %s" % (os.environ["BAR_SCALE"], bad or "all is right"), flush=True)
        return 1 if bad else 0

    async def screens():
        """Every screen a person can come to."""
        import telenok_stand_screens
        user = ctypes.windll.user32

        class Ui:
            async def press(self, *texts):
                if "Отмена" in texts:  # The export is a window of its own over the middle of the main one: its cross.
                    box = (await asyncio.to_thread(screen.window)).rectangle()
                    await asyncio.to_thread(screen.click, (
                        (box.left + box.right) // 2 + 151, (box.top + box.bottom) // 2 - 220))
                    await asyncio.sleep(1.5)
                    return
                if "Посты" in texts:  # The tabs of the search are drawn and have no names.
                    box = (await asyncio.to_thread(screen.window)).rectangle()
                    await asyncio.to_thread(screen.click, (box.left + 262, box.top + 86))
                    await asyncio.sleep(1.5)
                    return
                await press(*texts, seconds=6)

            async def shot(self, name):
                await asyncio.to_thread(screen.shot, name)
                names = await asyncio.to_thread(lambda: [text for text, _ in screen.nodes()])
                (out / ("%02d-%s.txt" % (screen.shots, name))).write_text("\n".join(names), encoding="utf-8")

            async def keys(self, *names):
                for one in names:
                    await asyncio.to_thread(screen.keys, {"Escape": "{ESC}", "Return": "{ENTER}", "BackSpace": "{BACKSPACE}"}[one])
                await asyncio.sleep(0.6)

            async def typed(self, text):
                await asyncio.to_thread(screen.keys, text)

            async def wheel(self, times):
                box = (await asyncio.to_thread(screen.window)).rectangle()
                user.SetCursorPos((box.left + box.right) // 2, (box.top + box.bottom) // 2)
                for _ in range(times):
                    user.mouse_event(0x0800, 0, 0, ctypes.c_uint32(-120).value, 0)
                    await asyncio.sleep(0.05)
                await asyncio.sleep(0.8)

            async def begin(self):
                for _ in range(60):  # It may start in Russian by itself.
                    if await asyncio.to_thread(screen.place, begin):
                        return
                    if await asyncio.to_thread(screen.place, link):
                        await press(link)
                    await asyncio.sleep(1)
                raise enter.Failed("the first screen is not in Russian")

            async def again(self):
                screen.process.kill()
                screen.process.wait()
                screen.process = start(folder / "data-2")
                await self.begin()

            async def size(self, wide, high):
                window = await asyncio.to_thread(screen.window)
                user.SetWindowPos(wintypes.HWND(window.handle), 0, 20, 20, wide, high, 0x0004)
                await asyncio.sleep(1)

            async def point(self, right, up):
                box = (await asyncio.to_thread(screen.window)).rectangle()
                await asyncio.to_thread(screen.click, (box.left + 190, box.bottom - up))
                await asyncio.sleep(1.5)

            async def placed(self):
                window = await asyncio.to_thread(screen.window)
                user.SetWindowPos(wintypes.HWND(window.handle), 0, 20, 20, 960, 700, 0x0004)
                await asyncio.sleep(2)

        ui = Ui()
        await ui.begin()
        # The file itself, as a person sees it in Windows.
        shown = folder / "file"
        shown.mkdir()
        (shown / "Telenok.exe").write_bytes(exe.read_bytes())
        user.ShowWindow(wintypes.HWND((await asyncio.to_thread(screen.window)).handle), 6)
        script = ("(New-Object -ComObject Shell.Application).MinimizeAll();$f=(New-Object -ComObject Shell.Application).Namespace('%s').ParseName('Telenok.exe');"
                  "$f.InvokeVerb('properties');Start-Sleep 14" % shown)
        looking = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script])
        await asyncio.sleep(9)
        await asyncio.to_thread(screen.shot, "file-properties")
        from pywinauto import keyboard
        for tab in ("2", "3", "4", "5"):
            await asyncio.to_thread(keyboard.send_keys, "^{TAB}")
            await asyncio.sleep(0.7)
            await asyncio.to_thread(screen.shot, "file-tab-" + tab)
        looking.wait(30)
        for one in screen.desktop.windows(process=screen.process.pid):
            user.ShowWindow(wintypes.HWND(one.handle), 9)
        await asyncio.sleep(1)
        facts = subprocess.run(["powershell", "-NoProfile", "-Command",
                                "(Get-Item '%s').VersionInfo | Format-List *" % exe], capture_output=True, text=True,
                               check=False).stdout
        (out / "file.txt").write_text(facts, encoding="utf-8")
        missed = await telenok_stand_screens.walk(ui, telegram, WHOM)
        (out / "result.json").write_text(json.dumps({"missed": missed, "unanswered": telegram.unanswered},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")
        print("\n".join("FAIL " + one for one in missed) or "ok", flush=True)
        return 1 if missed else 0

    async def looks():
        """The end of the list, the settings, the day theme and the look of Telegram."""
        await end_of_list("end-dark")
        await chat_settings()
        await asyncio.to_thread(screen.shot, "settings-dark")
        await asyncio.to_thread(screen.keys, "{ESC}")
        await asyncio.to_thread(screen.keys, "{ESC}")
        await asyncio.sleep(1)
        await night()
        await press(WHOM)
        await away()
        await asyncio.to_thread(screen.shot, "chat-light")
        await end_of_list("end-light")
        await chat_settings()
        await asyncio.to_thread(screen.shot, "settings-light")
        await press("As in Telegram" if ENGLISH else "Как в Telegram", seconds=15)
        await asyncio.to_thread(screen.shot, "restart")
        await press(telegram.russian["lng_settings_restart_now"]["value"], "Restart", seconds=15)
        await asyncio.sleep(12)
        found = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process Telenok).Id"], capture_output=True,
                               text=True, check=False).stdout.split()
        print("started again:", found, flush=True)
        if not found:
            raise enter.Failed("the app did not start again")
        screen.process = Again(int(found[0]))
        window = await asyncio.to_thread(screen.window)
        ctypes.windll.user32.SetWindowPos(wintypes.HWND(window.handle), 0, 200, 150, 1040, 720, 0x0004)
        await asyncio.sleep(3)
        # Telegram Desktop opens its settings after such a restart, a click beside them closes them.
        await asyncio.to_thread(screen.click, (240, 590))
        await asyncio.sleep(1)
        await press(WHOM)
        await away()
        await asyncio.to_thread(screen.shot, "telegram-light")
        await night()
        await press(WHOM)  # Escape has closed the chat too.
        await away()
        await asyncio.to_thread(screen.shot, "telegram-dark")

    try:
        link, begin = (telegram.russian[one]["value"] for one in ("lng_switch_to_this", "lng_start_msgs"))
        if os.environ.get("SHOWCASE") == "screens":
            return await screens()
        for _ in range(60):  # It may start in Russian by itself.
            if await asyncio.to_thread(screen.place, begin):
                break
            if await asyncio.to_thread(screen.place, link):
                await press(link)
            await asyncio.sleep(1)
        await asyncio.to_thread(screen.shot, "start")
        await press(begin, "Start Messaging")
        end = time.monotonic() + 40
        while not any(one["event"] == "entered" for one in telegram.events):
            if time.monotonic() > end:
                raise enter.Failed("nobody has entered")
            await asyncio.sleep(0.3)
        await asyncio.sleep(5)
        window = await asyncio.to_thread(screen.window)
        area = (200, 150, 1040, 720) if desktop or usual_size else (60, 30, 1340, 980) if large else (10, 10, 1004, 700)
        ctypes.windll.user32.SetWindowPos(wintypes.HWND(window.handle), 0, *area, 0x0004)
        await asyncio.sleep(3)
        await asyncio.to_thread(screen.shot, "chats")
        if os.environ.get("SHOWCASE") == "bar":
            return await bar(window)
        if os.environ.get("SHOWCASE") == "notices":
            return await noticed()
        await press(WHOM)
        try:
            await press("Отключить", "Disable", seconds=6)
            await press("Отключить", "Disable", seconds=4)  # A question may follow.
        except enter.Failed as error:
            print(error, flush=True)
        if store:
            await store_pictures()
            return 0
        if desktop and await asyncio.to_thread(screen.place, "Поделиться контактом", "Share this contact"):
            ctypes.windll.user32.SetCursorPos(880, 202)  # The column of the profile, closed for the picture.
            ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0)
            ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)
            await asyncio.sleep(2)
        ctypes.windll.user32.SetCursorPos(width - 5, height // 2)
        await asyncio.sleep(2)
        await asyncio.to_thread(screen.shot, "russian-chat")
        box = (await asyncio.to_thread(screen.window)).rectangle()
        from PIL import ImageGrab
        ImageGrab.grab().save(out / "screen.png")
        ImageGrab.grab(bbox=(box.left, box.top, box.right, box.bottom)).save(out / "windows.png")
        if desktop:
            await looks()
    except enter.Failed as failure:
        print("FAIL", failure, flush=True)
        await asyncio.to_thread(screen.shot, "failed")
        for name, _ in await asyncio.to_thread(lambda: list(screen.nodes())[:60]):
            print("  on the screen:", name[:80].replace("\n", " | "), flush=True)
        return 1
    finally:
        for one in {process, screen.process}:
            if one.poll() is None:
                one.kill()
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    sys.exit(asyncio.run(run(*map(Path, sys.argv[1:]))))
