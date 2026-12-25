#!/usr/bin/env python3
"""A call between two running Telenok Desktop apps, by their windows, all on this machine (Linux, a runner of CI).

usage: sudo telenok-call-window.py prepare <folder> <user>
       telenok-call-window.py run|invite|rules <Telenok> <sources> <folder> <out dir>

`prepare` changes the machine and is for a runner only: the user's connections to Telegram go to the stand's
server, api.telenok.me is this machine, everything else outside is refused, and the stand's certificate is
trusted. `run` is started by that user in a D-Bus session of its own.

The app is the built one; in a copy of it one thing is replaced, Telegram's public key by the stand's. Then:
both apps enter by the QR step, A opens the chat and presses Call, B presses Accept, both listen (each has a
microphone with a tone of its own and speakers that are recorded), the relay's connections are cut in the
middle, A presses End Call. The second call is a control: without the relay it must not connect.
`invite`: the calls of A are refused instead, and the invitation to Telenok is pressed or not; the server
counts what the app asks for and sends.
`rules`: the same with the server's rules of the invitation: none for the control group, a card after the
refusal, a card while ringing, and rules the app does not know.
Screenshots, logs and result.json are in the out dir.
"""
import array
import asyncio
import datetime
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import secrets
import signal
import ssl
import struct
import subprocess
import sys
import time
import wave

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
MTPROTO, API, RELAY = 17443, 18443, 18444
TONES = {"A": 700, "B": 1100}
RATE = 16000
HOSTS = "127.0.0.1 api.telenok.me feed.telenok.me telenok.me"


def stand():
    spec = importlib.util.spec_from_file_location("call_stand", HERE / "telenok-call-stand.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(folder, user):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI: it changes the machine's network and certificates")

    def run(*command):
        subprocess.run(command, check=True)

    folder.mkdir(parents=True)
    stand().certificate(folder)
    (folder / "ca.key").unlink()
    run("cp", str(folder / "ca.pem"), "/usr/local/share/ca-certificates/telenok-stand.crt")
    run("update-ca-certificates")
    with open("/etc/hosts", "a") as hosts:
        hosts.write(HOSTS + "\n")
    owner = ["-m", "owner", "--uid-owner", user]
    for network in ("149.154.160.0/20", "91.108.0.0/16", "95.161.64.0/20"):
        run("iptables", "-t", "nat", "-A", "OUTPUT", *owner, "-p", "tcp", "-d", network, "--dport", "443",
            "-j", "REDIRECT", "--to-ports", str(MTPROTO))
    run("iptables", "-t", "nat", "-A", "OUTPUT", *owner, "-p", "tcp", "-d", "127.0.0.1", "--dport", "443",
        "-j", "REDIRECT", "--to-ports", str(API))
    # First of all rules: nothing of this user leaves the machine. By the kind of address: a
    # redirected packet still has the outer interface here, and its answer goes to the machine's outer address.
    for tables in ("iptables", "ip6tables"):
        run(tables, "-I", "OUTPUT", "1", *owner, "-m", "addrtype", "!", "--dst-type", "LOCAL", "-j", "REJECT")
    run("chown", "-R", user, str(folder))


def with_key(binary, sources, pem, target):
    """A copy of the app that knows the stand's public key in the place of Telegram's."""
    text = (sources / "Telegram/SourceFiles/mtproto/mtproto_dc_options.cpp").read_text()
    old = text.split("const char *kPublicRSAKeys[] = { \"\\\n")[1].split("\" };")[0]
    old = old.replace("\\n\\\n", "\n").encode()
    data, new = binary.read_bytes(), pem.strip()
    if data.count(old) != 1 or len(old) != len(new):
        sys.exit("Telegram's key is in the app %d times, %d and %d bytes" % (data.count(old), len(old), len(new)))
    target.write_bytes(data.replace(old, new))
    target.chmod(0o755)


