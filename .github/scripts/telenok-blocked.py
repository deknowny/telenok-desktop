#!/usr/bin/env python3
"""The app of a stored build where Telegram is closed: does mthell find a way, is it started anew in silence.

usage: telenok-blocked.py <app> <work folder> <under_the_app|from_the_start|nothing_then_all>      on Linux as the group `blocked`, sudo without a password

Only for a runner of CI. On Linux the rules are for that group alone, on Windows Telegram's networks are led nowhere
for the whole machine. Nobody signs in: the start page asks Telegram for its config,
and the app itself tells the silence ("Telegram does not answer", a minute without answers). Packets are dropped, not
refused, as censors do. Only the kinds of the ways are printed, never addresses.
"""
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time

TELEGRAM = ("149.154.160.0/20,91.108.4.0/22,91.108.8.0/22,91.108.12.0/22,91.108.16.0/22,91.108.20.0/22,91.108.56.0/22,"
            "91.105.192.0/23,185.76.151.0/24")
SILENT, ROUTE = "Telegram does not answer", r"Telenok Net: route (\w+), dc"
AROUND = {"gateway", "public"}
WINDOWS = os.name == "nt"


def rules(*lines):
    """What the app cannot do: replaces what was before."""
    for tables in ("iptables", "ip6tables"):
        subprocess.run(["sudo", tables, "-F", "BLOCKED"], check=True)
    for line in lines:
        subprocess.run(["sudo", "iptables", "-A", "BLOCKED", *line.split()], check=True)
    # There is no IPv6 for the app at all: the machine has none to compare with.
    subprocess.run(["sudo", "ip6tables", "-A", "BLOCKED", "-j", "DROP"], check=True)


def powershell(script):
    done = subprocess.run(["powershell", "-NoProfile", "-Command", "$ErrorActionPreference = 'Stop'; " + script],
                          capture_output=True, text=True)
    if done.returncode:
        print(done.stderr[-1500:])
        sys.exit("failed: powershell")


def lead(away):
    """Windows: Telegram's networks into the loopback, where nobody answers, or back as they were."""
    networks = ",".join("'%s'" % one for one in TELEGRAM.split(","))
    script = "Get-NetRoute -DestinationPrefix %s -ErrorAction SilentlyContinue | Remove-NetRoute -Confirm:$false; " % networks
    if away:
        script += ("foreach ($one in %s) { New-NetRoute -DestinationPrefix $one -InterfaceIndex 1 -NextHop 0.0.0.0 "
                   "-RouteMetric 1 -PolicyStore ActiveStore | Out-Null }; " % networks)
    powershell(script + "exit 0")  # No routes to take away is no error.


def cut(process):
    """Windows keeps the connections that are there on their old way: these go silent by their own ports."""
    powershell("$ports = @(Get-NetTCPConnection -OwningProcess %d -State Established -ErrorAction SilentlyContinue | "
               "Where-Object { $_.RemoteAddress -notlike '127.*' } | ForEach-Object { $_.LocalPort } | Sort-Object -Unique); "
               "if (!$ports) { throw 'no connections to cut' }; "
               "Set-NetFirewallProfile -All -Enabled True -DefaultInboundAction Allow -DefaultOutboundAction Allow; "
               "foreach ($way in 'Outbound', 'Inbound') { New-NetFirewallRule -DisplayName 'Silent' -Direction $way "
               "-Action Block -Protocol TCP -LocalPort $ports -RemoteAddress %s | Out-Null }; exit 0"
               % (process.pid, ",".join("'%s'" % one for one in TELEGRAM.split(","))))


def silent():
    """Telegram neither answers nor refuses."""
    begin = time.monotonic()
    try:
        socket.create_connection(("149.154.167.51", 443), 12).close()
        result = "answers"
    except TimeoutError:
        result = "silent"
    except OSError as error:
        result = "refused, %s" % error.errno
    print("Telegram: %s, %.1f s" % (result, time.monotonic() - begin), flush=True)
    return result == "silent"


def opened():
    if WINDOWS:
        lead(False)
    else:
        rules()


def closed():
    if WINDOWS:
        lead(True)
    else:
        rules("-d %s -j DROP" % TELEGRAM)
    if not silent():
        sys.exit("failed: Telegram is not closed")


class Failed(Exception):
    pass


def shown(line):
    """A line of the engine without addresses, names, keys and which of the proxies it was."""
    line = re.sub(r"\b([pw])[0-9a-f]{12}\b", r"\1#", line)
    line = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b(:\d+)?", "<ip>", line)
    line = re.sub(r"\b[\w-]+(\.[\w-]+)*\.[a-z]{2,}\b", "<name>", line, flags=re.IGNORECASE)
    line = re.sub(r"[0-9A-Za-z+/=_-]{24,}", "<key>", line)
    counts = {}

    def once(found):
        counts[found[0]] = counts.get(found[0], 0) + 1
        return ""
    line = re.sub(r"\b[pw]#[^,()]*", once, line)
    line = re.sub(r"(, )+", ", ", line)
    return line[:600] + "".join(" | %d x %s" % (count, what.strip()) for what, count in counts.items())


