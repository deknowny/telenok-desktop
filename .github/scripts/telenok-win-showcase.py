#!/usr/bin/env python3
"""One large picture of a stored Windows build in Russian or, with SHOWCASE_LANGUAGE=en, in English, with the stand's server as Telegram.

usage: telenok-win-showcase.py <Telenok.exe> <sources> <work folder> <out dir> <strings of the language>
"""
import asyncio
import ctypes
from ctypes import wintypes
import importlib.util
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
    unit = 1.5 if large and not desktop else 1
    if desktop or store:
        await asyncio.to_thread(usual_desktop, out)

    app = folder / "Telenok.exe"
    stand.with_key(exe, sources, telegram.pem, app)
    data = folder / "data"
    data.mkdir()
    process = subprocess.Popen([str(app), "-noupdate", "-scale", "150" if large and not desktop else "100", "-workdir", str(data)])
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
        area = (200, 150, 1040, 720) if desktop else (60, 30, 1340, 980) if large else (10, 10, 1004, 700)
        ctypes.windll.user32.SetWindowPos(wintypes.HWND(window.handle), 0, *area, 0x0004)
        await asyncio.sleep(3)
        await asyncio.to_thread(screen.shot, "chats")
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
        if process.poll() is None:
            process.kill()
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    sys.exit(asyncio.run(run(*map(Path, sys.argv[1:]))))