def tone(path, frequency, seconds=600):
    """300 ms of sound, 200 ms of silence. The sound glides 300 Hz up and down and swells, as a voice does."""
    second, phase = array.array("h"), 0.0
    for i in range(RATE):
        at = i % (RATE // 2) / (RATE * 0.3)
        if at >= 1:
            second.append(0)
            continue
        way = at if i < RATE // 2 else 1 - at
        phase += 2 * math.pi * (frequency + 300 * way) / RATE
        second.append(int(9000 * math.sin(math.pi * at) ** 0.5 * math.sin(phase)))
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        for _ in range(seconds):
            file.writeframes(second.tobytes())


def blocks(data, frequency):
    """Whether the sound that starts at `frequency` is there, for each 50 ms of the recording."""
    samples = array.array("h", data[:len(data) // 2 * 2])
    block = RATE // 20
    factors = [2 * math.cos(2 * math.pi * one / RATE) for one in range(frequency - 20, frequency + 340, 20)]
    result = []
    for at in range(0, len(samples) - block + 1, block):
        part = samples[at:at + block]
        energy = sum(value * value for value in part)
        if energy / block <= 50 ** 2:
            result.append(False)
            continue
        power = 0.0
        for factor in factors:
            a = b = 0.0
            for value in part:
                a, b = value + factor * a - b, a
            power += (a * a + b * b - factor * a * b) * 2 / block
        result.append(power > 0.4 * energy)
    return result


def processor():
    """Busy and idle time of all the processors since the start."""
    times = [int(one) for one in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    idle = times[3] + times[4]
    return sum(times) - idle, idle


def heard(data, frequency):
    """Milliseconds of the tone in each second of the recording."""
    found = blocks(data, frequency)
    return [sum(found[at:at + 20]) * 50 for at in range(0, len(found) - 19, 20)]


def longest_silence(data, frequency):
    """The longest stretch without the tone, in ms; the tone itself has pauses of 200 ms. Up to the end when the
    tone did not come back."""
    longest = now = 0
    for one in blocks(data, frequency):
        now = 0 if one else now + 50
        longest = max(longest, now)
    return longest


class App:
    def __init__(self, name, binary, folder, out):
        self.name, self.folder, self.out = name, folder / name, out
        self.folder.mkdir()
        self.binary = binary
        self.pulse = "unix:%s/pulse.sock" % self.folder
        self.processes = []
        self.process = None
        self.options, self.lang = [], "C.UTF-8"

    def spawn(self, *command, env=None, log=None):
        with (self.out / (log or "tools.log")).open("ab") as file:
            process = subprocess.Popen(command, stdout=file, stderr=file, cwd=self.folder,
                                       env={**os.environ, **(env or {})})
        self.processes.append(process)
        return process

    async def start(self, left):
        self.spawn("pulseaudio", "-n", "--daemonize=no", "--exit-idle-time=-1", "--use-pid-file=no",
                   "--disable-shm=yes", "-L", "module-native-protocol-unix auth-anonymous=1 socket=" + self.pulse[5:],
                   "-L", "module-null-sink sink_name=ear", "-L", "module-null-sink sink_name=mic",
                   # No session bus: there two sound servers would fight for one name.
                   env={"PULSE_RUNTIME_PATH": str(self.folder / "pulse"), "HOME": str(self.folder),
                        "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"},
                   log="pulse-%s.log" % self.name)
        for _ in range(50):
            if Path(self.pulse[5:]).exists():
                break
            await asyncio.sleep(0.1)
        subprocess.run(["pactl", "-s", self.pulse, "set-default-sink", "ear"], check=True)
        subprocess.run(["pactl", "-s", self.pulse, "set-default-source", "mic.monitor"], check=True)
        tone(self.folder / "tone.wav", TONES[self.name])
        self.spawn("paplay", "-s", self.pulse, "--device=mic", str(self.folder / "tone.wav"))
        data = self.folder / "data"
        data.mkdir()
        self.launch()
        self.left = left

    def launch(self, *more):
        data = self.folder / "data"
        process = self.spawn(
            # The usual limit of open files, whatever the runner has.
            "prlimit", "--nofile=1024:", str(self.binary), *more, *self.options, "-debug", "-noupdate",
            "-workdir", str(data) + "/",
            env={"PULSE_SERVER": self.pulse, "ALSOFT_DRIVERS": "pulse", "QT_QPA_PLATFORM": "xcb",
                 "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1", "HOME": str(self.folder), "LANG": self.lang,
                 "TZ": "UTC"},
            log="app-%s.log" % self.name)
        if not more:
            self.process = process
        return process

    async def listen(self, seconds, sink="ear"):
        process = await asyncio.create_subprocess_exec(
            "parec", "-s", self.pulse, "--device=%s.monitor" % sink, "--rate=%d" % RATE, "--channels=1",
            "--format=s16le", "--latency-msec=50", stdout=asyncio.subprocess.PIPE)
        data = b""
        end = time.monotonic() + seconds
        try:
            while time.monotonic() < end:
                data += await asyncio.wait_for(process.stdout.read(65536), max(0.01, end - time.monotonic()))
        except asyncio.TimeoutError:
            pass
        process.terminate()
        await process.wait()
        return data

    def journal(self):
        """The app's own lines about the call."""
        path = self.folder / "data/log.txt"
        text = path.read_text(errors="replace") if path.exists() else ""
        return [line for line in text.splitlines() if "Telenok Call" in line or "Call " in line or "RSA" in line]

    def stop(self):
        for process in reversed(self.processes):
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
        for process in self.processes:
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()


class Restarted:
    """The app after its own restart: not a child of this process."""

    returncode = "a restart"

    def __init__(self, pid):
        self.pid = pid

    def poll(self):
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return self.returncode
        return None

    def send_signal(self, number):
        os.kill(self.pid, number)

    def wait(self, seconds):
        end = time.monotonic() + seconds
        while self.poll() is None:
            if time.monotonic() > end:
                raise subprocess.TimeoutExpired("Telenok", seconds)
            time.sleep(0.1)

    def kill(self):
        os.kill(self.pid, signal.SIGKILL)


class Screen:
    """Finds what the apps show by its name for screen readers, else by reading the screen; clicks with the mouse."""

    def __init__(self, out):
        self.out, self.shots = out, 0
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        self.atspi = Atspi

    def nodes(self, pid):
        desktop = self.atspi.get_desktop(0)
        stack = []
        for index in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(index)
            try:
                if app and app.get_process_id() == pid:
                    stack.append((app, 0))
            except Exception:
                continue
        seen = 0
        while stack and seen < 4000:
            node, depth = stack.pop()
            seen += 1
            try:
                box = node.get_extents(self.atspi.CoordType.SCREEN)
                showing = node.get_state_set().contains(self.atspi.StateType.SHOWING)
                yield depth, node.get_role_name(), node.get_name() or "", box, showing
                for index in range(min(node.get_child_count(), 200) - 1, -1, -1):
                    child = node.get_child_at_index(index)
                    if child:
                        stack.append((child, depth + 1))
            except Exception:  # The widget is gone.
                continue

    def shot(self, name):
        self.shots += 1
        path = self.out / ("%02d-%s.png" % (self.shots, name))
        subprocess.run(["import", "-display", os.environ["DISPLAY"], "-window", "root", str(path)], check=False)
        return path

    def tree(self, app):
        with (self.out / ("tree-%02d-%s.txt" % (self.shots, app.name))).open("w") as file:
            for depth, role, name, box, showing in self.nodes(app.process.pid):
                file.write("%s%s %r %d,%d %dx%d%s\n" % (
                    "  " * depth, role, name, box.x, box.y, box.width, box.height, "" if showing else " hidden"))

    def place(self, app, text):
        for _, role, name, box, showing in self.nodes(app.process.pid):
            if role != "list" and showing and box.width > 0 and name.strip().lower() == text.lower():
                return box.x + box.width // 2, box.y + box.height // 2
        return self.read(app, text)

    def read(self, app, text):
        """The centre of the words on the app's half of the screen."""
        path = self.out / "screen.png"
        subprocess.run(["import", "-display", os.environ["DISPLAY"], "-window", "root", "-crop",
                        "960x1080+%d+0" % app.left, "+repage", "-resize", "200%", str(path)], check=False)
        table = subprocess.run(["tesseract", str(path), "-", "--psm", "11", "tsv"], capture_output=True,
                               text=True, check=False).stdout
        path.unlink(missing_ok=True)
        words = [line.split("\t") for line in table.splitlines()[1:]]
        words = [one for one in words if len(one) == 12 and one[11].strip()]
        wanted = text.lower().split()
        for i in range(len(words) - len(wanted) + 1):
            part = words[i:i + len(wanted)]
            if [one[11].strip(".,…").lower() for one in part] == wanted:
                left, top = int(part[0][6]), int(part[0][7])
                right = int(part[-1][6]) + int(part[-1][8])
                return app.left + (left + right) // 4, (top * 2 + int(part[0][9])) // 4
        return None

    def says(self, app, text):
        """The words may be a part of a longer text: the paragraphs of a sheet are one label. Not for clicks."""
        wanted = " %s " % " ".join(re.findall(r"\w+", text.lower()))
        for _, role, name, box, showing in self.nodes(app.process.pid):
            if showing and box.width > 0 and role in ("label", "list item") and wanted in (
                    " %s " % " ".join(re.findall(r"\w+", name.lower()))):
                return box.x + box.width // 2, box.y + box.height // 2
        return self.read(app, text)

    async def wait(self, app, text, seconds=20, find=None):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if app.process.poll() is not None:
                raise Failed("%s ended with %s" % (app.name, app.process.returncode))
            place = (find or self.place)(app, text)
            if place:
                return place
            await asyncio.sleep(0.3)
        self.shot("no-" + re.sub(r"\W+", "-", text))
        self.tree(app)
        raise Failed("%s does not show «%s»" % (app.name, text))

    async def click(self, app, text, seconds=20, times=1):
        x, y = await self.wait(app, text, seconds)
        subprocess.run(["xdotool", "mousemove", str(x), str(y), "sleep", "0.15", "click", "--repeat", str(times),
                        "--delay", "60", "1"], check=True)
        print("%s: «%s» at %d,%d" % (app.name, text, x, y), flush=True)


class Failed(Exception):
    pass


# The server's texts of the invitation: not the app's own ones, to tell them apart.
DRAWER = {"title": "Stand title", "description": "Stand description", "facts": ["First fact", "Second fact"],
          "primary_button": "Send Telenok link", "secondary_button": "Not today"}


NOTICE = {"format": 2, "version": 1, "notices": [{
    "id": "stand", "ru": {"title": "Новое оформление", "text": "Выберите тему и цвет сообщений"},
    "en": {"title": "New look", "text": "Choose a theme and the color of messages"},
    "button": {"ru": "Открыть", "en": "Open"}, "icon": {"kind": "symbol", "value": "bell.fill"},
    "action": "telenok://settings/themes", "dismissible": True, "starts_at": 1700000000, "ends_at": 2000000000,
    "priority": 1, "style": "info", "targeting": {"platforms": ["desktop"], "audience_percent": 100}}]}


def rule(point, surface, title, action, button, **more):
    return {"point": point, "surface": surface, "title": title, "text": "Rule text", "illustration": "phone",
            "buttons": [{"action": action, "title": button}, {"action": "close", "title": "Later"}], **more}


class Feed:
    """The requests of the feed's server that a call needs."""

    def __init__(self, telegram, relay):
        self.telegram, self.relay = telegram, relay
        self.people = {}
        self.grants = True
        self.asked = []
        self.rules = None  # None: no experiment.
        self.version = 0
        self.exposures = []

    def start(self, person):
        return "ci_%d_%d_stand_%s" % (person, self.version, "0a" * 16)

    def experiment(self, what, person, body):
        if what == "exposures":
            self.exposures.extend(body["events"])
            return 200, {"accepted": len(body["events"])}
        if sorted(body) != ["build", "language", "policy_revision"]:
            return 422, {}
        self.telegram.event("rules given", person=person)
        return 200, {"experiment": "call_invite", "revision": self.version, "version": self.version,
                     "variant": "stand", "start": self.start(person), "rules": self.rules,
                     "expires_at": int(time.time()) + 60}

    def answer(self, method, path, headers, body):
        if (method, path) == ("POST", "/v1/auth/telegram"):
            person = self.telegram.init_data.get(json.loads(body).get("init_data"))
            if not person:
                return 401, {}
            token = secrets.token_urlsafe(24)
            self.people[token] = person
            until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
            return 200, {"token": token, "expires_at": until.strftime("%Y-%m-%dT%H:%M:%SZ")}
        if (method, path) == ("GET", "/v1/call-invite-copy/drawer"):
            return 200, {"version": 1, "variants": [{"id": "stand", "weight": 100, "languages": {"en": DRAWER}}]}
        if method == "POST" and path.startswith("/v1/experiments/call_invite/") and self.rules is not None:
            person = self.people.get(headers.get("authorization", "").removeprefix("Bearer "))
            return self.experiment(path.rsplit("/", 1)[1], person, json.loads(body)) if person else (401, {})
        if (method, path) == ("POST", "/v1/calls/relay"):
            person = self.people.get(headers.get("authorization", "").removeprefix("Bearer "))
            if not person:
                return 401, {}
            if not self.grants:
                return 503, {}
            token = secrets.token_urlsafe(24)
            self.relay.tokens.add(token)
            self.telegram.event("relay token", person=person)
            return 200, {"url": "wss://api.telenok.me:%d/call" % RELAY, "token": token,
                         "exp": int(time.time()) + 600}
        return 404, {}

    async def serve(self, reader, writer):
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")
            method, path, _ = head[0].split(" ", 2)
            headers = {name.strip().lower(): value.strip()
                       for name, _, value in (line.partition(":") for line in head[1:])}
            body = await reader.readexactly(int(headers.get("content-length", 0)))
            status, answer = self.answer(method, path, headers, body)
            self.asked.append("%s %s %d" % (method, path.split("?")[0], status))
            data = json.dumps(answer).encode()
            writer.write(b"HTTP/1.1 %d Stand\r\nContent-Type: application/json\r\nContent-Length: %d\r\n"
                         b"Connection: close\r\n\r\n" % (status, len(data)) + data)
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, ValueError, ssl.SSLError):
            pass
        finally:
            writer.close()


def judge_sound(name, seconds, wanted, start=False):
    """`seconds` are heard()'s; the first and the last are partial for the ear and for the engine.

    At the start of a call the engine's echo canceller cuts pieces out of a sound while the other side sounds too, and
    here both always do. The engine's stand showed it: with the canceller off nothing is missing."""
    middle = seconds[1:-1]
    if wanted and start:
        if min(middle) == 0 or sum(middle) < 250 * len(middle):
            return ["%s heard the other's tone for %s ms by seconds" % (name, middle)]
        return []
    good = sum(1 for one in middle if one >= 300)
    if wanted and good < len(middle) - 1:
        return ["%s heard the other's tone for %s ms by seconds" % (name, middle)]
    if not wanted and sum(seconds) > 100:
        return ["%s heard the other without the relay: %s" % (name, seconds)]
    return []


async def run(binary, sources, folder, out, mode="run"):
    import telenok_stand_server
    import telenok_stand_showcase
    calls = stand()
    out.mkdir(parents=True, exist_ok=True)
    prime_text = (sources / "Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp").read_text()
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", prime_text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    loop = asyncio.get_running_loop()
    reflector, _ = await loop.create_datagram_endpoint(calls.Reflector, local_addr=("127.0.0.1", 0))
    relay = calls.Relay(set(), {calls.REFLECTOR: reflector.get_extra_info("sockname")}, None)

    def servers():
        host, port = calls.REFLECTOR
        return [{"_": "phoneConnection", "id": 1, "ip": host, "port": port, "peer_tag": secrets.token_bytes(16)}]

    log = (out / "server.log").open("w", buffering=1)
    kind, more = telenok_stand_server.Telegram, {}
    if mode in ("showcase", "notice"):
        kind = telenok_stand_showcase.Telegram
        more["russian"] = telenok_stand_showcase.strings(sources / "ru.strings")
    telegram = kind(
        (sources / "Telegram/SourceFiles/mtproto/scheme/api.tl").read_text(), prime, servers,
        lambda line: log.write("%.3f %s\n" % (time.time(), line)), **more)
    feed = Feed(telegram, relay)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / "relay.pem", folder / "relay.key")
    await asyncio.start_server(telegram.serve, "127.0.0.1", MTPROTO)
    await asyncio.start_server(feed.serve, "127.0.0.1", API, ssl=context)
    await asyncio.start_server(relay.serve, "127.0.0.1", RELAY, ssl=context)

    # Telegram's address must be the stand's server here, and the rest of the world closed.
    _, probe = await asyncio.wait_for(asyncio.open_connection("149.154.167.51", 443), 5)
    probe.close()
    try:
        await asyncio.wait_for(asyncio.open_connection("1.1.1.1", 443), 5)
        sys.exit("the stand's user can leave the machine")
    except OSError:
        pass

    target = folder / "Telenok"
    with_key(binary, sources, telegram.pem, target)
    screen = Screen(out)
    a, b = App("A", target, folder, out), App("B", target, folder, out)
    wrong, result = [], {}

    async def event(name, seconds, since=0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for one in telegram.events[since:]:
                if one["event"] == name:
                    return one
            await asyncio.sleep(0.1)
        raise Failed("the server has not seen «%s» in %d s" % (name, seconds))

    async def listen(name, seconds):
        # The microphones too: a gap that is there already is the stand's own.
        before = processor()
        recorded = await asyncio.gather(a.listen(seconds), b.listen(seconds),
                                        a.listen(seconds, "mic"), b.listen(seconds, "mic"))
        busy, idle = (now - then for now, then in zip(processor(), before))
        result["microphones, " + name] = {"A": heard(recorded[2], TONES["A"]), "B": heard(recorded[3], TONES["B"])}
        result["processor, " + name] = "%d %%" % (100 * busy / max(1, busy + idle))
        for who, data in zip(("A", "B", "A-mic", "B-mic"), recorded):
            with wave.open(str(out / ("%s-%s.wav" % (name.replace(" ", "-"), who))), "wb") as file:
                file.setnchannels(1)
                file.setsampwidth(2)
                file.setframerate(RATE)
                file.writeframes(data)
        return recorded[:2]

    async def ears(name, seconds, wanted, start=False):
        recorded = await listen(name, seconds)
        # Each must hear the other's tone.
        of_a, of_b = heard(recorded[0], TONES["B"]), heard(recorded[1], TONES["A"])
        result[name] = {"A": of_a, "B": of_b}
        print("%s: A heard %s, B heard %s" % (name, of_a, of_b), flush=True)
        wrong.extend(name + ": " + one for one in
                     judge_sound("A", of_a, wanted, start) + judge_sound("B", of_b, wanted, start))

    async def enter(app, left):
        count = len(telegram.events)
        await app.start(left)
        await screen.wait(app, "Start Messaging", 60)
        screen.shot("start-" + app.name)
        await screen.click(app, "Start Messaging")
        await event("entered", 30, count)
        await asyncio.sleep(4)
        window = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(app.process.pid)],
                                capture_output=True, text=True, check=False).stdout.split()
        for one in window:
            subprocess.run(["xdotool", "windowsize", "--sync", one, "900", "700"], check=False, timeout=10)
            subprocess.run(["xdotool", "windowmove", one, str(left + 20), "40"], check=False, timeout=10)
        await asyncio.sleep(1)
        screen.shot("entered-" + app.name)
        screen.tree(app)

    async def ring():
        """A calls, B accepts."""
        since = len(telegram.events)
        await screen.click(a, "Call")
        await screen.click(a, "Start Call")
        await event("requested", 15, since)
        await event("ringing", 15, since)
        await screen.wait(b, "Accept", 15)
        screen.shot("ringing")
        await screen.click(b, "Accept")
        await event("confirmed", 20, since)
        return since

    async def end(since):
        await screen.click(a, "End Call")
        discarded = await event("discarded", 10, since)
        if discarded["reason"] != "phoneCallDiscardReasonHangup" or discarded["person"] != telegram.people[0]:
            wrong.append("the call ended with %s" % discarded)
        await asyncio.sleep(5)
        screen.shot("ended")

    async def refused(error, invitation="given"):
        """A calls and is refused; what the server saw from here on is this call's."""
        telegram.refusal, telegram.invitation = error, invitation
        since = len(telegram.events)
        await screen.click(a, "Call")
        await screen.click(a, "Start Call")
        await event("refused", 15, since)
        return since

    def counted(name, since, asked, sent, start=""):
        """The requests of the invitation since then: as many as wanted, by A, to the bot, for the chat with B."""
        a_id, b_id = telegram.people
        events = telegram.events[since:]
        asks = [one for one in events if one["event"] == "invitation asked"]
        sends = [one for one in events if one["event"] == "invitation sent"]
        result[name] = {"asked": len(asks), "sent": len(sends)}
        print("%s: asked %d, sent %d" % (name, len(asks), len(sends)), flush=True)
        if (len(asks), len(sends)) != (asked, sent):
            wrong.append("%s: asked %d, sent %d, wanted %d and %d" % (name, len(asks), len(sends), asked, sent))
        for one in asks:
            if (one["person"], one["bot"], one["peer"], one["query"]) != (
                    a_id, telenok_stand_server.BOT, b_id, ("invite-app en " + start).strip()):
                wrong.append("%s: asked for %s" % (name, one))
        for one in sends:
            if (one["person"], one["peer"], one["id"], one["asked"]) != (
                    a_id, b_id, "telenok-app-invite-v1", True):
                wrong.append("%s: sent %s" % (name, one))

    async def invitations():
        button, close = DRAWER["primary_button"], DRAWER["secondary_button"]

        # Another refusal has no invitation. The server's texts come during this call.
        since = await refused("USER_PRIVACY_RESTRICTED")
        await screen.wait(a, "OK")
        await asyncio.sleep(2)
        screen.shot("privacy")
        if screen.place(a, button) or screen.place(a, "Invite to Telenok"):
            wrong.append("the invitation is offered after a refusal by privacy")
        await screen.click(a, "OK")
        # A failed call lives for five seconds more, and «Call» only shows its window till then.
        await asyncio.sleep(6)
        counted("privacy", since, 0, 0)

        since = await refused("PARTICIPANT_VERSION_OUTDATED")
        await screen.wait(a, button)
        await asyncio.sleep(1)
        # The call's window must not stay over the invitation.
        if screen.place(a, "End Call"):
            wrong.append("the call's window is over the invitation")
        screen.shot("offered")
        screen.tree(a)
        for text in ("Stand title", "Stand description", "First fact", "Second fact"):
            if not screen.says(a, text):
                wrong.append("the invitation does not show «%s»" % text)
        counted("shown, not pressed", since, 0, 0)
        await screen.click(a, close)
        await asyncio.sleep(3)
        counted("closed", since, 0, 0)

        since = await refused("PARTICIPANT_VERSION_OUTDATED")
        await asyncio.sleep(1)
        await screen.click(a, button, times=2)
        await event("invitation sent", 15, since)
        await asyncio.sleep(4)
        screen.shot("sent-by-two-quick-presses")
        counted("two quick presses", since, 1, 1)
        for app in (a, b):
            if not screen.says(app, "Stand invitation 1"):
                wrong.append("%s does not see the invitation in the chat" % app.name)

        since = await refused("CALL_PROTOCOL_LAYER_INVALID")
        await asyncio.sleep(1)
        await screen.click(a, button)
        await event("invitation sent", 15, since)
        await asyncio.sleep(3)
        screen.shot("sent-again")
        counted("the next call", since, 1, 1)
        numbers = [one["random"] for one in telegram.events if one["event"] == "invitation sent"]
        if len(set(numbers)) != len(numbers):
            wrong.append("two invitations have one random id")

        for name, answer in (("the bot fails", "refused"), ("no such result", "another"),
                             ("the answer after 18 s", "late")):
            since = await refused("PARTICIPANT_VERSION_OUTDATED", answer)
            await asyncio.sleep(1)
            await screen.click(a, button)
            await event("invitation asked", 15, since)
            await screen.wait(a, "send the invitation", 20, screen.says)
            screen.shot("failed-" + answer)
            await screen.click(a, "OK")
            await asyncio.sleep(6 if answer == "late" else 2)
            counted(name, since, 1, 0)

        # A look-alike has the username.
        telegram.bot = telenok_stand_server.BOT + 1
        since = await refused("PARTICIPANT_VERSION_OUTDATED")
        await asyncio.sleep(1)
        await screen.click(a, button)
        await screen.wait(a, "send the invitation", 20, screen.says)
        screen.shot("failed-look-alike")
        await screen.click(a, "OK")
        await asyncio.sleep(2)
        counted("another bot by the username", since, 0, 0)

    async def lined():
        """The line of the chat after a refused call: one a day, its link sends the invitation."""
        def line():
            return [box for _, role, name, box, showing in screen.nodes(a.process.pid)
                    if showing and box.width > 0 and "on Telenok yet" in name]

        for number in (1, 2):
            since = await refused("PARTICIPANT_VERSION_OUTDATED")
            await screen.wait(a, DRAWER["primary_button"])
            await screen.click(a, DRAWER["secondary_button"])
            await asyncio.sleep(8)
            screen.shot("line-%d" % number)
            counted("line, call %d" % number, since, 0, 0)
        screen.tree(a)
        found = line()
        print("lines", [(one.x, one.y, one.width, one.height) for one in found], flush=True)
        if not screen.says(a, "on Telenok yet"):
            wrong.append("no line in the chat after the call")
        if found:
            since, box = len(telegram.events), found[-1]
            subprocess.run(["xdotool", "mousemove", str(box.x + box.width // 2), str(box.y + box.height * 3 // 4),
                            "sleep", "0.5", "click", "1"], check=True)
            await asyncio.sleep(5)
            screen.shot("line-pressed")
            counted("line, pressed", since, 1, 1)

    async def ruled():
        a_id, button = telegram.people[0], DRAWER["primary_button"]

        async def given(rules):
            """New rules: the app keeps the old ones for a minute."""
            if feed.version:
                await asyncio.sleep(62)
            feed.rules, feed.version, feed.exposures = rules, feed.version + 1, []

        def told(name, *events):
            seen = [one["event"] for one in feed.exposures]
            result["told, " + name] = seen
            print("%s: the server was told %s" % (name, seen), flush=True)
            if seen != list(events):
                wrong.append("%s: the server was told %s, wanted %s" % (name, seen, list(events)))
            if any(sorted(one) != ["event", "event_id", "revision", "variant"] or one["revision"] != feed.version
                   for one in feed.exposures):
                wrong.append("%s: %s" % (name, feed.exposures))

        # The control group sees the reason alone.
        await given([])
        since = await refused("PARTICIPANT_VERSION_OUTDATED")
        await screen.wait(a, "OK")
        await asyncio.sleep(4)
        screen.shot("control")
        if screen.place(a, button) or screen.place(a, "Invite to Telenok"):
            wrong.append("the control group is offered the invitation")
        await screen.click(a, "OK")
        await asyncio.sleep(2)
        counted("control", since, 0, 0)
        told("control", "call")

        await given([rule("ended", "sheet", "Rule after call", "send", "Send by rule")])
        since = await refused("PARTICIPANT_VERSION_OUTDATED")
        await screen.wait(a, "Rule after call")
        await asyncio.sleep(1)
        screen.shot("rule-sheet")
        screen.tree(a)
        if screen.place(a, button):
            wrong.append("the usual sheet is shown together with the rule's")
        counted("rule, not pressed", since, 0, 0)
        await screen.click(a, "Send by rule", times=2)
        await event("invitation sent", 15, since)
        await asyncio.sleep(3)
        screen.shot("rule-sent")
        counted("rule, two quick presses", since, 1, 1, feed.start(a_id))
        told("rule", "call", "shown", "tap_send", "sent")
        await screen.click(a, "OK")

        await given([rule("ringing", "banner", "Rule while ringing", "copy", "Copy by rule", show_delay_ms=700)])
        telegram.refusal = None
        since = len(telegram.events)
        await screen.click(a, "Call")
        await screen.click(a, "Start Call")
        await event("ringing", 15, since)
        await screen.wait(a, "Rule while ringing")
        await asyncio.sleep(1)
        screen.shot("rule-banner")
        screen.tree(a)
        await screen.click(a, "Later")
        await asyncio.sleep(1)
        screen.shot("rule-banner-closed")
        await screen.click(b, "Decline")
        await event("discarded", 10, since)
        await asyncio.sleep(5)
        counted("banner", since, 0, 0)
        told("banner", "call", "shown", "tap_close")
        screen.shot("after-banner")
        if screen.place(a, "Cancel"):  # The line was busy: its window waits.
            await screen.click(a, "Cancel")
            await asyncio.sleep(2)

        # One unknown word: the usual sheet, nothing is told.
        await given([rule("ended", "sheet", "Rule unknown", "teleport", "Teleport")])
        since = await refused("PARTICIPANT_VERSION_OUTDATED")
        await screen.wait(a, button)
        await asyncio.sleep(3)
        screen.shot("rule-unknown")
        if screen.place(a, "Rule unknown"):
            wrong.append("a rule with an unknown action is shown")
        await screen.click(a, button)
        await event("invitation sent", 15, since)
        await asyncio.sleep(2)
        counted("unknown rule", since, 1, 1)
        told("unknown rule")

    async def relayed():
        since = await ring()
        await asyncio.sleep(3)
        screen.shot("connected")
        screen.tree(a)
        screen.tree(b)
        await ears("call", 9, True, start=True)
        before = relay.connections
        # Heard without a break from 2 s before the cut to 14 s after it: the engine says its hello every 10 s.
        during = asyncio.create_task(listen("cut", 16))
        await asyncio.sleep(2)
        relay.cut()
        recorded = await during
        silence = {"A": longest_silence(recorded[0], TONES["B"]), "B": longest_silence(recorded[1], TONES["A"])}
        result["silence after the cut, ms"] = silence
        print("silence after the cut, ms: %s" % silence, flush=True)
        wrong.extend("%s heard nothing for %d ms after the cut" % (name, one)
                     for name, one in silence.items() if one > 2000)
        await ears("after the cut", 6, True)
        screen.shot("after-the-cut")
        result["relay"] = {"connections": relay.connections, "refused": relay.refused, "up": relay.up,
                           "down": relay.down}
        if before < 2 or relay.connections < before + 2:
            wrong.append("connections to the relay: %d before the cut, %d after" % (before, relay.connections))
        await end(since)

        # The control: tokens are neither given nor taken.
        feed.grants = False
        relay.tokens.clear()
        through = relay.connections
        since = await ring()
        await asyncio.sleep(3)
        await ears("without the relay", 6, False)
        screen.shot("without-the-relay")
        if relay.connections != through:
            wrong.append("the control went through the relay")
        await end(since)
        entered = [one["person"] for one in telegram.events if one["event"] == "relay token"]
        for person in telegram.people:
            if person not in entered:
                wrong.append("%d never got a relay token" % person)

    def key(*names):
        subprocess.run(["xdotool", "key", "--delay", "150", *names], check=False, timeout=10)

    def size(width, height):
        window = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(a.process.pid)],
                                capture_output=True, text=True, check=False).stdout.split()
        for one in window:
            subprocess.run(["xdotool", "windowsize", "--sync", one, str(width), str(height)], check=False, timeout=10)

    def wheel(x, y, times, button=5):
        subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "--repeat", str(times), "--delay", "40",
                        str(button)], check=False)

    async def step(name, *actions, close=0):
        """Presses the texts one after another and takes a picture; a failure doesn't stop the next steps."""
        try:
            for one in actions:
                await screen.click(a, one, 8)
                await asyncio.sleep(1.5)
        except Failed as error:
            wrong.append("%s: %s" % (name, error))
        screen.shot(name)
        screen.tree(a)
        for _ in range(close):
            key("Escape")
            await asyncio.sleep(0.7)

    async def look(theme):
        await step(theme + "-list")
        await step(theme + "-chat", "Stand B")
        await step(theme + "-compose", "New Message", close=1)
        await step(theme + "-new-chat", "New Message", "New Chat", close=1)
        await step(theme + "-calls", "Calls", close=1)
        await step(theme + "-profile", "Profile", close=2)
        wheel(150, 450, 40)
        await asyncio.sleep(1)
        await step(theme + "-list-end")
        await step(theme + "-list-top", "Chats")
        wheel(150, 450, 40)
        await asyncio.sleep(1)
        await step(theme + "-search", "Search", close=2)
        await step(theme + "-after-search")
        await step(theme + "-list-top-again", "Chats")
        size(380, 700)
        await asyncio.sleep(1)
        key("Escape")
        await asyncio.sleep(1)
        await step(theme + "-one-column")
        size(900, 700)
        await asyncio.sleep(1)

    async def pictures():
        await look("dark")
        await step("languages", "Profile", "Language", close=3)
        await step("settings", "Profile", "Chat Settings")
        wheel(470, 450, 6)
        await asyncio.sleep(1)
        await step("settings-tails-off")
        await step("settings-tails-on", "Message tails")
        await step("settings-no-calls", "Show Calls Tab")
        await step("settings-telegram-bar", "Telegram Tab Bar", close=3)
        await step("telegram-bar-list")
        await step("settings-back", "Main menu", "Settings", "Chat Settings")
        wheel(470, 450, 6)
        await asyncio.sleep(1)
        await step("settings-restored", "Telegram Tab Bar", "Show Calls Tab")
        wheel(470, 450, 40, 4)
        await asyncio.sleep(1)
        await step("theme-day", "Day", close=3)
        await look("light")
        await step("russian", "Profile", "Language", "Русский, Russian")
        old = a.process.pid
        key("Return")
        for _ in range(60):
            await asyncio.sleep(0.5)
            found = subprocess.run(["pgrep", "-x", a.binary.name], capture_output=True, text=True,
                                   check=False).stdout.split()
            fresh = [int(one) for one in found if int(one) != old]
            if fresh and a.process.poll() is not None:
                a.process = Restarted(fresh[-1])
                a.processes.append(a.process)
                break
        else:
            wrong.append("no restart after the change of the language")
        await asyncio.sleep(8)
        await step("russian-list")
        await step("russian-settings", "Профиль", "Chat Settings")
        wheel(470, 450, 6)
        await asyncio.sleep(1)
        await step("russian-tabs")

    def numbers():
        """What the app holds open, and its own limit."""
        proc = Path("/proc/%d" % a.process.pid)
        limits = [one.split()[3:5] for one in (proc / "limits").read_text().splitlines()
                  if one.startswith("Max open files")][0]
        status = dict(one.split(":", 1) for one in (proc / "status").read_text().splitlines() if ":" in one)
        return {"files": len(list((proc / "fd").iterdir())), "limit": limits,
                "threads": int(status["Threads"]), "memory": status["VmRSS"].strip()}

    async def many(count):
        """Enters with `count` accounts, then starts the app again with all of them."""
        result["accounts"] = {1: numbers()}
        for number in range(2, count + 1):
            since = len(telegram.events)
            await screen.click(a, "Profile")
            await screen.click(a, "Profile menu")
            await screen.click(a, "Add Account")
            await event("entered", 40, since)
            await asyncio.sleep(1.5)
            if a.process.poll() is not None:
                raise Failed("the app ended with %s at account %d" % (a.process.returncode, number))
            if number in (2, 7) or number % 10 == 0:
                await asyncio.sleep(3)
                result["accounts"][number] = numbers()
                screen.shot("accounts-%d" % number)
        await step("accounts-settings", "Profile")
        await step("accounts-full", "Profile menu")
        if screen.place(a, "Add Account"):
            wrong.append("a hundred accounts and still a button to add one")
        for _ in range(3):
            key("Escape")
            await asyncio.sleep(0.7)
        await step("accounts-menu", "Main menu")
        wheel(150, 450, 60)
        await asyncio.sleep(1)
        await step("accounts-menu-end", close=2)
        old = a.process
        a.launch("-quit").wait(30)
        old.wait(60)
        began = time.monotonic()
        a.launch()
        await screen.wait(a, "Chats", 180)
        result["seconds to the window again"] = round(time.monotonic() - began, 1)
        await asyncio.sleep(20)
        result["accounts"]["again"] = numbers()
        await step("accounts-again")
        await step("accounts-again-menu", "Main menu", close=2)
        if "Too many open files" in (out / "app-A.log").read_text(errors="replace"):
            wrong.append("too many open files")

    async def wheels():
        """A turn of the wheel must move the chats alike over them and over the bar."""
        moved = {}
        for name, y in (("chats", 450), ("bar", 690)):
            wheel(186, y, 40, 4)
            await asyncio.sleep(1)
            before = await screen.wait(a, "Elena")
            wheel(186, y, 1)
            await asyncio.sleep(1)
            screen.shot("wheel-" + name)
            after = await screen.wait(a, "Elena")
            moved[name] = before[1] - after[1]
        result["moved by the wheel"] = moved
        if moved["chats"] < 10 or abs(moved["chats"] - moved["bar"]) > 3:
            wrong.append("the wheel moves the chats by %(chats)d and over the bar by %(bar)d" % moved)

    async def numbers_typed():
        """What goes to the server after a number is typed or pasted on the screen of the entrance."""
        await a.start(0)
        await screen.click(a, "Start Messaging", 60)
        await screen.click(a, "Log in using phone number", 40)
        await asyncio.sleep(3)
        screen.shot("number")
        screen.tree(a)

        def fields():
            found = sorted((box.x, box.y, box.width, box.height)
                           for _, role, _, box, showing in screen.nodes(a.process.pid)
                           if role in ("text", "entry", "password text") and showing and box.width > 0)
            if len(found) != 2:
                raise Failed("%d fields instead of the code and the number: %s" % (len(found), found))
            return found

        def into(field):
            x, y, width, height = fields()[field]
            subprocess.run(["xdotool", "mousemove", str(x + width // 2), str(y + height // 2), "click", "1"],
                           check=True)

        def types(text):
            subprocess.run(["xdotool", "type", "--delay", "60", text], check=True, timeout=20)

        def copy(text):
            subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        code, number = 0, 1
        result["numbers"] = []
        # The field, the code and the number that are there, what is done, the number the server must get.
        for field, old_code, old_number, how, text, wanted in (
                (code, "7", "", "paste", "+375291234567", "375291234567"),
                (code, "7", "", "paste", "375291234567", "375291234567"),
                (code, "55", "", "paste", "+55 79 91234-5678", "5579912345678"),
                (code, "7", "", "paste", "+9607712345", "9607712345"),
                (code, "7", "", "paste", "8 912 345-67-89", "79123456789"),
                (code, "7", "9123456789", "paste", "+4915112345678", "4915112345678"),
                (number, "7", "", "paste", "+375291234567", "375291234567"),
                (number, "7", "", "paste", "8 912 345-67-89", "79123456789"),
                (number, "7", "", "paste", "+99966 12345", "9996612345"),
                (number, "7", "9123456789", "paste", "+4915112345678", "4915112345678"),
                (number, "7", "9123456789", "undo", "+375291234567", "375291234567"),
                (number, "7", "", "type", "89123456789", "79123456789"),
                (number, "375", "", "type", "291234567", "375291234567")):
            into(number)
            key("ctrl+a", "BackSpace")
            into(code)
            key("ctrl+a")
            types(old_code)
            await asyncio.sleep(0.5)
            into(number)
            if old_number:
                types(old_number)
            into(field)
            if how == "type":
                types(text)
            else:
                copy(text)
                key(*(("ctrl+a", "BackSpace", "ctrl+z") if how == "undo" else ("ctrl+a",)), "ctrl+v")
            await asyncio.sleep(0.7)
            name = "%s %s over +%s %s in the %s" % (how, text, old_code, old_number, ("code", "number")[field])
            screen.shot("number-%s" % wanted)
            since = len(telegram.events)
            key("Return")
            got = None
            for _ in range(80):
                got = next((one["number"] for one in telegram.events[since:] if one["event"] == "number"), None)
                if got:
                    break
                await asyncio.sleep(0.1)
            sent = re.sub(r"\D", "", got or "")
            result["numbers"].append({"case": name, "sent": got, "wanted": wanted})
            if sent != wanted:
                wrong.append("%s: the server got %s instead of %s" % (name, got, wanted))
            await asyncio.sleep(1)

    async def showcase():
        """One large picture in Russian."""
        def named(app, text):
            for _, role, name, box, showing in screen.nodes(app.process.pid):
                first = name.strip().split("\n")[0].lower()
                if role != "list" and showing and box.width > 0 and (
                        first == text.lower() or first.startswith(text.lower() + ",")):
                    return box.x + box.width // 2, box.y + box.height // 2
            return None

        async def press(*texts, seconds=30):
            def any_of(app, _):
                return next(filter(None, (named(app, one) for one in texts)), None)
            x, y = await screen.wait(a, texts[0], seconds, any_of)
            # A list takes a row only after the mouse has moved over it, a jump is not enough.
            subprocess.run(["xdotool", "mousemove", str(x - 4), str(y - 2), "sleep", "0.1", "mousemove", str(x), str(y),
                            "sleep", "0.2", "click", "1"], check=True)
            await asyncio.sleep(3)

        a.options, a.lang = ["-scale", "100"], "ru_RU.UTF-8"
        if mode == "notice":
            fixture = folder / "notice.json"
            fixture.write_text(json.dumps(NOTICE, ensure_ascii=False))
            os.environ["TELENOK_NOTICE_FIXTURE"] = str(fixture)
        await a.start(0)
        link, begin = (telegram.russian[one]["value"] for one in ("lng_switch_to_this", "lng_start_msgs"))
        for _ in range(60):  # It may start in Russian by itself.
            if named(a, begin):
                break
            if named(a, link):
                await press(link)
            await asyncio.sleep(1)
        screen.shot("start")
        since = len(telegram.events)
        await press(begin, "Start Messaging")
        await event("entered", 30, since)
        await asyncio.sleep(4)
        size(1120, 740)
        window = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(a.process.pid)],
                                capture_output=True, text=True, check=False).stdout.split()
        for one in window:
            subprocess.run(["xdotool", "windowmove", one, "430", "170"], check=False, timeout=10)
        await asyncio.sleep(2)
        screen.shot("chats")
        screen.tree(a)
        await press("Лена")
        # The stand reads the screen as a screen reader does, people have no such line over the chats.
        subprocess.run("xprop -id $(xdotool getactivewindow) WM_CLASS; xdotool getactivewindow getwindowgeometry",
                       shell=True, check=False, timeout=10)
        place = subprocess.run(["xdotool", "getactivewindow", "getwindowgeometry", "--shell"], capture_output=True,
                               text=True, check=False).stdout
        at = {one.split("=")[0]: int(one.split("=")[1]) for one in place.split() if one[:2] in ("X=", "Y=", "WI", "HE")}
        print("window", at, flush=True)

        async def click(x, y):
            subprocess.run(["xdotool", "mousemove", str(x), str(y), "sleep", "0.2", "click", "1"], check=True)
            await asyncio.sleep(2)

        async def away():
            subprocess.run(["xdotool", "mousemove", "1900", "700"], check=False)
            await asyncio.sleep(2)

        # A shadow of the window may be a part of it.
        edge = (at["WIDTH"] - 1120) // 2 if at["WIDTH"] > 1120 else 0
        left, top, right = at["X"] + edge, at["Y"] + edge, at["X"] + at["WIDTH"] - edge
        await click(right - 50, top + 50)
        await press("Отключить", "Disable")
        await away()
        screen.shot("no-reader-line")
        if named(a, "Поделиться контактом"):
            await click(right - 36, top + 59)
        await away()
        screen.shot("dark")

        async def end_of_list(name):
            wheel(left + 200, top + 400, 30)
            await away()
            screen.shot(name)
            wheel(left + 200, top + 400, 30, button=4)

        async def night():
            await click(left + 36, top + 59)
            await press(telegram.russian["lng_menu_night_mode"]["value"], "Night Mode")
            off = telegram.russian["lng_settings_auto_night_disable"]["value"]
            if named(a, off):  # The night has followed the system.
                screen.shot("night-question")
                await press(off)
            subprocess.run(["xdotool", "key", "Escape"], check=False)
            await away()

        async def chat_settings(name):
            await press("Профиль", "Настройки")
            await press(telegram.russian["lng_settings_section_chat_settings"]["value"])
            await away()
            screen.shot(name)

        async def noticed():
            """The card of our server above the chats, and «Invite a Friend» among attachments."""
            def row():
                return next(box for _, role, name, box, showing in screen.nodes(a.process.pid)
                            if role != "list" and showing and box.width > 200 and name.strip().startswith("Лена,"))

            def card():
                """The middle of what is between the search and the first chat, and the column's right edge."""
                first = row()
                return first.x + first.width, (top + 70 + first.y) // 2, first.y - top - 70

            screen.tree(a)
            edge_x, middle, height = card()
            print("card", edge_x, middle, height, flush=True)
            if height < 30:
                wrong.append("no card above the chats: %d" % height)
            await night()
            await press("Лена")
            await away()
            screen.shot("notice-light")
            subprocess.run(["xdotool", "mousemove", str(edge_x + 24), str(at["Y"] + at["HEIGHT"] - edge - 24)], check=True)
            await asyncio.sleep(3)
            screen.shot("attach")
            await away()
            await click(left + 150, middle)
            await away()
            screen.shot("notice-pressed")
            subprocess.run(["xdotool", "key", "--delay", "500", "Escape", "Escape"], check=False)
            await asyncio.sleep(2)
            await click(edge_x - 20, middle)
            await away()
            screen.shot("notice-closed")
            if card()[2] >= 30:
                wrong.append("the card is there after its cross")
            a.process.send_signal(signal.SIGTERM)
            await asyncio.sleep(5)
            a.launch()
            await asyncio.sleep(15)
            screen.shot("notice-after-restart")
            if card()[2] >= 30:
                wrong.append("the closed card is back after a restart")
            await invited()

        async def invited():
            """«Invite a Friend» up to the message: the menu, a chat of the box, the text, one sending."""
            def sent():
                return [one for one in telegram.events if one["event"] == "message sent"]

            def in_box():
                return next(((box.x + 60, box.y + box.height // 2)
                             for _, role, name, box, showing in screen.nodes(a.process.pid)
                             if role != "list" and showing and 0 < box.width < 600 and box.x > left + 150
                             and re.split(r"[,\n]", name.strip())[0] == "Аня"), None)

            await press("Лена")
            row = next(box for _, role, name, box, showing in screen.nodes(a.process.pid)
                       if role != "list" and showing and box.width > 200 and name.strip().startswith("Лена,"))
            clip_x, clip_y = row.x + row.width + 24, at["Y"] + at["HEIGHT"] - edge - 24
            subprocess.run(["xdotool", "mousemove", str(clip_x), str(clip_y)], check=True)
            await asyncio.sleep(3)
            subprocess.run(["xdotool", "mousemove", str(clip_x + 96), str(clip_y - 157), "sleep", "0.5", "click", "1"],
                           check=True)
            await asyncio.sleep(3)
            screen.shot("invite-whom")
            screen.tree(a)
            where = in_box()
            if where is None:
                wrong.append("no box of chats after Invite a Friend")
                return
            subprocess.run(["xdotool", "mousemove", str(where[0] - 4), str(where[1] - 2), "sleep", "0.2", "mousemove",
                            str(where[0]), str(where[1]), "sleep", "0.2", "click", "1"], check=True)
            await asyncio.sleep(3)
            screen.shot("invite-text")
            if sent():
                wrong.append("the invitation is sent before the person sends it")
            subprocess.run(["xdotool", "key", "Return"], check=True)
            await asyncio.sleep(4)
            screen.shot("invite-sent")
            print("invitation", sent(), flush=True)
            if len(sent()) != 1 or sent()[0]["name"] != "Аня" or "https://telenok.me" not in sent()[0]["text"]:
                wrong.append("not one invitation to the chosen chat: %s" % sent())

        if mode == "notice":
            return await noticed()

        await end_of_list("end-dark")
        await chat_settings("settings-dark")
        subprocess.run(["xdotool", "key", "--delay", "500", "Escape", "Escape"], check=False)
        await asyncio.sleep(1)
        await night()
        await press("Лена")
        await away()
        screen.shot("light")
        await end_of_list("end-light")
        await chat_settings("settings-light")
        old = a.process.pid
        await press("Как в Telegram")
        screen.shot("restart")
        await press(telegram.russian["lng_settings_restart_now"]["value"], "Restart")
        for _ in range(60):
            found = subprocess.run(["pgrep", "-x", a.binary.name], capture_output=True, text=True,
                                   check=False).stdout.split()
            fresh = [int(one) for one in found if int(one) != old]
            if fresh and a.process.poll() is not None:
                a.process = Restarted(fresh[-1])
                a.processes.append(a.process)
                break
            await asyncio.sleep(0.5)
        else:
            raise Failed("no restart after the change of the look")
        await asyncio.sleep(8)
        if os.environ.get("SHOWCASE_WHY"):
            async def tries(name):
                """What opens a chat after a start: a mouse over it, a click, another chat, the keys."""
                where = named(a, "Аня")
                subprocess.run(["xdotool", "mousemove", str(where[0] - 9), str(where[1]), "sleep", "0.3", "mousemove",
                                str(where[0]), str(where[1])], check=True)
                await asyncio.sleep(1)
                screen.shot(name + "-over")
                subprocess.run(["xdotool", "click", "1"], check=True)
                await asyncio.sleep(2)
                screen.shot(name + "-first-click")
                subprocess.run(["xdotool", "click", "1"], check=True)
                await asyncio.sleep(2)
                screen.shot(name + "-second-click")
                await press("Лена")
                screen.shot(name + "-lena")
                await press("Папа")
                screen.shot(name + "-papa")
                await press("Лена")
                screen.shot(name + "-lena-again")
                print(name, "events", telegram.events[-3:], "unanswered", telegram.unanswered, flush=True)

            await tries("changed")
            a.process.send_signal(signal.SIGTERM)
            await asyncio.sleep(5)
            a.launch()
            await asyncio.sleep(12)
            size(1120, 740)
            await tries("started")
            return
        # Telegram Desktop opens its settings after such a restart, a click beside them closes them.
        await click(left + 40, top + 440)
        await asyncio.sleep(1)
        await press("Лена")
        await away()
        screen.shot("telegram-light")
        await night()
        await press("Лена")  # Escape has closed the chat too.
        await away()
        screen.shot("telegram-dark")

    if mode == "numbers":
        telegram.waiting = []
    if mode == "accounts":
        telegram.people = [1000001 + i for i in range(100)]
        telegram.waiting = list(telegram.people)
    if mode not in ("showcase", "notice", "line"):
        telegram.crowd = ["Anna", "Boris", "Clara", "David", "Elena", "Felix", "Greta", "Hugo", "Irina", "Jonas",
                          "Klara", "Leo", "Maria", "Nikita", "Olga", "Peter"]
    try:
        if mode == "numbers":
            await numbers_typed()
        elif mode in ("showcase", "notice"):
            await showcase()
        elif mode == "line":
            await enter(a, 0)
            await enter(b, 960)
            await screen.click(a, "Stand B")
            await asyncio.sleep(2)
            await lined()
        else:
            await enter(a, 0)
            await (many(100) if mode == "accounts" else wheels() if mode == "wheel" else pictures())
        for app in (a,):
            if app.process.poll() is not None:
                wrong.append("%s ended with %s" % (app.name, app.process.returncode))
    except Failed as error:
        wrong.append(str(error))
    finally:
        screen.shot("last")
        for app in (a, b):
            result["journal " + app.name] = app.journal() if app.process else []
            if app.process and app.process.poll() is None:
                screen.tree(app)
            app.stop()
            for one in sorted(app.folder.glob("data/*log*.txt")) if app.process else []:
                (out / ("%s-%s" % (app.name, one.name))).write_bytes(one.read_bytes()[-2000000:])
        result.update(wrong=wrong, events=telegram.events, feed=feed.asked, unanswered=telegram.unanswered)
        (out / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print("\n".join("FAIL " + one for one in wrong) or "ok", flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare"] and len(sys.argv) == 4:
        prepare(Path(sys.argv[2]), sys.argv[3])
    elif sys.argv[1:2] in (["run"], ["invite"], ["rules"], ["accounts"], ["wheel"], ["numbers"], ["showcase"], ["notice"], ["line"]) and len(sys.argv) == 6:
        sys.exit(asyncio.run(run(*(Path(one).resolve() for one in sys.argv[2:]), sys.argv[1])))
    else:
        sys.exit(__doc__)
