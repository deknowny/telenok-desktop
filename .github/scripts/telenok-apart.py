"""Telegram Desktop and Telenok on one computer: nothing of Telegram's may change.

    telenok-apart.py <Telegram's folder> <Telenok's folder> <out folder>

Only on a runner of CI. Telegram's folder: Telegram (Linux) or tsetup.exe and portable/Telegram.exe (Windows).
Telenok's: Telenok, or Telenok.exe with Updater.exe (TELENOK_ISCC makes the installer of them), or, when TELENOK_STORE is
set, Telenok.exe with StartupTask.exe, which are installed as the package of Microsoft Store.

Both sign in to invented accounts on the stand's server, which has Telegram's addresses on this machine: it is then that
the data and the keys are written. Both are copies that know the stand's public key; nobody's account is used.

What is compared: the files with Telegram in their path, by their contents, the registry's keys of Telegram and of the
links, and the app the system opens tg:// with. What changes with both apps closed is the system's own and is left out.
"""
import asyncio
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import telenok_stand_server  # noqa: E402

WINDOWS = sys.platform == "win32"
STORE = WINDOWS and bool(os.environ.get("TELENOK_STORE"))
HOME = Path.home()
THEIRS = re.compile(r"telegram|tdesktop", re.I)
OURS = re.compile(r"telenok|телёнок", re.I)
KEYS = re.compile(r"\\Software\\(Telegram|Classes\\(tg|ton|tonsite|tdesktop[^\\]*|telegram[^\\]*)(\\|$)|CLSID\\\{F11932D3[^\\]*(\\|$)|RegisteredApplications$"
                  r"|Microsoft\\Windows\\CurrentVersion\\(Run$|Uninstall\\\{53F49750))", re.I)
APPDATA = Path(os.environ.get("APPDATA", HOME))
MENU = APPDATA / "Microsoft/Windows/Start Menu/Programs"
wrong, notes, noise, running = [], [], set(), []
# In a window of 800x600 with its title, from its corner.
LOG_OUT, LOG_OUT_BUTTON, LOG_OUT_SURE = (470, 190), (531, 506), (509, 351)


def places():
    if WINDOWS:
        return [APPDATA, Path(os.environ["LOCALAPPDATA"]), HOME / "Desktop", HOME / "Downloads",
                Path(os.environ["PUBLIC"]) / "Desktop"]
    return [HOME / ".local", HOME / ".config", HOME / ".TelegramDesktop", HOME / "Downloads"]


