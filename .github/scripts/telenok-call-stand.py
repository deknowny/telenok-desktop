#!/usr/bin/env python3
"""Calls of two Telenok Desktop clients through a calls relay, all on this machine.

usage: telenok-call-stand.py <test_telenok_call_stand> <out dir> [chain calls]

With a number, instead: that many calls one after another, timed from the answer (CHAIN below).

Starts what a call needs and judges the calls of the test program (Telegram/SourceFiles/tests/
test_telenok_call_stand.cpp: the application's RelayTunnel and tgcalls, a tone for a microphone):

- a relay: WebSocket over TLS with a certificate made here, the wire format of the calls relay;
- a reflector as Telegram's and coturn. The clients are told their addresses in 203.0.113.0/24, which
  exist nowhere: only the relay knows where they really are. So a call can connect through it alone,
  and the same call without the relay must fail.

Everything secret (token, keys, certificate) is made for the run. Needs openssl; without turnserver (Windows) there are no
TURN calls, and only there.
"""
import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time

REFLECTOR = ("203.0.113.10", 599)
TURN = ("203.0.113.20", 3478)
OPEN, OPENED, DATA, CLOSE = 1, 2, 3, 4
# From the answer, seconds: until Telegram confirms the call, and until our server gives the token. As measured in
# calls of the released app: its first call signs in to our server, the next ones only ask for a token.
KEYS = 0.7
CHAIN = {"next-call": 0.45, "first-call": 2.9, "first-call-slow": 4.7}
FORBIDDEN = 1
GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Reflector(asyncio.DatagramProtocol):
    """A hello (tag, 12 bytes of 0xff) registers its sender's tag and is echoed; data goes to its tag."""

    def __init__(self):
        self.clients = {}

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, source):
        if len(data) >= 28 and data[16:28] == b"\xff" * 12:
            self.clients[data[:16]] = source
            self.transport.sendto(data, source)
        elif len(data) > 24 and data[:16] in self.clients:
            self.transport.sendto(data, self.clients[data[:16]])


class Channel(asyncio.DatagramProtocol):
    def __init__(self, received):
        self.received = received

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, source):
        self.received(data)

    def error_received(self, error):
        pass


class Relay:
    def __init__(self, tokens, places, cut_after):
        self.tokens = tokens
        self.places = places
        self.cut_after = cut_after
        self.connections = 0
        self.refused = 0
        self.up = 0
        self.down = 0
        self.writers = set()
        self.voice = {}  # When each connection brought its first voice packet.

    def cut(self):
        for writer in list(self.writers):
            writer.transport.abort()

    async def serve(self, reader, writer):
        channels = {}
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            headers = {}
            for line in head.split(b"\r\n")[1:]:
                name, _, value = line.partition(b":")
                headers[name.strip().lower()] = value.strip()
            if headers.get(b"authorization", b"").removeprefix(b"Bearer ").decode() not in self.tokens:
                self.refused += 1
                writer.write(b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
                return
            accept = base64.b64encode(hashlib.sha1(headers[b"sec-websocket-key"] + GUID).digest())
            writer.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                         b"Connection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
            self.writers.add(writer)
            self.connections += 1
            if self.cut_after and self.connections == 1:
                asyncio.get_running_loop().call_later(self.cut_after, self.cut)
            while True:
                opcode, body = await self.frame(reader)
                if opcode == 8:
                    return
                if opcode == 2 and len(body) >= 3:
                    await self.message(body, channels, writer)
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            pass
        finally:
            self.writers.discard(writer)
            for channel in channels.values():
                channel.close()
            writer.close()

    @staticmethod
    async def frame(reader):
        first, second = await reader.readexactly(2)
        size = second & 0x7F
        if size == 126:
            size, = struct.unpack(">H", await reader.readexactly(2))
        elif size == 127:
            size, = struct.unpack(">Q", await reader.readexactly(8))
        mask = await reader.readexactly(4) if second & 0x80 else bytes(4)
        body = await reader.readexactly(size)
        return first & 0x0F, bytes(byte ^ mask[i % 4] for i, byte in enumerate(body))

    @staticmethod
    def send(writer, body):
        if writer.is_closing():
            return
        size = len(body)
        header = bytes([0x82, size]) if size < 126 else b"\x82\x7e" + struct.pack(">H", size)
        writer.write(header + body)

    async def message(self, body, channels, writer):
        op, number = struct.unpack(">BH", body[:3])
        if op == OPEN:
            place = None
            if len(body) == 10 and body[3] == 4:
                place = self.places.get((socket.inet_ntoa(body[4:8]), int.from_bytes(body[8:10], "big")))
            if place is None:
                self.send(writer, struct.pack(">BHB", CLOSE, number, FORBIDDEN))
                return

            def received(data):
                self.down += 1
                self.send(writer, struct.pack(">BH", DATA, number) + data)

            channels[number], _ = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: Channel(received), remote_addr=place)
            self.send(writer, struct.pack(">BH", OPENED, number))
        elif op == DATA and number in channels:
            self.up += 1
            # After a reflector's header: SRTP, not SRTCP (RFC 7983, RFC 5761).
            if len(body) > 28 and 128 <= body[27] <= 191 and not 192 <= body[28] <= 223:
                self.voice.setdefault(id(writer), time.monotonic())
            channels[number].sendto(body[3:])
        elif op == CLOSE and number in channels:
            channels.pop(number).close()


