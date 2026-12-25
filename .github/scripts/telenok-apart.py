"""Telegram Desktop and Telenok on one computer: nothing of Telegram's may change.

    telenok-apart.py <Telegram's folder> <Telenok's folder> <out folder>

Only on a runner of CI; nobody signs in. Telegram's folder: Telegram (Linux) or tsetup.exe and portable/Telegram.exe
(Windows). Telenok's: Telenok, or Telenok.exe with Updater.exe (TELENOK_ISCC makes the installer of them).

What is compared: the files with Telegram in their path, by their contents, the registry's keys of Telegram and of the
links, and the app the system opens tg:// with. What changes with both apps closed is the system's own and is left out.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

WINDOWS = sys.platform == "win32"
HOME = Path.home()
THEIRS = re.compile(r"telegram|tdesktop", re.I)
OURS = re.compile(r"telenok|телёнок", re.I)
KEYS = re.compile(r"\\Software\\(Telegram|Classes\\(tg|ton|tonsite|tdesktop[^\\]*|telegram[^\\]*)(\\|$)|RegisteredApplications$"
                  r"|Microsoft\\Windows\\CurrentVersion\\(Run|Uninstall\\\{53F49750))", re.I)
APPDATA = Path(os.environ.get("APPDATA", HOME))
MENU = APPDATA / "Microsoft/Windows/Start Menu/Programs"
wrong, notes, noise, running = [], [], set(), []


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
            if KEYS.search(key):
                seen[key] = ""
        elif "=" in line and KEYS.search(key):
            name, value = line.split("=", 1)
            if not OURS.search(name):
                seen[key + " " + name] = value
    return seen


def opener():
    """The app of tg:// links."""
    if WINDOWS:
        found = subprocess.run(["reg", "query", r"HKCR\tg\shell\open\command", "/ve"], capture_output=True, text=True,
                               errors="replace").stdout
        return (re.findall(r'REG_SZ\s+(.*)', found) or [""])[0].strip()
    found = subprocess.run(["gio", "mime", "x-scheme-handler/tg"], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout
    first = found.splitlines()[0] if found else ""
    return first.split(": ")[-1].strip() if first.startswith("Default") else ""


def state(more=()):
    return {"file": files(more), "registry": registry(), "links": {"tg://": opener()}}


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


def launch(exe, out, name, seconds=25):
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


def main(theirs, folder, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    ours = Ours(folder)

    # Alone: the links are ours, and nothing of them stays after us.
    empty = state()
    ours.put()
    process = launch(ours.exe, out, "1-telenok-alone")
    if not OURS.search(opener()):
        wrong.append("alone: tg:// is not opened by Telenok but by '%s'" % opener())
    close(ours.exe, process)
    ours.away()
    compare("Telenok alone, removed", empty, state())

    # Telegram, then ours next to it.
    if WINDOWS:
        subprocess.run([str(theirs / "tsetup.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=180)
        telegram = APPDATA / "Telegram Desktop/Telegram.exe"
    else:
        telegram = theirs / "Telegram"
    close(telegram, launch(telegram, out, "2-telegram"))
    portable = theirs / "portable" / "Telegram.exe" if WINDOWS else telegram
    if WINDOWS:
        link = MENU / "Telegram.lnk"
        if not link.exists():  # As the portable app makes it.
            subprocess.run(["powershell", "-NoProfile", "-Command",
                            "$l = (New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $l.TargetPath = '%s'; $l.Save()"
                            % (link, portable)], check=True)
    early = state([theirs])
    time.sleep(20)
    first = state([theirs])
    for kind in first:
        noise.update(one for one in set(early[kind]) | set(first[kind]) if early[kind].get(one) != first[kind].get(one))
    print("Telegram's files %d, keys %d, tg:// %s, changing by themselves %s"
          % (len(first["file"]), len(first["registry"]), first["links"], sorted(noise)), flush=True)
    if not first["file"] or not THEIRS.search(first["links"]["tg://"]):
        sys.exit("Telegram left no files or does not open tg://: the check would prove nothing")
    ours.put()
    process = launch(ours.exe, out, "3-telenok-next-to-telegram")
    compare("Telenok is open", first, state([theirs]))
    close(ours.exe, process)
    compare("Telenok was closed", first, state([theirs]))

    # Both at once.
    one, two = launch(telegram, out, "4-telegram-again", 12), launch(ours.exe, out, "5-both")
    if one.poll() is not None:
        wrong.append("both at once: Telegram ended")
    close(ours.exe, two)
    if one.poll() is not None:
        wrong.append("both at once: Telegram ended with Telenok")
    close(telegram, one)
    before = state([theirs])  # Telegram itself has written meanwhile.
    ours.away()
    compare("Telenok was removed", before, state([theirs]))
    if before["links"] != first["links"] or before["registry"] != first["registry"]:
        compare("after both at once", {**first, "file": {}}, {**before, "file": {}})

    # Our file put into the folder of Telegram's app.
    close(portable, launch(portable, out, "6-telegram-portable"))
    before = state([theirs])
    alien = portable.with_name(ours.exe.name)
    shutil.copy2(folder / ours.exe.name, alien)
    process = launch(alien, out, "7-telenok-in-telegrams-folder")
    close(alien, process)
    alien.unlink()
    compare("Telenok in Telegram's folder", before, state([theirs]))
    close(telegram, launch(telegram, out, "8-telegram-after"))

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