def files(more=()):
    seen = {}
    for root in [*places(), *more]:
        for folder, folders, names in os.walk(root):
            folders[:] = [one for one in folders if one not in ("Temp", "Packages", "CrashDumps", "WebCache")]
            for name in names:
                path = os.path.join(folder, name)
                if not THEIRS.search(path) or OURS.search(path):
                    continue
                try:
                    seen[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
                except OSError:
                    seen[path] = "busy"
    return seen


def registry():
    if not WINDOWS:
        return {}
    file = Path(os.environ["RUNNER_TEMP"]) / "software.reg"
    subprocess.run(["reg", "export", r"HKCU\Software", str(file), "/y"], check=True, capture_output=True)
    seen, key = {}, ""
    for line in file.read_text(encoding="utf-16").splitlines():
        if line.startswith("["):
            key = line[1:-1]
            if KEYS.search(key) and not key.endswith(("\\Run", "\\RegisteredApplications")):  # Shared by all apps.
                seen[key] = ""
        elif "=" in line and KEYS.search(key):
            name, value = line.split("=", 1)
            # Windows itself installs and updates its own apps meanwhile.
            windows_own = key.endswith("\\RegisteredApplications") and r"\\AppModel\\Repository\\Packages\\Microsoft." in value
            # A package's links are declared here by Windows, under a name of its own.
            if not OURS.search(name) and not windows_own and not (STORE and OURS.search(value)):
                seen[key + " " + name] = value
    return seen


def opener():
    """The app of tg:// links."""
    if STORE:  # A package has no command in the registry: its name and its class, as Windows itself finds them.
        said = []
        for what in (4, 20):  # ASSOCSTR_FRIENDLYAPPNAME, ASSOCSTR_PROGID
            text, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
            failed = ctypes.windll.shlwapi.AssocQueryStringW(0x1000, what, "tg", None, text, ctypes.byref(size))
            said.append("" if failed else text.value)
        return " / ".join(said) if said[0] else ""
    if WINDOWS:
        found = subprocess.run(["reg", "query", r"HKCR\tg\shell\open\command", "/ve"], capture_output=True, text=True,
                               errors="replace").stdout
        return (re.findall(r'REG_SZ\s+(.*)', found) or [""])[0].strip()
    found = subprocess.run(["gio", "mime", "x-scheme-handler/tg"], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout
    first = found.splitlines()[0] if found else ""
    return first.split(": ")[-1].strip() if first.startswith("Default") else ""


def choices():
    """What the person's list of apps for links says, Linux."""
    file = HOME / ".config/mimeapps.list"
    lines = file.read_text().splitlines() if not WINDOWS and file.exists() else []
    return {"mimeapps.list " + one.split("=")[0]: one for one in lines if re.match(r"x-scheme-handler/(tg|ton|tonsite)=", one)}


def state(more=()):
    return {"file": files(more), "registry": registry(), "links": {"tg://": opener(), **choices()}}


def forget_ours():
    """As on a computer that has not seen Telenok: links are taken at the first start only."""
    for root in places():
        for one in list(root.iterdir()) if root.is_dir() else ():
            for path in [one, *(one.iterdir() if one.name in ("share", "Programs") and one.is_dir() else ())]:
                if OURS.search(path.name):
                    print("forgotten", path, flush=True)
                    shutil.rmtree(path) if path.is_dir() else path.unlink()


def compare(what, before, after):
    for kind in before:
        for one in sorted(set(before[kind]) | set(after[kind])):
            old, new = before[kind].get(one), after[kind].get(one)
            if old != new and one not in noise:
                change = "new" if old is None else "gone" if new is None else "changed"
                wrong.append("%s: %s %s %s%s" % (what, kind, one, change,
                                                 ": %s -> %s" % (old, new) if kind != "file" else ""))


def shot(out, name):
    if WINDOWS:
        from PIL import ImageGrab
        ImageGrab.grab().save(out / (name + ".png"))
    else:
        subprocess.run(["import", "-window", "root", str(out / (name + ".png"))], check=False)


def launch(exe, out, name, seconds=15):
    process = subprocess.Popen([str(exe), "-noupdate"], cwd=exe.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    running.append(process)
    time.sleep(seconds)
    shot(out, name)
    if process.poll() is not None:
        wrong.append("%s: the app ended with %s" % (name, process.returncode))
    print(name, "is open" if process.poll() is None else "ENDED", flush=True)
    return process


def close(exe, process):
    subprocess.run([str(exe), "-noupdate", "-quit"], cwd=exe.parent, timeout=60, check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        process.wait(20)
    except subprocess.TimeoutExpired:
        notes.append("%s did not quit when asked" % exe.name)
        process.kill()
        process.wait(10)
    time.sleep(2)


class Revoked(telenok_stand_server.RpcError):
    code = 401


class Server(telenok_stand_server.Telegram):
    """Who has asked; a revoked person is sent out of the account, as when the session is ended elsewhere."""

    def me(self, session):
        person = super().me(session)
        self.seen.add(person)
        if person in self.revoked:
            raise Revoked("SESSION_REVOKED")
        return person

    def on_auth_exportLoginToken(self, session, query):
        if session.key.permanent.person is None and not self.waiting:
            return {"_": "auth.loginToken", "expires": int(time.time()) + 600, "token": b"stand"}
        return super().on_auth_exportLoginToken(session, query)

    def on_auth_logOut(self, session, query):
        self.left.add(session.key.permanent.person)
        session.key.permanent.person = None
        return {"_": "auth.loggedOut"}

    def entered(self):
        return sum(one["event"] == "entered" for one in self.events)

    def run(self):
        async def serve():
            server = await asyncio.start_server(self.serve, "0.0.0.0", 443)
            self.ready.set()
            await server.serve_forever()
        asyncio.run(serve())


def stand_server(out):
    text = Path("Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp").read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log = (out / "server.log").open("w", buffering=1)
    server = Server(Path("Telegram/SourceFiles/mtproto/scheme/api.tl").read_text(encoding="utf-8"), prime, lambda: [],
                    lambda line: log.write(line + "\n"))
    server.seen, server.left, server.revoked, server.waiting, server.ready = set(), set(), set(), [], threading.Event()
    threading.Thread(target=server.run, daemon=True).start()
    if not server.ready.wait(20):
        sys.exit("the stand's server did not start")
    return server


def with_key(binary, pem, target):
    spec = importlib.util.spec_from_file_location("call_window", HERE / "telenok-call-window.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.with_key(binary, Path("."), pem, target)


def press_enter(process):
    """The first screen's button has the focus; the next one asks the server for a QR code's token."""
    if WINDOWS:
        from pywinauto import Desktop, keyboard
        found = [one for one in Desktop(backend="uia").windows(process=process.pid) if one.is_visible()]
        if found:
            max(found, key=lambda one: one.rectangle().width() * one.rectangle().height()).set_focus()
            keyboard.send_keys("{ENTER}")
    else:
        found = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(process.pid)], capture_output=True,
                               text=True).stdout.split()
        for one in found[-1:]:
            subprocess.run(["xdotool", "windowfocus", one, "sleep", "0.3", "key", "Return"], check=False, timeout=10)


def enter(server, person, exe, out, name):
    server.waiting.append(person)
    before = server.entered()
    process = launch(exe, out, name + "-start", 8)
    for _ in range(4):
        if process.poll() is not None or server.entered() > before:
            break
        try:
            press_enter(process)
        except Exception as error:  # The window is being changed.
            print(name, repr(error), flush=True)
        end = time.monotonic() + 15
        while time.monotonic() < end and server.entered() == before:
            time.sleep(0.5)
    server.waiting.clear()
    done = server.entered() > before
    time.sleep(12 if done else 0)  # The chats are written.
    shot(out, name + ("-entered" if done else "-NOT-entered"))
    print(name, "entered" if done else "NOT ENTERED", flush=True)
    return process, done


def corner(process):
    """Where the app's window begins, without its shadow."""
    if WINDOWS:
        from pywinauto import Desktop
        found = [one.rectangle() for one in Desktop(backend="uia").windows(process=process.pid) if one.is_visible()]
        box = max(found, key=lambda one: one.width() * one.height())
        return box.left, box.top
    found = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(process.pid)], capture_output=True, text=True).stdout.split()
    places = []
    for one in found:
        said = subprocess.run(["xdotool", "getwindowgeometry", "--shell", one], capture_output=True, text=True).stdout
        box = {name: int(value) for name, value in re.findall(r"(X|Y|WIDTH|HEIGHT)=(-?\d+)", said)}
        if len(box) == 4:
            places.append((box["WIDTH"] * box["HEIGHT"], box))
    box = max(places, key=lambda one: one[0])[1]
    shadow = (box["WIDTH"] - 800) // 2
    return box["X"] + shadow, box["Y"] + shadow


def click(process, x, y):
    left, top = corner(process)
    if WINDOWS:
        from pywinauto import mouse
        mouse.move(coords=(left + x - 4, top + y - 2))
        mouse.click(coords=(left + x, top + y))
    else:
        subprocess.run(["xdotool", "mousemove", str(left + x - 4), str(top + y - 2), "sleep", "0.2",
                        "mousemove", str(left + x), str(top + y), "sleep", "0.2", "click", "1"], check=False, timeout=10)
    time.sleep(3)


def named(process, text):
    """Where the widgets with this name are, Windows: it is what the places for the clicks are taken from."""
    if not WINDOWS:
        return
    from pywinauto import Desktop
    left, top = corner(process)
    for window in Desktop(backend="uia").windows(process=process.pid):
        for one in [window, *window.descendants()]:
            try:
                name, box = one.window_text() or "", one.rectangle()
                if text.lower() in name.lower():
                    print("  %s '%s' at %d, %d, size %dx%d" % (one.element_info.control_type, name[:60], (box.left + box.right) // 2 - left,
                                                               (box.top + box.bottom) // 2 - top, box.width(), box.height()), flush=True)
            except Exception:  # It is gone meanwhile.
                continue


def sign_out(server, person, process, out, name):
    """The person's own way out: their picture, the menu of the settings, Log out, and the question."""
    server.left.clear()
    for step, place in enumerate(((213, 592), (528, 77), LOG_OUT, LOG_OUT_BUTTON, LOG_OUT_SURE), 1):
        click(process, *place)
        shot(out, "%s-%d" % (name, step))
        named(process, "log out")
        if person in server.left:
            break
    time.sleep(5)
    shot(out, name + "-done")
    print(name, "left by the button" if person in server.left else "DID NOT LEAVE", flush=True)
    return person in server.left


class Ours:
    def __init__(self, folder):
        self.source = folder
        if WINDOWS:
            subprocess.run([os.environ["TELENOK_ISCC"], "/Q", "/DTelenokExe=%s" % (folder / "Telenok.exe"),
                            "/DTelenokUpdater=%s" % (folder / "Updater.exe"), "/DTelenokVersion=0.1.0",
                            "/DTelenokOut=%s" % folder, str(Path("Telegram/build/telenok-setup.iss").resolve())],
                           check=True, timeout=300)
            self.folder = APPDATA / "Telenok"
        else:
            self.folder = HOME / "Telenok"
        self.exe = self.folder / ("Telenok.exe" if WINDOWS else "Telenok")

    def put(self):
        if WINDOWS:
            subprocess.run([str(self.source / "Telenok-setup-x64.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                           check=True, timeout=180)
        else:
            self.folder.mkdir()
            shutil.copy2(self.source / "Telenok", self.exe)

    def away(self):
        if WINDOWS:
            subprocess.run([str(self.folder / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                           check=True, timeout=180)
            end = time.monotonic() + 60
            while time.monotonic() < end and (self.exe.exists() or (self.folder / "unins000.exe").exists()):
                time.sleep(0.5)
        else:
            subprocess.run([str(self.exe), "-cleanup"], timeout=60, check=False)
            shutil.rmtree(self.folder)
        time.sleep(2)


def powershell(command):
    done = subprocess.run(["powershell", "-NoProfile", "-Command", "$ErrorActionPreference = 'Stop'; " + command],
                          capture_output=True, text=True, errors="replace", timeout=300)
    if done.returncode:
        sys.exit("powershell: " + done.stderr[-1500:])
    return [one.strip() for one in done.stdout.splitlines() if one.strip()]


class Store:
    """The package of Microsoft Store, with a certificate made for this machine."""

    def __init__(self, folder):
        self.package, self.exe, self.data = folder / "package/signed.msix", None, None
        subprocess.run(["pwsh", "-NoProfile", "-File", str(HERE / "telenok-msix.ps1"), "-Build", str(folder),
                        "-Out", str(folder / "package"), "-Report", str(folder / "package"), "-OnlyPack"], check=True, timeout=600)

    def put(self):
        place, family = powershell("Add-AppxPackage -Path '%s'; $p = Get-AppxPackage -Name Telenok.Test; "
                                   "$p.InstallLocation; $p.PackageFamilyName" % self.package)
        self.exe = Path(place) / "Telenok.exe"
        self.data = Path(os.environ["LOCALAPPDATA"]) / "Packages" / family
        powershell("New-NetFirewallRule -DisplayName 'Stays here' -Direction Outbound -Action Block -Program '%s' | Out-Null" % self.exe)

    def away(self, started=True):
        if started and not (self.data / "LocalCache/Roaming/Telenok Store").exists():
            wrong.append("the package's data are not in its own folder: %s" % self.data)
        powershell("Get-AppxPackage -Name Telenok.Test | Remove-AppxPackage")
        end = time.monotonic() + 60
        while time.monotonic() < end and self.data.exists():
            time.sleep(0.5)
        if self.data.exists():
            wrong.append("the package's data stay after its removal")
        left = [str(one) for root in (APPDATA, Path(os.environ["LOCALAPPDATA"])) for one in root.iterdir() if OURS.search(one.name)]
        if left:
            wrong.append("the package has left outside of its folder: %s" % left)
        time.sleep(2)


def main(theirs, folder, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    server = stand_server(out)
    his, hers = server.people
    known = out.parent / "apart-build"
    known.mkdir()
    name = "Telenok.exe" if WINDOWS else "Telenok"
    with_key(folder / name, server.pem, known / name)
    if WINDOWS:
        shutil.copy2(folder / ("StartupTask.exe" if STORE else "Updater.exe"), known)
    ours = Store(known) if STORE else Ours(known)

    if os.environ.get("TELENOK_PROBE"):  # Only the way out of the account, to see where the clicks go.
        ours.put()
        process, _ = enter(server, hers, ours.exe, out, "1-telenok")
        sign_out(server, hers, process, out, "2-out")
        return 1

    # Alone: the links are ours, and nothing of them stays after us.
    empty = state()
    ours.put()
    process = launch(ours.exe, out, "1-telenok-alone")
    if STORE:
        if opener():
            wrong.append("alone: the package has taken tg://: '%s'" % opener())
    elif not OURS.search(opener()):
        wrong.append("alone: tg:// is not opened by Telenok but by '%s'" % opener())
    close(ours.exe, process)
    ours.away()
    compare("Telenok alone, removed", empty, state())
    forget_ours()

    # Telegram in its account.
    if WINDOWS:
        subprocess.run([str(theirs / "tsetup.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=180)
        telegram, portable = APPDATA / "Telegram Desktop/Telegram.exe", theirs / "portable/Telegram.exe"
        with_key(portable, server.pem, portable)
    else:
        telegram = portable = theirs / "Telegram"
    with_key(telegram, server.pem, telegram)
    process, entered = enter(server, his, telegram, out, "2-telegram")
    if not entered:
        sys.exit("Telegram did not enter: the check would prove nothing")
    close(telegram, process)
    if WINDOWS and not (MENU / "Telegram.lnk").exists():  # As the app without an installer makes it.
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "$l = (New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $l.TargetPath = '%s'; $l.Save()"
                        % (MENU / "Telegram.lnk", portable)], check=True)
    early = state([theirs])
    time.sleep(20)
    first = state([theirs])
    for kind in first:
        noise.update(one for one in set(early[kind]) | set(first[kind]) if early[kind].get(one) != first[kind].get(one))
    print("Telegram's files %d, keys %d, tg:// %s, changing by themselves %s"
          % (len(first["file"]), len(first["registry"]), first["links"], sorted(noise)), flush=True)
    if not any("tdata" in one for one in first["file"]) or not THEIRS.search(first["links"]["tg://"]):
        sys.exit("Telegram left no data or does not open tg://: the check would prove nothing")

    if STORE:  # What Windows itself does with the links of a package that nobody has started.
        ours.put()
        ours.away(started=False)
        compare("The package came and went, never started", first, state([theirs]))
        close(telegram, launch(telegram, out, "2-telegram-heals"))
        again = state([theirs])
        compare("Telegram was started after that", {**first, "file": {}}, {**again, "file": {}})
        first = again

    # Ours next to it.
    ours.put()
    compare("Telenok was installed", first, state([theirs]))
    process, entered = enter(server, hers, ours.exe, out, "3-telenok")
    if not entered:
        wrong.append("Telenok did not enter: its data were not written, the check is not whole")
    compare("Telenok is open", first, state([theirs]))
    close(ours.exe, process)
    compare("Telenok was closed", first, state([theirs]))
    server.seen.clear()
    process = launch(ours.exe, out, "4-telenok-again")
    if entered and server.seen != {hers}:
        wrong.append("Telenok started again: the accounts that asked are %s, not its own" % sorted(server.seen))
    close(ours.exe, process)
    compare("Telenok was started again", first, state([theirs]))

    # Both at once.
    server.seen.clear()
    one, two = launch(telegram, out, "5-telegram-again"), launch(ours.exe, out, "6-both")
    if server.seen != {his, hers}:
        wrong.append("both at once: the accounts that asked are %s" % sorted(server.seen))
    close(ours.exe, two)
    if one.poll() is not None:
        wrong.append("both at once: Telegram ended")
    close(telegram, one)
    base = state([theirs])  # Telegram itself has written meanwhile.
    compare("after both at once", {**first, "file": {}}, {**base, "file": {}})

    # The person goes out by the button, and in again.
    process = launch(ours.exe, out, "7-telenok-before-out")
    if not sign_out(server, hers, process, out, "7-telenok-out"):
        wrong.append("Telenok did not go out by the button: the check is not whole")
    close(ours.exe, process)
    compare("Telenok went out by the button", base, state([theirs]))
    server.seen.clear()
    process, entered = enter(server, hers, ours.exe, out, "7-telenok-in-again")
    if his in server.seen:
        wrong.append("Telenok after going out opened Telegram's account")
    if not entered:
        wrong.append("Telenok did not enter again after going out")
    close(ours.exe, process)
    compare("Telenok entered again", base, state([theirs]))

    # The session is ended elsewhere, then the app is removed.
    server.revoked.add(hers)
    close(ours.exe, launch(ours.exe, out, "7-telenok-signed-out", 20))
    compare("Telenok left its account", base, state([theirs]))
    ours.away()
    compare("Telenok was removed", base, state([theirs]))
    server.seen.clear()
    process = launch(telegram, out, "8-telegram-after")
    if his not in server.seen:
        wrong.append("Telegram is no longer in its account after Telenok")
    close(telegram, process)

    after = state([theirs])
    compare("Telegram was started after the removal", {**base, "file": {}}, {**after, "file": {}})
    if STORE:  # Nobody gets the file of a package by itself.
        return finish(out)

    # Our file put into the folder of Telegram's app, where Telegram keeps its data.
    if WINDOWS:
        process, entered = enter(server, his, portable, out, "9-telegram-portable")
        if not entered:
            sys.exit("Telegram without an installer did not enter: the rest would prove nothing")
        close(portable, process)
    base = state([theirs])
    alien = portable.with_name(name)
    shutil.copy2(known / name, alien)
    server.seen.clear()
    process = launch(alien, out, "10-telenok-in-telegrams-folder")
    if his in server.seen:
        wrong.append("Telenok in Telegram's folder opened Telegram's account")
    close(alien, process)
    alien.unlink()
    compare("Telenok in Telegram's folder", base, state([theirs]))
    server.seen.clear()
    process = launch(portable, out, "11-telegram-in-its-folder-after")
    if his not in server.seen:
        wrong.append("Telegram in its folder is no longer in its account after Telenok")
    close(portable, process)
    return finish(out)


def finish(out):
    result = list(dict.fromkeys(wrong))
    (out / "result.json").write_text(json.dumps({"wrong": result, "notes": notes}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("WRONG %d" % len(result) if result else "APART: nothing of Telegram's changed", flush=True)
    for one in result[:80]:
        print("  " + one[:300], flush=True)
    print("notes", notes, flush=True)
    return 1 if result else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    try:
        sys.exit(main(*(Path(one).resolve() for one in sys.argv[1:4])))
    finally:
        for process in running:
            if process.poll() is None:
                process.kill()