def own_address():
    """This machine's address: coturn does not relay to the loopback. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


def certificate(folder):
    def openssl(*arguments):
        subprocess.run(["openssl", *arguments], check=True, capture_output=True, cwd=folder)
    (folder / "ca.cnf").write_text(
        "[req]\ndistinguished_name=name\nx509_extensions=ca\n[name]\n[ca]\nbasicConstraints=critical,CA:TRUE\n"
        "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n")
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=Call stand CA",
            "-config", "ca.cnf", "-keyout", "ca.key", "-out", "ca.pem")
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost", "-keyout", "relay.key",
            "-out", "relay.csr")
    (folder / "relay.ext").write_text(
        "subjectAltName=DNS:localhost,DNS:api.telenok.me\nbasicConstraints=CA:FALSE\n"
        "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n")
    openssl("x509", "-req", "-days", "2", "-in", "relay.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
            "-CAcreateserial", "-extfile", "relay.ext", "-out", "relay.pem")
    if sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS"):
        # Qt checks certificates by the system's store there. Only on a runner, which ends with the job.
        subprocess.run(["certutil", "-addstore", "-f", "Root", str(folder / "ca.pem")], check=True,
                       capture_output=True)


async def call(binary, arguments, seconds, log):
    # In a thread: the event loop of main() for Windows has no subprocesses.
    try:
        done = await asyncio.to_thread(
            subprocess.run, [binary, *arguments, "--seconds", str(seconds)],
            stdout=subprocess.PIPE, stderr=log, timeout=seconds + 40)
    except subprocess.TimeoutExpired:
        return {"exit": "timeout", "peers": []}
    lines = [line for line in done.stdout.decode().splitlines() if line.startswith("{")]
    return {"exit": done.returncode, **(json.loads(lines[-1]) if lines else {"peers": []})}


def judge(result, relay, seconds, through_relay, cut_after, late):
    """What is wrong with the call; empty when it went as it must."""
    wrong = []
    peers = result["peers"]
    if result["exit"] != 0 or len(peers) != 2:
        return ["the program ended with %s" % result["exit"]]
    if not through_relay:
        if any(peer["connected_ms"] >= 0 or sum(peer["heard_ms"]) for peer in peers):
            wrong.append("connected without the relay: the stand proves nothing")
        if relay.connections:
            wrong.append("the relay was used")
        return wrong
    for index, peer in enumerate(peers):
        if peer["connected_ms"] < 0:
            wrong.append("client %d did not connect" % index)
            continue
        if not peer["connected_at_end"]:
            wrong.append("client %d was not connected at the end" % index)
        # The tone sounds 600 ms of each second; the last whole seconds must have most of it.
        heard = peer["heard_ms"] + [0] * seconds
        last = heard[seconds - 6:seconds - 1]
        if min(last) < 300:
            wrong.append("client %d heard %s ms in the last seconds" % (index, last))
    connected = [peer["connected_ms"] for peer in peers]
    if late and late < seconds and any(0 <= ms < late * 1000 for ms in connected):
        wrong.append("connected before the token: the stand proves nothing")
    if late and late >= seconds:
        # The token never comes: Telegram's servers alone carry the call, and at once.
        if any(ms > 5000 for ms in connected):
            wrong.append("connected in %s ms without the token" % connected)
        if relay.connections:
            wrong.append("the relay was used")
        return wrong
    if relay.up < 200 or relay.down < 200:
        wrong.append("few datagrams through the relay: %d up, %d down" % (relay.up, relay.down))
    expected = 4 if cut_after else 2
    if relay.connections < expected:
        wrong.append("%d connections to the relay, expected %d" % (relay.connections, expected))
    return wrong


async def main():
    binary, out = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp())
    turn = None
    try:
        certificate(folder)
        loop = asyncio.get_running_loop()
        reflector, _ = await loop.create_datagram_endpoint(Reflector, local_addr=("127.0.0.1", 0))
        user, password = "stand", secrets.token_hex(16)
        if sys.platform != "win32":
            with (out / "turnserver.log").open("w") as log:
                turn = subprocess.Popen(
                    ["turnserver", "-n", "--lt-cred-mech", "--realm=stand", "--user=%s:%s" % (user, password),
                     "--listening-ip=127.0.0.1", "--listening-port=%d" % TURN[1], "--relay-ip=" + own_address(),
                     "--no-tls", "--no-dtls", "--no-cli", "--log-file=stdout"],
                    cwd=folder, stdout=log, stderr=log)
            await asyncio.sleep(1)
            if turn.poll() is not None:
                sys.exit("turnserver did not start, see turnserver.log")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(folder / "relay.pem", folder / "relay.key")
        places = {REFLECTOR: reflector.get_extra_info("sockname"), TURN: ("127.0.0.1", TURN[1])}

        def reflectors(place=REFLECTOR):
            return ["--reflector", "%s:%d" % place[:2], "--peer-tag", secrets.token_hex(16)]

        turns = ["--turn", "%s:%d" % TURN, "--turn-user", user, "--turn-password", password]

        async def scenario(name, protocol, servers, through_relay, seconds, cut_after, late=None, keys=None):
            """One call with a relay of its own."""
            token = secrets.token_urlsafe(32)
            relay = Relay({token}, places, cut_after)
            server = await asyncio.start_server(relay.serve, "127.0.0.1", 0, ssl=context)
            port = server.sockets[0].getsockname()[1]
            try:  # Windows tries localhost there first, for two seconds.
                second = await asyncio.start_server(relay.serve, "::1", port, ssl=context)
            except OSError:
                second = None
            through = ["--relay", "wss://localhost:%d/call" % port, "--token", token, "--ca", str(folder / "ca.pem"),
                       *(["--late", str(int(late * 1000))] if late else []),
                       *(["--keys", str(int(keys * 1000))] if keys else [])]
            with (out / (name + ".log")).open("wb") as log:
                result = await call(
                    binary, ["--protocol", protocol, *servers, *(through if through_relay else [])], seconds, log)
            server.close()
            if second:
                second.close()
            wrong = judge(result, relay, seconds, through_relay, cut_after, late)
            print("%s %s: connected %s ms, relay %d up %d down%s" % (
                "FAIL" if wrong else "ok  ", name, [peer["connected_ms"] for peer in result["peers"]],
                relay.up, relay.down, "".join("\n     " + one for one in wrong)), flush=True)
            return {"name": name, "protocol": protocol, "wrong": wrong, **result, "relay": {
                "connections": relay.connections, "refused": relay.refused, "up": relay.up, "down": relay.down}}

        if len(sys.argv) == 4:
            results = []
            for number in range(int(sys.argv[3])):
                for name, late in CHAIN.items():
                    results.append(await scenario(
                        "%s-%02d" % (name, number + 1), "9.0.0", reflectors(), True, 12, None, late, KEYS))
            (out / "result.json").write_text(json.dumps(results, indent=1) + "\n")
            for name in CHAIN:
                calls = [one for one in results if one["name"][:-3] == name]
                for what in ("connected_ms", "first_heard_ms"):
                    # A call is there when both sides are.
                    times = sorted(max(peer[what] for peer in one["peers"]) for one in calls if not one["wrong"])
                    print("%s, %s, %d of %d calls: median %s, all %s" % (
                        name, what, len(times), len(calls), times[len(times) // 2] if times else None, times), flush=True)
            return 1 if any(result["wrong"] for result in results) else 0

        # At once: a call is light, and each has its own relay and keys. Name, protocol, servers, through
        # the relay, seconds, the relay's connections are cut after, the token comes after.
        calls = [
            scenario("reflector", "9.0.0", reflectors(), True, 20, None),
            scenario("reflector-v13", "13.0.0", reflectors(), True, 20, None),
            scenario("relay-cut", "9.0.0", reflectors(), True, 30, 13),
            scenario("late-token", "9.0.0", reflectors(), True, 30, None, 6),
            scenario("late-token-v8", "8.0.0", reflectors(), True, 30, None, 6),
            scenario("control-reflector", "9.0.0", reflectors(), False, 15, None),
        ]
        if turn:
            calls.append(scenario("turn", "9.0.0", turns, True, 20, None))
            calls.append(scenario("late-token-turn", "9.0.0", turns, True, 30, None, 6))
            # An engine's socket does not reach the loopback on Windows.
            calls.append(scenario("no-token", "9.0.0", reflectors(places[REFLECTOR]), True, 20, None, 60))
            calls.append(scenario("control-turn", "9.0.0", turns, False, 15, None))
        results = await asyncio.gather(*calls)
        (out / "result.json").write_text(json.dumps(results, indent=1) + "\n")
        return 1 if any(result["wrong"] for result in results) else 0
    finally:
        if turn and turn.poll() is None:
            turn.terminate()
            turn.wait()
        shutil.rmtree(folder)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    # Windows' default loop stops reading a UDP socket for good once a peer's port was closed.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        sys.exit(runner.run(main()))