# What the sessions say of their connections: only these words are printed, nothing of what follows them.
STEPS = re.compile("|".join((
    r"Connection Info: Connecting to -?\d+", r"Restarting after error in connection, error code: -?\d+",
    r"Error packet received, code = -?\d+", r"Socket (?:error|read return) -?\d*", r"Socket \w+", r"Dc type changed",
    r"auth_key id for dc -?\d+ changed", r"unbound key creation succeed", r"Special endpoint received", r"Valid pq response",
    r"Error: [A-Za-z -]+", r"sending Req_pq for \w+", r"dc -?\d+ (?:result|not sending)", r"MTP Info: can't connect", r"MTP Info: bad connection", r"MTP Info: immediate restart",
    r"MTP Info: restarting Connection", r"MTP Info: restart timeout", r"This connection marked as (?:not )?old",
    r"Could not send ping for some seconds", r"AuthKey Info: No key in updateAuthKey\(\), (?:creating|but someone)",
    r"AuthKey Info: sending (?:Req_\w+|request)", r"AuthKey Info: receiving (?:Req_\w+ answer|answer for \w+)", r"AuthKey Error",
    r"Connection Info: [A-Za-z -]+", r"TCP Info: [A-Za-z -]+", r"TCP Error: [A-Za-z -]+", r"MTP Error: [A-Za-z -]+",
    r"Message Info: (?:new server session created|pong received|bad server salt)", r"MTP Info: sending ping")))


class App:
    def __init__(self, app, folder):
        self.app, self.folder = app, folder
        folder.mkdir()
        self.run()

    def run(self):
        for log in [*self.folder.glob("log*.txt"), *self.folder.glob("DebugLogs/*.txt")]:
            log.unlink()  # The app begins a new one at each start.
        self.started = time.monotonic()
        self.process = subprocess.Popen([str(self.app), "-debug", "-workdir", str(self.folder)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def lines(self):
        found = []
        for log in sorted(self.folder.glob("log*.txt")):
            found += [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if "Telenok Net" in line]
        return found

    def engine(self):
        for log in sorted(self.folder.glob("DebugLogs/log*.txt")):
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                if "Telenok Net: [" in line:
                    yield shown(line)

    def steps(self):
        for log in sorted(self.folder.glob("DebugLogs/*.txt")):
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                when, found = re.match(r"\[(\d\d:\d\d:\d\d\.\d+) (\d\d)-", line), STEPS.search(line)
                if when and found:
                    yield "step %s %s %s" % (when[1], when[2], found[0])

    def routes(self, after=0):
        return [found[1] for line in self.lines()[after:] if (found := re.search(ROUTE, line))]

    def until(self, what, seconds, done):
        begin = time.monotonic()
        while time.monotonic() - begin < seconds:
            if self.process.poll() is not None:
                self.fail("the app ended")
            if done():
                print("ok: %s, %.0f s" % (what, time.monotonic() - begin), flush=True)
                return
            time.sleep(0.1)
        self.fail(what)

    def quiet(self, what, seconds, after):
        """The app would say it if nobody answered."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.process.poll() is not None:
                self.fail("the app ended")
            if any(SILENT in line for line in self.lines()[after:]):
                self.fail(what)
            time.sleep(1)
        print("ok:", what, flush=True)

    def fail(self, what):
        print(*self.lines(), sep="\n")
        print("-- the engine", *list(self.engine())[-120:], sep="\n")
        print("-- the sessions", *list(self.steps())[:900], sep="\n")
        self.process.kill()
        self.process.wait()
        print("failed:", what, flush=True)
        raise Failed(what)

    def stop(self):
        self.process.kill()
        self.process.wait()
        print("ways:", self.routes(), flush=True)


def under_the_app(exe, work):
    print("== the network is open, then Telegram is closed under the running app", flush=True)
    opened()
    one = App(exe, work / "open")
    one.until("a direct way", 60, lambda: "direct" in one.routes())
    one.quiet("Telegram answers", 80, 0)
    seen = len(one.lines())
    closed()
    if WINDOWS:
        cut(one.process)
    one.until("a way around", 240, lambda: AROUND & set(one.routes(seen)))
    one.quiet("Telegram answers by it", 80, len(one.lines()))
    one.stop()


def from_the_start(exe, work):
    closed()
    print("== Telegram is closed from the first start", flush=True)
    for turn in range(3):
        two = App(exe, work / ("closed-%d" % turn))
        two.until("a way around", 120, lambda: AROUND & set(two.routes()))
        print("FIRST CONNECTION: %.1f s" % (time.monotonic() - two.started), flush=True)
        if not turn:
            two.quiet("Telegram answers by it", 80, len(two.lines()))
        if "direct" in two.routes():
            two.fail("a direct way through a closed network: the rules do not work")
        two.stop()
    two.run()
    two.until("a way around", 120, lambda: AROUND & set(two.routes()))
    print("THE NEXT START: %.1f s" % (time.monotonic() - two.started), flush=True)
    two.quiet("Telegram answers after it", 80, len(two.lines()))
    two.stop()


def nothing_then_all(exe, work):
    print("== nothing is open, then all is", flush=True)
    rules("-m addrtype ! --dst-type LOCAL -j DROP")
    three = App(exe, work / "nothing")
    three.until("mthell is started anew", 120, lambda: any(SILENT in line for line in three.lines()))
    if three.routes():
        three.fail("a way through a closed network: the rules do not work")
    seen = len(three.lines())
    opened()
    three.until("a way when the network is back", 180, lambda: three.routes(seen))
    three.quiet("Telegram answers by it", 150, len(three.lines()))  # The second pause is of two minutes.
    three.stop()


def main(app, work, case):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    work.mkdir(parents=True)
    exe = work / "app" / ("Telenok.exe" if WINDOWS else "Telenok")
    exe.parent.mkdir()
    shutil.copy2(app, exe)
    exe.chmod(0o755)

    try:
        CASES[case](exe, work)
    except Failed as error:
        sys.exit("failed: %s" % error)
    print("BLOCKED: a way is found")


CASES = {one.__name__: one for one in (under_the_app, from_the_start, nothing_then_all)}


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[3] not in CASES:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
