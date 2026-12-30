#!/usr/bin/env python3
"""The calls table: calls between Telegram's own library and mthell on bad networks, on one Linux machine.

usage (as root): telenok-call-table.py <test_telenok_call_stand> <out dir> [<mthell's folder>]

Each call has three network namespaces: its two phones, each with wlan0 and cell0 (Wi-Fi is preferred), and the
servers between them. A phone is one process: Telegram's library (tgcalls, test_telenok_call_stand --side) or mthell
(stand_peer, not in this repository: without its folder only the calls of tgcalls with itself run). Signaling goes
through this script, 100 ms late. The phones know a reflector as Telegram's; mthell knows it also through a relay of
ours, which carries the datagrams over TCP and stays when UDP is closed, as in the application.

What the numbers are: both sides are measured after the decoder, in 10 ms frames, by the same tone detector. tgcalls'
side plays with its own jitter buffer; mthell's side prints the packets it got ("A <ms> <hex>") and they are played
here as its host does (Player). A second is heard when most of its tone was. Silence is what is missing of the tone,
its own pauses are not counted: "silence" is the longest piece and "silent" the sum, in ms, from a second after the
first sound. A side that prints no packets is counted by them, in seconds only.
A row is green when both sides hear each other in 5 s and no second is lost in the 60 s after that. The
road-spare-relay-dies rows alone are judged otherwise, see CUT_PAUSE_MS. The longest pause is a line of its own
(marks.txt, see marks): a person hears one long pause more than the same silence in pieces. It does not change the colour.

Not here: an application in the background, the phones' own way to learn of a network (both libraries look at the
interfaces, tgcalls every 2 s), TURN, TLS inside the relay's TCP, a sound's quality.
"""
import array
import asyncio
import base64
import ctypes
import ctypes.util
import json
import math
import operator
import os
from pathlib import Path
import random
import secrets
import socket
import ssl
import statistics
import struct
import subprocess
import sys
import time
import uuid

SERVER = "10.99.0.1"
REFLECTOR = 599
RELAY = 443
RELAY_WS = 8790
LOCAL = 20599
SIGNALING = 0.1
SECONDS = 66
AT_ONCE = 12
# A network that comes and goes or loses: a call is a matter of moments, one says little.
CALLS = int(os.environ.get("CALL_TABLE_CALLS") or 3)
DELAY = "25ms"
# Only the calls with one of these in the name, "loss/open"; "loss15.0" is loss15@0, a workflow's input takes no @.
ONLY = [part for part in os.environ.get("CALL_TABLE_ONLY", "").split("/") if part]
# Only the names of the calls in the output: the numbers are in the folder.
QUIET = os.environ.get("CALL_TABLE_QUIET") == "1"
# The relay gives a phone's next connection the address its last one had at Telegram's server.
KEEPS = os.environ.get("CALL_TABLE_KEEPS") == "1"
HOLD = 10
LIMITS = 600, 1000, 0  # The player's queue in ms, 0 is without one: besides today's, on the same packets.
# Another mthell to compare with, stand_peer_before beside stand_peer: each of its calls runs next to one of the new.
BEFORE = "before"
# The apps before 1.5.3/82: half a second before a lost connection to the relay is opened again.
# Our own relay instead of the stand's, when it lies beside stand_peer.
OUR_RELAY = ""
OLD_APP = os.environ.get("CALL_TABLE_OLD_APP") == "1"
# What is done to a phone's networks; @0 in a call's name: to the one that calls, @1: to the one that answers.
OPEN, NO_UDP, NO_RELAY, FLAP, LOSS, NOTHING = "open", "no-udp", "no-relay", "flap", "loss", "nothing"
# loss loses both what the phone sends and what it gets, lossin only what it gets. late: the one that answers starts
# later, the signaling waits for it and comes at once; its times are from its own start, the caller's too.
LOSS_IN, LATE = "lossin", "late"
# The relay's token comes this many ms after the engine has started: the connection to the relay waits for it.
TOKEN = "token"
# Every message of the signaling takes this many ms instead of SIGNALING: it goes through Telegram's chat servers.
SIGNALS = "signals"
# The bad examples of the two, the stand checks itself with them: nothing comes for 3 s; the signaling is held for 6 s.
HOLE_AT, HOLE, HELD = 30, 3, 6
# "ru" before a column: Telegram's call servers do not answer these phones over UDP, as in Russia. The rest of UDP is
# open, a direct path too. ru-: only mthell's phone is there, Telegram's own library is abroad; ruru-: both are there.
RUSSIA, BOTH = "ru-", "ruru-"
# The relay stops answering in mid-call, and nothing says so.
RELAY_DIES, RELAY_DIES_AT = "relay-dies", 20
# The direct path goes on answering ICE's checks, and the network drops the voice on it: from the start or in mid-call.
VOICE_CUT = "voice-cut"
# The same from the start with DTLS too: the call cannot even begin on that path.
CALL_CUT = "call-cut"
# mthell's phone reaches neither Telegram's call servers nor the relay, only a server between them (ROAD_AT). It goes
# to the call servers through it, to the relay (with TLS to the relay inside), both, or not at all: that one must fail.
# The road is taken ROAD_WAIT s after the start, as in the app: the usual ways come first.
# spare: the relay is open to that phone as usual and the road stands by; "relay" or "link" dies at RELAY_DIES_AT.
# ours: the same losses with our relay open and no road, to compare the road with. both: the relay and the road are open
# and nobody dies: losses must not send the call to and fro between the two.
# twin: as ours, over two connections to the relay at once: each datagram goes in both, the first copy counts. Only the
# stand can do it, neither the relay nor the apps do. With loss<n> the two lose apart from each other. A phone has one
# network: with fade<ms> nothing passes in either direction for that long on average, FADED of the time, at the same
# moments for the ours- and the twin- call of one number. The traffic is in the notes, a battery is not measured.
ROAD, ROAD_AT, ROAD_PORT, ROAD_WAIT = "road", "10.99.0.2", 8443, 0.5
RELAY_TWIN = 445
FADE, FADED = "fade", 0.15
RELAY_NAME, RELAY_TLS = "relay.stand.test", 8444
# stall<s>: nothing passes to or from one phone for that long in mid-call, and then all of it does: TCP hands over what it
# held in one heap. leaves: that phone's Wi-Fi goes in mid-call. The question is how late the voice is after it, not whether
# it comes: the player's queue adds what the network's round trip does not show.
STALL, LEAVES, STALL_AT = "stall", "leaves", 25
# A good network, many calls of it: loss0 loses nothing, loss1 one packet in a hundred, and with swing nothing is lost but
# the packets take from 10 to 40 ms, so some come out of order. A longer wait for a lost packet must not be heard here.
SWING, SWING_MS = "swing", 15
# The way that carries the voice dies in mid-call, and the call has to move to another one. The engine cannot know of it
# before the packets stop: it asks the server, waits 0.7 s for the answer and says hello on the other way, about 1 s of
# silence. "No second is lost" cannot be met there, so road-spare-relay-dies has a mark of its own: all the silence of the
# call together is 2 s at most. Every other row keeps the usual one: relay-dies and voice-cut, where a direct path is
# there to go to, and road-spare-link-dies, where the way that dies carries nothing.
CUT_PAUSE_MS = 2000


def run(*command, check=True):
    done = subprocess.run(command, capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError("%s: %s" % (" ".join(command), done.stderr.strip()))
    return done


# The servers and the relay's end in the phone: processes of their own, inside a namespace.

class Reflector(asyncio.DatagramProtocol):
    """A hello (tag, 12 bytes of 0xff) registers its sender's tag and is echoed; data goes to its tag.

    A tag that comes from another address has moved: the phone has changed its way, or a connection was opened again.
    Each move goes to the call's log with the ms from the first hello: "MOVE <ms> <tag> <from> <to>"."""

    def __init__(self, relays=()):
        self.clients, self.relays, self.start = {}, relays, None

    def way(self, source):
        return "%s:%d" % ("relay" if source[1] in self.relays else "other", source[1])

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, source):
        if len(data) >= 28 and data[16:28] == b"\xff" * 12:
            before, self.start = self.clients.get(data[:16], source), self.start or time.monotonic()
            if before != source:
                print("MOVE %d %s %s %s" % ((time.monotonic() - self.start) * 1000, data[12:16].hex(), self.way(before), self.way(source)),
                    file=sys.stderr, flush=True)
            self.clients[data[:16]] = source
            self.transport.sendto(data, source)
        elif len(data) > 24 and data[:16] in self.clients:
            self.transport.sendto(data, self.clients[data[:16]])


class Out(asyncio.DatagramProtocol):
    def __init__(self, received):
        self.received = received

    def datagram_received(self, data, source):
        self.received(data, source)

    def error_received(self, error):
        pass


async def frames(reader):
    while True:
        size, = struct.unpack(">H", await reader.readexactly(2))
        yield await reader.readexactly(size)


async def web_socket(writer, reader, token):
    """The app's end of a WebSocket, as far as the relay sees it."""
    key = base64.b64encode(os.urandom(16)).decode()
    writer.write(("GET /v1/calls/ws HTTP/1.1\r\nHost: relay\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n"
        "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\nAuthorization: Bearer %s\r\n\r\n" % (key, token)).encode())
    answer = await reader.readuntil(b"\r\n\r\n")
    if b" 101 " not in answer.split(b"\r\n")[0]:
        raise OSError("the relay: %s" % answer.split(b"\r\n")[0].decode())


def ws_frame(data, opcode=2):
    # Masked with zeros: a client has to mask.
    size = bytes([0x80 | len(data)]) if len(data) < 126 else struct.pack(">BH", 0x80 | 126, len(data))
    return bytes([0x80 | opcode]) + size + bytes(4) + data


async def ws_frames(reader):
    while True:
        first, size = await reader.readexactly(2)
        if size == 126:
            size, = struct.unpack(">H", await reader.readexactly(2))
        yield first & 15, await reader.readexactly(size)


class Relay:
    """Our own relay (telenok-relay beside stand_peer). What the phone's end here sends goes to it as from the app: a
    connection of the phone's is a WebSocket with the call's token, its channel has a number of its own."""

    def __init__(self, program):
        self.program, self.tokens, self.channel = program, {}, 0

    async def start(self):
        secret = Path("/run/telenok-stand-relay-%d" % os.getpid())
        secret.write_text(secrets.token_hex(32))
        self.env = dict(os.environ, TELENOK_RELAY_SECRET_FILE=str(secret), TELENOK_RELAY_LISTEN="%s:%d" % (SERVER, RELAY_WS),
            TELENOK_RELAY_ALLOW=SERVER + "/32", TELENOK_RELAY_MAX_PER_SUB="4", TELENOK_APIWS="off", RUST_LOG="info",
            TELENOK_RELAY_HOLD_S=str(HOLD if KEEPS else 0))
        self.process = await asyncio.create_subprocess_exec(self.program, "serve", env=self.env, stdout=sys.stderr, stderr=sys.stderr,
            preexec_fn=lambda: ctypes.CDLL(None).prctl(1, 9))
        for _ in range(100):
            try:
                _, writer = await asyncio.open_connection(SERVER, RELAY_WS)
                writer.close()
                return
            except OSError:
                await asyncio.sleep(0.05)
        raise RuntimeError("the relay does not start")

    async def token(self, phone):
        if phone not in self.tokens:
            done = await asyncio.create_subprocess_exec(self.program, "token", "phone" + phone, "7200", env=self.env,
                stdout=asyncio.subprocess.PIPE)
            self.tokens[phone] = (await done.communicate())[0].decode().strip()
        return self.tokens[phone]

    async def relayed(self, reader, writer):
        writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        phone = writer.get_extra_info("peername")[0].split(".")[1]
        token = await self.token(phone)
        self.channel += 1
        channel = struct.pack(">H", self.channel)
        inner, outer = await asyncio.open_connection(SERVER, RELAY_WS)
        outer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        async def down():
            async for opcode, data in ws_frames(inner):
                if opcode == 9:
                    outer.write(ws_frame(data, 10))
                elif opcode == 8:
                    return
                elif data[:1] == b"\x03" and writer.transport.get_write_buffer_size() < 64_000:
                    writer.write(struct.pack(">H", len(data) - 3) + data[3:])

        async def up():
            async for data in frames(reader):
                outer.write(ws_frame(b"\x03" + channel + data))

        try:
            await web_socket(outer, inner, token)
            outer.write(ws_frame(b"\x01" + channel + b"\x04" + socket.inet_aton(SERVER) + struct.pack(">H", REFLECTOR)))
            # Either end gone: so is the other one.
            done, rest = await asyncio.wait([asyncio.create_task(down()), asyncio.create_task(up())],
                return_when=asyncio.FIRST_COMPLETED)
            for task in rest:
                task.cancel()
            await asyncio.gather(*done, *rest, return_exceptions=True)
        except (asyncio.IncompleteReadError, OSError) as error:
            print("relay: %r" % error, file=sys.stderr, flush=True)
        finally:
            outer.transport.abort()
            writer.transport.abort()


def road_config(user):
    return {"log": {"loglevel": "warning"}, "dns": {"hosts": {RELAY_NAME: SERVER}},
        "inbounds": [{"listen": ROAD_AT, "port": ROAD_PORT, "protocol": "vless", "streamSettings": {"network": "raw"},
            "settings": {"clients": [{"id": user}], "decryption": "none"}}],
        "outbounds": [{"protocol": "freedom", "settings": {"domainStrategy": "UseIPv4",
            "finalRules": [{"action": "allow", "ip": [SERVER + "/32"]}]}}]}


async def servers(with_relay, program="", certificate=""):
    loop = asyncio.get_running_loop()
    relays = set()  # The ports the relay has at the reflector.
    await loop.create_datagram_endpoint(lambda: Reflector(relays), local_addr=(SERVER, REFLECTOR))

    kept = {}  # A phone (its number is in its addresses) -> [its address at the reflector, its connection, ended at].

    async def relayed(reader, writer):
        phone = writer.get_extra_info("peername")[0].split(".")[1]
        mine = kept.get(phone) if KEEPS else None
        if mine and (mine[2] is None or loop.time() - mine[2] < HOLD):
            mine[1].transport.abort()
            mine[1:] = [writer, None]
        else:
            mine = [None, writer, None]

        def down(data, source):
            # As the relay: a slow connection loses datagrams, it does not keep them.
            now = mine[1].transport
            if not now.is_closing() and now.get_write_buffer_size() < 64_000:
                mine[1].write(struct.pack(">H", len(data)) + data)
        writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if mine[0] is None:
            mine[0], _ = await loop.create_datagram_endpoint(lambda: Out(down), remote_addr=(SERVER, REFLECTOR))
            relays.add(mine[0].get_extra_info("sockname")[1])
            if KEEPS:
                if phone in kept:
                    kept[phone][0].close()
                kept[phone] = mine
        out = mine[0]
        try:
            async for data in frames(reader):
                out.sendto(data)
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            if not KEEPS:
                out.close()
            elif mine[1] is writer:
                mine[2] = loop.time()
            writer.close()

    if with_relay:
        if program:
            relay = Relay(program)
            await relay.start()
        await asyncio.start_server(relay.relayed if program else relayed, SERVER, RELAY)
        await twin_relay()
        if certificate:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certificate)
            await asyncio.start_server(relay.relayed if program else relayed, SERVER, RELAY_TLS, ssl=context)
    print("ready", flush=True)
    await asyncio.Event().wait()


class Once:
    """True for a number that has not come yet."""

    def __init__(self):
        self.last, self.seen = 0, set()

    def __call__(self, number):
        if number in self.seen or number <= self.last - 4096:
            return False
        self.seen.add(number)
        self.last = max(self.last, number)
        if len(self.seen) > 8192:
            self.seen = {one for one in self.seen if one > self.last - 4096}
        return True


def in_both(writers, number, data):
    for writer in writers:
        # As with one connection: a slow one loses datagrams, it does not keep them.
        if not writer.transport.is_closing() and writer.transport.get_write_buffer_size() < 64_000:
            writer.write(struct.pack(">HI", len(data) + 4, number) + data)


async def twin_relay():
    """A phone's two connections name the same call and have one address at the reflector."""
    loop, lock, calls = asyncio.get_running_loop(), asyncio.Lock(), {}

    async def twin(reader, writer):
        writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        call, coming = None, frames(reader)
        try:
            name = await coming.__anext__()
            async with lock:
                call = calls.setdefault(name, {"writers": set(), "sent": 0, "is_new": Once(), "out": None})
                if call["out"] is None:
                    def down(data, source, call=call):
                        call["sent"] += 1
                        in_both(call["writers"], call["sent"], data)
                    call["out"], _ = await loop.create_datagram_endpoint(lambda: Out(down), remote_addr=(SERVER, REFLECTOR))
            call["writers"].add(writer)
            async for data in coming:
                if call["is_new"](struct.unpack(">I", data[:4])[0]):
                    call["out"].sendto(data[4:])
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            if call:
                call["writers"].discard(writer)
            writer.close()

    await asyncio.start_server(twin, SERVER, RELAY_TWIN)


async def twin_tunnel():
    """The relay's end in the phone with two connections."""
    loop, name = asyncio.get_running_loop(), os.urandom(8)
    writers, is_new, state = set(), Once(), {"peer": None, "sent": 0}

    def up(data, source):
        state["peer"] = source
        state["sent"] += 1
        in_both(writers, state["sent"], data)

    local, _ = await loop.create_datagram_endpoint(lambda: Out(up), local_addr=("127.0.0.1", LOCAL))
    print("ready", flush=True)

    async def way():
        while True:
            writer = None
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(SERVER, RELAY_TWIN), 5)
                writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                writer.write(struct.pack(">H", len(name)) + name)
                writers.add(writer)
                async for data in frames(reader):
                    if is_new(struct.unpack(">I", data[:4])[0]) and state["peer"]:
                        local.sendto(data[4:], state["peer"])
            except (asyncio.IncompleteReadError, OSError, asyncio.TimeoutError):
                pass
            if writer:
                writers.discard(writer)
                writer.transport.abort()
            await asyncio.sleep(0.1)

    await asyncio.gather(way(), way())


def fades(seed, mean_ms, seconds):
    """[(from, to), ...] in seconds: when nothing passes."""
    dice, at, found = random.Random(seed), 0.0, []
    while at < seconds:
        at += dice.expovariate(FADED / (1 - FADED) / (mean_ms / 1000))
        found.append((at, at + dice.expovariate(1000 / mean_ms)))
        at = found[-1][1]
    return found


def fade(seed, mean_ms, *devices):
    """Takes "<namespace>/<device>"s away and gives them back, all together, till it is killed."""
    tools = {}
    for name, device in (one.split("/") for one in devices):
        # One tc for the whole call: a new one for each change would come late.
        tools.setdefault(name, (subprocess.Popen(["tc", "-n", name, "-batch", "-"], stdin=subprocess.PIPE), []))[1].append(device)

    def turn(loss):
        for tool, its in tools.values():
            tool.stdin.write("".join("qdisc change dev %s root netem delay %s loss %d%%\n" % (one, DELAY, loss) for one in its).encode())
            tool.stdin.flush()

    print("ready", flush=True)
    start = time.monotonic()
    for since, till in fades(seed, mean_ms, SECONDS + 60):
        for at, loss in ((since, 100), (till, 0)):
            time.sleep(max(0, start + at - time.monotonic()))
            turn(loss)


def addresses():
    return run("ip", "-4", "-o", "addr", "show", "up", check=False).stdout


async def through(road, certificate):
    """The relay through the phone's local proxy: TLS to the relay goes inside, and its certificate is checked."""
    reader, writer = await asyncio.open_connection("127.0.0.1", road["port"])
    word = base64.b64encode(("%s:%s" % (road["user"], road["password"])).encode()).decode()
    name = "%s:%d" % (RELAY_NAME, RELAY_TLS)
    writer.write(("CONNECT %s HTTP/1.1\r\nHost: %s\r\nProxy-Authorization: Basic %s\r\n\r\n" % (name, name, word)).encode())
    answer = await reader.readuntil(b"\r\n\r\n")
    if b" 200 " not in answer.split(b"\r\n")[0]:
        raise OSError("the road: %s" % answer.split(b"\r\n")[0].decode())
    await writer.start_tls(ssl.create_default_context(cafile=certificate), server_hostname=RELAY_NAME)
    return reader, writer


async def tunnel(token_ms=0, road="", certificate=""):
    """The relay's end in the phone: a local port; a new connection when the address of the old one is gone."""
    loop = asyncio.get_running_loop()
    state = {"writer": None, "peer": None}

    def up(data, source):
        state["peer"] = source
        writer = state["writer"]
        if writer and writer.transport.get_write_buffer_size() < 64_000:
            writer.write(struct.pack(">H", len(data)) + data)

    local, _ = await loop.create_datagram_endpoint(lambda: Out(up), local_addr=("127.0.0.1", LOCAL))
    print("ready", flush=True)

    async def watch(writer):
        own = writer.get_extra_info("sockname")[0]
        while " %s/" % own in await asyncio.to_thread(addresses):
            await asyncio.sleep(0.2)
        writer.transport.abort()

    await asyncio.sleep(token_ms / 1000)
    while True:
        watcher, opened = None, False
        try:
            way = through(json.loads(road), certificate) if road else asyncio.open_connection(SERVER, RELAY)
            reader, writer = await asyncio.wait_for(way, 15 if road else 5)
            writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            state["writer"] = writer
            opened = True
            watcher = asyncio.create_task(watch(writer))
            async for data in frames(reader):
                if state["peer"]:
                    local.sendto(data, state["peer"])
        except (asyncio.IncompleteReadError, OSError, asyncio.TimeoutError) as error:
            if road:
                print("tunnel: %r" % error, file=sys.stderr, flush=True)
        state["writer"] = None
        if watcher:
            watcher.cancel()
        # As the apps from 1.5.3/82: a connection that worked is opened again at once.
        if OLD_APP or not opened:
            await asyncio.sleep(0.5)


# What is heard: packets -> sound -> frames of 10 ms with the tone or without -> numbers.

RATE = 48000
FRAME = RATE // 100
TONE_MS, PAUSE_MS = 300, 200  # The sound of both sides, see Tone in test_telenok_call_stand.cpp.
EDGE_MS = 40  # A decoder smears the pause's edges, a jitter buffer stretches it a little.
FREQUENCIES = (500, 1000)


class Player:
    """The host's player: a queue of packets, sound starts with 40 ms in it, a tick is 20 ms. Nothing in the queue:
    the decoder conceals, and the sound waits for 40 ms again. More than 10 packets waiting: the oldest go."""
    TICK = RATE // 50

    def __init__(self):
        name = ctypes.util.find_library("opus") or "libopus.so.0"
        self.opus = ctypes.CDLL(name)
        self.opus.opus_decoder_create.restype = ctypes.c_void_p
        self.opus.opus_decoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        self.opus.opus_decode.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32, ctypes.c_void_p,
                                          ctypes.c_int, ctypes.c_int]
        self.opus.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
        self.opus.opus_packet_get_nb_samples.argtypes = [ctypes.c_char_p, ctypes.c_int32, ctypes.c_int32]

    def play(self, packets, till, limit=None):
        """(ms, packet) in the order they came -> (the sound's start in ms, samples). limit: the queue's own in ms of
        sound (0: none) instead of ten packets, which are 200 ms of mthell's voice and 600 ms of tgcalls'."""
        length = lambda one: max(self.opus.opus_packet_get_nb_samples(one, len(one), RATE), 0) * 1000 // RATE
        error = ctypes.c_int()
        decoder = self.opus.opus_decoder_create(RATE, 1, ctypes.byref(error))
        buffer = (ctypes.c_int16 * 5760)()

        def decode(packet):
            count = self.opus.opus_decode(decoder, packet, len(packet) if packet else 0, buffer,
                                          5760 if packet else self.TICK, 0)
            return buffer[:max(count, 0)]

        sound, ready, queue = array.array("h"), array.array("h"), []
        begin, now, taken, waiting = None, packets[0][0] if packets else till, 0, True
        while now < till:
            while taken < len(packets) and packets[taken][0] <= now:
                if len(queue) > 10 if limit is None else limit and sum(map(length, queue)) > limit:
                    queue.pop(0)
                queue.append(packets[taken][1])
                taken += 1
            if waiting:
                queued = sum(max(self.opus.opus_packet_get_nb_samples(one, len(one), RATE), 0) for one in queue)
                waiting = queued < 2 * self.TICK
            if begin is None:
                if waiting:
                    now += 1
                    continue
                begin = now
            while len(ready) < self.TICK and queue and not waiting:
                ready.extend(decode(queue.pop(0)))
            if len(ready) < self.TICK:
                waiting = True
                ready.extend(decode(None))
            sound.extend(ready[:self.TICK])
            del ready[:self.TICK]
            now += 20
        self.opus.opus_decoder_destroy(decoder)
        return begin or 0, sound


def tone_frames(sound, frequency):
    """Ear::Render of test_telenok_call_stand.cpp."""
    sines = [math.sin(2 * math.pi * frequency * i / RATE) for i in range(FRAME)]
    cosines = [math.cos(2 * math.pi * frequency * i / RATE) for i in range(FRAME)]
    result = []
    for at in range(0, len(sound) - FRAME + 1, FRAME):
        part = sound[at:at + FRAME]
        energy = sum(map(operator.mul, part, part))
        sine, cosine = sum(map(operator.mul, part, sines)), sum(map(operator.mul, part, cosines))
        tone = 2 * (sine * sine + cosine * cosine) / FRAME
        result.append("1" if math.sqrt(energy / FRAME) > 300 and tone > energy / 2 else "0")
    return "".join(result)


def silences(frames):
    """[at, ms]: what is missing of the tone. frames starts with the tone's first frame."""
    found, at, since = [], 0, 0  # since: where the tone's present 300 ms began.
    while at < len(frames):
        end = at
        while end < len(frames) and frames[end] == frames[at]:
            end += 1
        if frames[at] == "0":
            length = (end - at) * 10
            if (at - since) * 10 < TONE_MS - EDGE_MS and length < PAUSE_MS - EDGE_MS:
                found.append([at * 10, length])  # A hole in the tone, it goes on after it.
            else:
                if length > PAUSE_MS + EDGE_MS and end < len(frames) or length > PAUSE_MS + TONE_MS:
                    found.append([at * 10, length - PAUSE_MS])
                since = end
        at = end
    return found


def missing(start, frames):
    """(whether the tone was heard at all, [at, ms] of what is missing of it from a second after its first sound)."""
    first = frames.find("1")
    if first < 0:
        return False, []
    found = [[start + (first * 10) + at, ms] for at, ms in silences(frames[first:])]
    return True, [one for one in found if one[0] + one[1] > start + first * 10 + 1000]


def measure(result, frequency, player):
    """Adds to a side's result what is common to both kinds."""
    till = (SECONDS - 1) * 1000
    if result.get("packets"):
        # When each packet came and how much sound it has: for trying other buffers on the same call.
        result["arrivals"] = [[ms, player.opus.opus_packet_get_nb_samples(one, len(one), RATE) * 1000 // RATE] for ms, one in result["packets"]]
        packets = result.pop("packets")
        # The same packets through other queues: what is missing of the tone, the sum and the longest piece.
        result["limits"] = {}
        for limit in LIMITS:
            start, sound = player.play(packets, till, limit)
            _, found = missing(start, tone_frames(sound, frequency))
            result["limits"][str(limit)] = [sum(ms for _, ms in found), max((ms for _, ms in found), default=0)]
        start, sound = player.play(packets, till)
        frames = tone_frames(sound, frequency)
        heard = [0] * SECONDS
        for number, one in enumerate(frames):
            if one == "1":
                heard[(start + number * 10) // 1000] += 10
        result.update(heard_ms=heard, full=600)
        result["first_heard_ms"] = start + frames.index("1") * 10 if "1" in frames else -1
    elif result.get("frames"):
        own = result.pop("frames")
        start, frames = own["from_ms"], own["heard"]
        # The device's clock is its frames: it must not run away from ours.
        result["drift_ms"] = own["till_ms"] - start - (len(frames) - 1) * 10
        frames = frames[:max(till - start, 0) // 10]
    else:
        return
    heard, found = missing(start, frames)
    if not heard:
        return
    result.update(silence_ms=max((ms for _, ms in found), default=0), silent_ms=sum(ms for _, ms in found),
                  silences=found)


# The networks of one call.

class Net:
    def __init__(self, number):
        self.names = ["c%dp0" % number, "c%dp1" % number, "c%ds" % number]
        self.servers = self.names[2]

    def inside(self, name, *command, check=True):
        return run("ip", "netns", "exec", name, *command, check=check)

    def up(self):
        for name in self.names:
            run("ip", "netns", "add", name)
            self.inside(name, "ip", "link", "set", "lo", "up")
            self.inside(name, "sysctl", "-qw", "net.ipv4.conf.all.rp_filter=0", "net.ipv4.conf.default.rp_filter=0",
                        "net.ipv6.conf.all.disable_ipv6=1", "net.ipv6.conf.default.disable_ipv6=1")
        for name in self.names[:2]:
            # Rules without a target only count: which way the call went.
            for chain, way in (("INPUT", "-i"), ("OUTPUT", "-o")):
                for kind in ("tcp", "udp"):
                    self.inside(name, "iptables", "-A", chain, "!", way, "lo", "-p", kind)
        self.inside(self.servers, "sysctl", "-qw", "net.ipv4.ip_forward=1")
        # As on the relays; the phones keep the kernel's own.
        run("modprobe", "tcp_bbr")
        self.inside(self.servers, "sysctl", "-qw", "net.ipv4.tcp_congestion_control=bbr")
        self.inside(self.servers, "ip", "addr", "add", SERVER + "/32", "dev", "lo")
        self.inside(self.servers, "ip", "addr", "add", ROAD_AT + "/32", "dev", "lo")
        for phone in (0, 1):
            for kind, link in enumerate(("wlan0", "cell0")):
                far = "s%d%s" % (phone, link)
                run("ip", "link", "add", link, "netns", self.names[phone], "type", "veth",
                    "peer", "name", far, "netns", self.servers)
                self.inside(self.servers, "ip", "addr", "add", self.address(phone, kind, 1) + "/24", "dev", far)
                self.inside(self.servers, "ip", "link", "set", far, "up")
                # A network takes only its own addresses: without Wi-Fi its old connection does not go on through cellular.
                for chain in ("INPUT", "FORWARD"):
                    self.inside(self.servers, "iptables", "-A", chain, "-i", far, "!", "-s", self.address(phone, kind, 2), "-j", "DROP")
                self.inside(self.names[phone], "ip", "addr", "add", self.address(phone, kind, 2) + "/24", "dev", link)
                self.inside(self.names[phone], "ip", "rule", "add", "from", self.address(phone, kind, 2),
                            "table", str(100 + kind))
                self.link(phone, kind, True)
                self.netem(phone, link, 0)

    @staticmethod
    def address(phone, kind, last):
        return "10.%d.%d.%d" % (phone + 1, kind + 1, last)

    def link(self, phone, kind, on):
        name, link = self.names[phone], ("wlan0", "cell0")[kind]
        self.inside(name, "ip", "link", "set", link, "up" if on else "down")
        if on:  # The routes go with the link.
            gate = self.address(phone, kind, 1)
            self.inside(name, "ip", "route", "replace", "default", "via", gate, "dev", link, "table", str(100 + kind))
            self.inside(name, "ip", "route", "replace", "default", "via", gate, "dev", link,
                        "metric", str(100 + kind * 100))

    def netem(self, phone, link, loss, incoming=False, swing=0):
        ends = ((self.servers, "s%d%s" % (phone, link)), (self.names[phone], link))
        for name, device in ends[:1] if incoming else ends:
            self.inside(name, "tc", "qdisc", "replace", "dev", device, "root", "netem", "delay", DELAY, *(["%dms" % swing] if swing else []),
                        *(["loss", "%d%%" % loss] if loss else []))

    def traffic(self, phone):
        """"in tcp <packets> <bytes>, ...": the counting rules, "-A INPUT ! -i lo -p tcp -c 1 60"."""
        found = []
        for chain in ("INPUT", "OUTPUT"):
            for line in self.inside(self.names[phone], "iptables", "-v", "-S", chain).stdout.splitlines():
                words = line.split()
                if "!" in words and "-c" in words and "-j" not in words:
                    at = words.index("-c")
                    found.append("%s %s %s %s" % ("in" if chain == "INPUT" else "out", words[words.index("-p") + 1],
                                                  words[at + 1], words[at + 2]))
        return ", ".join(found)

    def no_udp(self, phone):
        for link in ("wlan0", "cell0"):
            self.inside(self.names[phone], "iptables", "-A", "OUTPUT", "-o", link, "-p", "udp", "-j", "DROP")
            self.inside(self.names[phone], "iptables", "-A", "INPUT", "-i", link, "-p", "udp", "-j", "DROP")

    def no_reflector(self, phone):
        for chain, way, end in (("OUTPUT", "-o", "-d"), ("INPUT", "-i", "-s")):
            for link in ("wlan0", "cell0"):
                self.inside(self.names[phone], "iptables", "-A", chain, way, link, "-p", "udp", end, SERVER, "-j", "DROP")

    def no_server(self, phone, server=SERVER):
        for chain, way, end in (("OUTPUT", "-o", "-d"), ("INPUT", "-i", "-s")):
            for link in ("wlan0", "cell0"):
                self.inside(self.names[phone], "iptables", "-I", chain, "1", way, link, end, server, "-j", "DROP")

    def no_voice(self, phone, first="0x80:0xBF"):
        # By the first byte of UDP's payload (RFC 7983): RTP and RTCP 128-191, DTLS 20-63, STUN 0-3.
        for chain, way in (("OUTPUT", "-o"), ("INPUT", "-i")):
            for link in ("wlan0", "cell0"):
                self.inside(self.names[phone], "iptables", "-I", chain, "1", way, link, "-p", "udp", "-m", "u32",
                            "--u32", "0>>22&0x3C@8>>24=" + first, "-j", "DROP")

    def voice_cut(self, phone):
        shown = self.inside(self.names[phone], "iptables", "-vnxL").stdout
        return sum(int(line.split()[0]) for line in shown.splitlines() if "u32" in line)

    def no_tcp(self, phone):
        for chain, way in (("OUTPUT", "-o"), ("INPUT", "-i")):
            for link in ("wlan0", "cell0"):
                self.inside(self.names[phone], "iptables", "-I", chain, "1", way, link, "-p", "tcp", "-j", "DROP")

    def down(self):
        for name in self.names:
            run("ip", "netns", "del", name, check=False)


async def call(number, row, tools, out):
    kinds, column, options, version, p2p = row
    title = name_of(row)
    net = Net(number)
    processes = []
    log = (out / (title + ".log")).open("wb")
    notes = []

    async def inside(name, *command, **more):
        process = await asyncio.create_subprocess_exec(
            "ip", "netns", "exec", name, *command, stdout=asyncio.subprocess.PIPE, stderr=log, limit=1 << 20, **more)
        processes.append(process)
        return process

    try:
        await asyncio.to_thread(net.up)
        what = options.get("what")
        at = options.get("at", 0)
        for phone in options.get("russia", ()):
            net.no_reflector(phone)
        if what == NO_UDP:
            net.no_udp(at)
        elif what == NOTHING:
            net.no_udp(0)
            net.no_udp(1)
        elif what == LOSS:
            for link in ("wlan0", "cell0"):
                net.netem(at, link, options["loss"], swing=options.get(SWING, 0))
        elif what == LOSS_IN:
            for link in ("wlan0", "cell0"):
                net.netem(at, link, options["loss"], True)
            if not options.get("udp", True):
                net.no_udp(at)
        elif what == ROAD:
            for phone in options["ends"]:
                if not options.get("udp"):
                    (net.no_reflector if "spare" in options else net.no_server)(phone)
                for link in ("wlan0", "cell0") if options["loss"] else ():
                    net.netem(phone, link, options["loss"])
                if options.get("fade"):
                    # A process of its own: tc is asked in both ends' namespaces.
                    processes.append(await asyncio.create_subprocess_exec(sys.executable, __file__, "--fade",
                        "%s-%s-%s" % (*kinds, options.get("again")), str(options["fade"]), *("%s/%s" % (name, prefix + link)
                        for name, prefix in ((net.names[phone], ""), (net.servers, "s%d" % phone)) for link in ("wlan0", "cell0")),
                        stdout=log, stderr=log, preexec_fn=lambda: ctypes.CDLL(None).prctl(1, 9)))
        late = options.get("late", 0)
        ways = options.get("ways", ())
        relay = what not in (NO_RELAY, NOTHING) and options.get("relay", True)
        certificate, roads = "", {}
        if what == ROAD:
            certificate, config, user = str(out / (title + ".pem")), out / (title + ".road.json"), str(uuid.uuid4())
            await asyncio.to_thread(run, "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                "-nodes", "-days", "2", "-subj", "/CN=" + RELAY_NAME, "-addext", "subjectAltName=DNS:" + RELAY_NAME,
                "-keyout", certificate, "-out", certificate + ".crt")
            with open(certificate, "a") as both:
                both.write(Path(certificate + ".crt").read_text())
            config.write_text(json.dumps(road_config(user)))
            # What it says goes to the call's log: nobody reads its output.
            processes.append(await asyncio.create_subprocess_exec("ip", "netns", "exec", net.servers, tools["xray"], "run",
                "-c", str(config), stdout=log, stderr=log))
        first = await inside(net.servers, sys.executable, __file__, "--servers", "1" if relay else "0", OUR_RELAY, certificate)
        await first.stdout.readline()
        for phone in options["ends"] if ways else ():
            process = await inside(net.names[phone], tools["road"], "--ignored", "--exact", "call_entry::tests::stand_road",
                "--nocapture", stdin=asyncio.subprocess.PIPE, env=dict(os.environ, CALL_REFLECTORS="%s:%d" % (SERVER, REFLECTOR),
                CALL_LINK="vless://%s@%s:%d?type=tcp&security=none&encryption=none#stand" % (user, ROAD_AT, ROAD_PORT)))
            async for line in process.stdout:
                if b"ROAD {" in line:
                    roads[phone] = json.loads(line.split(b"ROAD ", 1)[1])
                    break
            if "relay" in ways:
                await (await inside(net.names[phone], sys.executable, __file__, "--tunnel", str(int(ROAD_WAIT * 1000)),
                    json.dumps(roads[phone]["relay"]), certificate + ".crt")).stdout.readline()
        for phone, kind in enumerate(kinds):
            if kind == "mthell" and (what != ROAD or phone not in options["ends"] or "spare" in options):
                way = ("--twin",) if options.get("twin") else ("--tunnel",
                    str(options.get("token_ms", 0) if phone in options.get("ends", ()) else 0))
                await (await inside(net.names[phone], sys.executable, __file__, *way)).stdout.readline()
        key, tag = secrets.token_hex(256), secrets.token_hex(16)
        start = time.monotonic()
        phones = [None, None]
        waiting = []

        async def begin(phone):
            kind = kinds[phone]
            side = ("caller", "callee")[phone]
            if kind == "tgcalls":
                command = [tools["tgcalls"], "--side", side, "--key", key, "--protocol", version,
                           "--reflector", "%s:%d" % (SERVER, REFLECTOR), "--peer-tag", tag,
                           "--p2p", "1" if p2p else "0", "--seconds", str(SECONDS + 20)]
            else:
                command = [tools[BEFORE if options.get(BEFORE) else "mthell"], side, key, version, tools["tones"][phone], "1" if p2p else "0"]
            started = await inside(net.names[phone], *command, stdin=asyncio.subprocess.PIPE)
            if kind == "mthell":
                there = [("127.0.0.1:%d" % LOCAL, 1), ("%s:%d" % (SERVER, REFLECTOR), 0)]
                if what == ROAD and phone in options["ends"] and "relay" not in ways and "spare" not in options:
                    there = there[1:]
                if "servers" in ways and phone in roads:
                    line = b"R 1 127.0.0.1:%d %d %s 1\n" % (roads[phone]["ports"][0], REFLECTOR, tag.encode())
                    asyncio.get_running_loop().call_later(ROAD_WAIT, started.stdin.write, line)
                for server, tls in there:
                    started.stdin.write(b"R 1 %s %d %s %d\n" % (
                        server.encode(), REFLECTOR, tag.encode(), tls))
            if phone == 1 and options.get("held"):
                await asyncio.sleep(HELD)
            for line in waiting if phone == 1 else ():
                started.stdin.write(line)
            phones[phone] = started

        results = [None, None]
        packets = [[], []]

        def signal(phone, line):
            if phones[phone] is None:
                waiting.append(line)
            elif not phones[phone].stdin.is_closing():
                phones[phone].stdin.write(line)

        async def listen(phone):
            loop = asyncio.get_running_loop()
            async for line in phones[phone].stdout:
                if line.startswith(b"S "):
                    loop.call_later(options.get("signals_ms", SIGNALING * 1000) / 1000, signal, 1 - phone, line)
                elif line.startswith(b"{"):
                    results[phone] = json.loads(line)
                elif line.startswith(b"A "):
                    packets[phone].append(line)
                else:
                    notes.append("%d %s" % (phone, line.decode().strip()))

        async def flap():
            await asyncio.sleep(10)
            on = True
            while True:
                on = not on
                await asyncio.to_thread(net.link, at, 0, on)
                notes.append("%d wlan0 %s at %d ms" % (at, "on" if on else "off", (time.monotonic() - start) * 1000))
                await asyncio.sleep(options["every"])

        async def hole():
            await asyncio.sleep(HOLE_AT)
            for loss in (100, 0):
                for link in ("wlan0", "cell0"):
                    await asyncio.to_thread(net.netem, at, link, loss, True)
                await asyncio.sleep(HOLE)

        async def stall():
            await asyncio.sleep(STALL_AT)
            for loss in (100, 0):
                for link in ("wlan0", "cell0"):
                    await asyncio.to_thread(net.netem, at, link, loss)
                notes.append("%d nothing passes: %s, at %d ms" % (at, loss == 100, (time.monotonic() - start) * 1000))
                await asyncio.sleep(options[STALL])

        async def leaves():
            await asyncio.sleep(STALL_AT)
            await asyncio.to_thread(net.link, at, 0, False)
            notes.append("%d wlan0 off at %d ms" % (at, (time.monotonic() - start) * 1000))

        async def relay_dies():
            await asyncio.sleep(RELAY_DIES_AT)
            for phone in options["russia"]:
                await asyncio.to_thread(net.no_tcp, phone)
            notes.append("%d no relay from %d ms" % (at, (time.monotonic() - start) * 1000))

        async def spare_left():
            await asyncio.sleep(RELAY_DIES_AT)
            for phone in options["ends"]:
                await asyncio.to_thread(net.no_server, phone, SERVER if options["spare"] == "relay" else ROAD_AT)
            notes.append("%s of the two ways dead from %d ms" % (options["spare"], (time.monotonic() - start) * 1000))

        async def voice_cut():
            await asyncio.sleep(options["cut"])
            await asyncio.to_thread(net.no_voice, at)
            notes.append("%d no voice on the direct path from %d ms" % (at, (time.monotonic() - start) * 1000))

        if what == CALL_CUT:
            await asyncio.to_thread(net.no_voice, at, "0x14:0xBF")
        if what == VOICE_CUT and not options["cut"]:
            await voice_cut()
        await begin(0)
        listeners = [asyncio.create_task(listen(0))]
        if late:
            await asyncio.sleep(late - (time.monotonic() - start))
        shift = round((time.monotonic() - start) * 1000) if late else 0
        await begin(1)
        listeners.append(asyncio.create_task(listen(1)))
        digger = asyncio.create_task(hole() if options.get("hole") else stall() if options.get(STALL) else leaves()) if (
            options.get("hole") or options.get(STALL) or options.get(LEAVES)) else None
        flapper = asyncio.create_task(flap()) if what == FLAP else None
        dying = asyncio.create_task(relay_dies()) if what == RELAY_DIES else asyncio.create_task(spare_left()) if options.get("spare") else None
        cutting = asyncio.create_task(voice_cut()) if what == VOICE_CUT and options["cut"] else None
        await asyncio.sleep(SECONDS)
        if cutting:
            await cutting
        if what in (VOICE_CUT, CALL_CUT):
            notes.append("%d packets of voice cut: %d" % (at, await asyncio.to_thread(net.voice_cut, at)))
        if dying:
            await dying
        if flapper:
            flapper.cancel()
        for phone in phones:
            if phone.returncode is None:
                phone.stdin.write(b"Q\n")
        await asyncio.wait(listeners, timeout=15)
        if digger:
            await digger
        for phone in (0, 1):
            notes.append("%d traffic: %s" % (phone, net.traffic(phone)))
        for lossy in (at,) if what in (LOSS, LOSS_IN) else options["ends"] if options.get("loss") or options.get("fade") else ():
            # That the network did lose: "Sent <n> bytes <n> pkt (dropped <n>, ...".
            for link in ("wlan0", "cell0"):
                for way, name, device in (("out", net.names[lossy], link), ("in", net.servers, "s%d%s" % (lossy, link))):
                    sent = net.inside(name, "tc", "-s", "qdisc", "show", "dev", device).stdout
                    notes.append("%d %s %s: %s" % (lossy, link, way, sent.split("Sent ")[-1].split(",")[0]))
        for result, lines in zip(results, packets):
            if result and lines:
                result["packets"] = lines
        # Judged when all calls are over: decoding must not take the machine from those that go on.
        return {"name": title, "row": row, "results": results, "notes": notes, "shift": shift,
                "codes": [phone.returncode for phone in phones]}
    except Exception as error:  # One broken call must not hide the others.
        return {"name": title, "green": False, "broken": "%s: %s" % (type(error).__name__, error), "sides": []}
    finally:
        for process in processes:
            if process.returncode is None:
                process.kill()
        for process in processes:
            await process.wait()
        log.close()
        await asyncio.to_thread(net.down)


def judge(title, row, results, notes, codes, shift):
    kinds = row[0]
    is_cut = row[2].get("spare") == "relay"
    sides, green, broken = [], True, None
    for kind, result, code in zip(kinds, results, codes):
        if result is None:
            broken = "%s gave no result (%s)" % (kind, code)
            green = False
            continue
        if kind == "tgcalls" and result.get("drift_ms") is None:
            broken = "an old test_telenok_call_stand: no frames, its silence cannot be measured"
        heard = (result["heard_ms"] + [0] * SECONDS)[:SECONDS - 1]
        first = result["first_heard_ms"]
        side = {"who": kind, "connected_ms": result["connected_ms"], "first_ms": first, "gap_s": None,
                "lost_s": None, "at_end": result["connected_at_end"], "heard_ms": heard,
                "silence_ms": result.get("silence_ms"), "silent_ms": result.get("silent_ms"),
                "silences": result.get("silences"), "drift_ms": result.get("drift_ms")}
        if "limits" in result:
            side["limits"] = result["limits"]
        if "arrivals" in result:
            side["arrivals"] = result["arrivals"]
        if first >= 0:
            # The first second is not a whole one.
            whole = [ms * 2 >= result["full"] for ms in heard[first // 1000 + 1:]]
            longest = now = 0
            for good in whole:
                now = 0 if good else now + 1
                longest = max(longest, now)
            side["gap_s"], side["lost_s"] = longest, whole.count(False)
        if shift and not sides:
            # The caller has started earlier: its times are from the other's start too.
            for name in ("connected_ms", "first_ms"):
                side[name] -= shift if side[name] >= 0 else 0
        # Without its frames a side's silence is not known: that is not a pass.
        kept = side["silent_ms"] is not None and side["silent_ms"] <= CUT_PAUSE_MS if is_cut else side["gap_s"] == 0
        green = green and first >= 0 and side["first_ms"] <= 5000 and kept
        sides.append(side)
    return {"name": title, "green": green, "broken": broken, "sides": sides, "notes": notes,
            "mark": "all silence <= %d ms" % CUT_PAUSE_MS if is_cut else "no second lost"}


def finish(done, player):
    if "results" not in done:
        return done
    for phone, result in enumerate(done["results"]):
        if result:
            if "packets" in result:
                split = [line.split() for line in result["packets"]]
                result["packets"] = [(int(one[1]), bytes.fromhex(one[2].decode())) for one in split if len(one) == 3]
            measure(result, FREQUENCIES[1 - phone], player)
    return judge(done["name"], done["row"], done["results"], done["notes"], done["codes"], done["shift"])


def name_of(row):
    kinds, column, options, version, p2p = row
    return "%s-%s_%s_v%s%s%s" % (*kinds, column, version.split(".")[0], ("_p2p" if p2p else "") + ("_" + BEFORE if options.get(BEFORE) else ""),
                                 "_%d" % options["again"] if "again" in options else "")


def table(with_mthell, with_road=False):
    pairs = [("tgcalls", "tgcalls")]
    if with_mthell:
        pairs += [("mthell", "tgcalls"), ("tgcalls", "mthell"), ("mthell", "mthell")]
    rows = []
    for pair in pairs:
        # The bad network is mthell's when only one side is mthell, and the other's too where that is another question.
        ends = [0] if pair[0] == pair[1] else [0, 1]
        for version in ("9.0.0", "13.0.0"):
            rows.append((pair, OPEN, {}, version, False))
            for at in ends:
                where = "@%d" % at
                rows.append((pair, NO_UDP + where, {"what": NO_UDP, "at": at}, version, False))
                for every in (2, 10):
                    rows.append((pair, "%s%d%s" % (FLAP, every, where), {"what": FLAP, "at": at, "every": every},
                                 version, False))
                for loss in (5, 15):
                    rows.append((pair, "%s%d%s" % (LOSS, loss, where), {"what": LOSS, "at": at, "loss": loss},
                                 version, False))
            if "mthell" in pair:
                rows.append((pair, NO_RELAY, {"what": NO_RELAY}, version, False))
                # What of the losses is the relay's: a lost piece of TCP holds all that comes after it.
                at = pair.index("mthell")
                rows.append((pair, "%s15-%s@%d" % (LOSS, NO_RELAY, at),
                             {"what": LOSS, "at": at, "loss": 15, "relay": False}, version, False))
        at = pair.index("mthell") if "mthell" in pair else 0
        for version in ("9.0.0", "13.0.0"):
            rows.append((pair, "%s15@%d" % (LOSS_IN, at), {"what": LOSS_IN, "at": at, "loss": 15}, version, False))
            if "mthell" in pair:
                # Only the relay is left: what its TCP makes of the losses.
                rows.append((pair, "%s15-%s@%d" % (LOSS_IN, NO_UDP, at),
                             {"what": LOSS_IN, "at": at, "loss": 15, "udp": False}, version, False))
        rows.append((pair, "%s-hole@%d" % (LOSS_IN, at), {"what": LOSS_IN, "at": at, "loss": 0, "hole": True, "once": 1},
                     "9.0.0", False))
        for late in (3, 8):
            rows.append((pair, "%s%d" % (LATE, late), {"what": LATE, "late": late}, "9.0.0", False))
        rows.append((pair, LATE + "3-held", {"what": LATE, "late": 3, "held": True, "once": 1}, "9.0.0", False))
        rows.append((pair, OPEN, {}, "9.0.0", True))
        for at in ends:
            rows.append((pair, "%s2@%d" % (FLAP, at), {"what": FLAP, "at": at, "every": 2}, "9.0.0", True))
        rows.append((pair, NOTHING, {"what": NOTHING}, "9.0.0", False))
        if ONLY and "mthell" in pair:  # Asked for by name alone: the whole table is long enough.
            at = pair.index("mthell")
            for name, bad in (("%s0" % LOSS, {"loss": 0}), ("%s1" % LOSS, {"loss": 1}), (SWING, {"loss": 0, SWING: SWING_MS})):
                for relay in (True, False):
                    rows.append((pair, "%s%s@%d" % (name, "" if relay else "-" + NO_RELAY, at),
                        {"what": LOSS, "at": at, "relay": relay, **bad}, "13.0.0", False))
            closed = [phone for phone in (0, 1) if pair[phone] == "mthell"]
        if with_road and "mthell" in pair:
            for ways in ((), ("servers",), ("relay",), ("servers", "relay")):
                for loss in (0, 5, 15) if ways else (0,):
                    rows.append((pair, "%s-%s%s" % (ROAD, "+".join(ways) or "none", "-%s%d" % (LOSS, loss) if loss else ""),
                        {"what": ROAD, "ends": closed, "ways": ways, "loss": loss}, "13.0.0", False))
            for loss in (0, 5, 15):
                for name, ways in (("ours", ()), ("both", ("servers",)), ("twin", ())):
                    rows.append((pair, "%s-%s%s" % (ROAD, name, "-%s%d" % (LOSS, loss) if loss else ""),
                        {"what": ROAD, "ends": closed, "ways": ways, "loss": loss, "spare": "", "twin": name == "twin"}, "13.0.0", False))
            for name, trouble in (("%s3" % STALL, {STALL: 3}), ("%s5" % STALL, {STALL: 5}), (LEAVES, {LEAVES: True})):
                rows.append((pair, "%s-ours-%s" % (ROAD, name), {"what": ROAD, "ends": closed, "ways": (), "loss": 0, "spare": "",
                    "twin": False, **trouble}, "13.0.0", False))
            # Between the two: what a player that waits less costs in words is counted on 5, 10 and 15%.
            rows.append((pair, "%s-ours-%s10" % (ROAD, LOSS),
                {"what": ROAD, "ends": closed, "ways": (), "loss": 10, "spare": "", "twin": False}, "13.0.0", False))
            for ms in (60, 200):
                for name in ("ours", "twin"):
                    rows.append((pair, "%s-%s-%s%d" % (ROAD, name, FADE, ms), {"what": ROAD, "ends": closed, "ways": (), "loss": 0,
                        "spare": "", "twin": name == "twin", "fade": ms}, "13.0.0", False))
            # The same over UDP, straight to the call server: what TCP itself costs under these losses.
            for name, bad in ((LOSS + "15", {"loss": 15}), (FADE + "60", {"fade": 60}), (FADE + "200", {"fade": 200})):
                rows.append((pair, "%s-udp-%s" % (ROAD, name), {"what": ROAD, "ends": closed, "ways": (), "loss": 0, "spare": "",
                    "relay": False, "udp": True, **bad}, "13.0.0", False))
            for dies in ("relay", "link"):
                rows.append((pair, "%s-spare-%s-dies" % (ROAD, dies),
                    {"what": ROAD, "ends": closed, "ways": ("servers",), "loss": 0, "spare": dies}, "13.0.0", False))
        me = pair.index("mthell") if "mthell" in pair else 0
        for russia, column in ((([me], RUSSIA),) if pair[0] != pair[1] else ()) + (([0, 1], BOTH),):
            for p2p in (False, True):
                if "tgcalls" in [pair[phone] for phone in russia] and not p2p:
                    continue  # Telegram's own library has only the direct way left there.
                bad = [(OPEN, {}), (NO_RELAY, {"what": NO_RELAY}), (NO_UDP + "@%d" % me, {"what": NO_UDP, "at": me})]
                bad += [("%s%d@%d" % (FLAP, every, me), {"what": FLAP, "at": me, "every": every}) for every in (2, 10)]
                bad += [("%s%d@%d" % (LOSS, loss, me), {"what": LOSS, "at": me, "loss": loss}) for loss in (5, 15)]
                if "mthell" in pair:
                    bad += [("%s%d%s" % (TOKEN, ms, where), {"what": TOKEN, "token_ms": ms, "ends": ends_of})
                            for where, ends_of in (("@%d" % me, [me]),) + ((("", [0, 1]),) if pair[0] == pair[1] else ())
                            for ms in (0, 400, 3000)]
                    bad += [("%s%d" % (SIGNALS, ms), {"what": SIGNALS, "signals_ms": ms}) for ms in (300, 1000, 3000)]
                if p2p and "mthell" in pair:
                    bad.append((RELAY_DIES + "@%d" % me, {"what": RELAY_DIES, "at": me}))
                    bad += [("%s%d@%d" % (VOICE_CUT, cut, me), {"what": VOICE_CUT, "at": me, "cut": cut})
                            for cut in (0, 20)]
                    bad.append((CALL_CUT + "@%d" % me, {"what": CALL_CUT, "at": me}))
                rows += [(pair, column + name, {**options, "russia": russia}, "13.0.0", p2p) for name, options in bad]
    return [again for row in rows for again in (
        [(*row[:2], {**row[2], "again": number + 1}, *row[3:]) for number in range(CALLS)]
        if row[2].get("what") in (FLAP, LOSS, LOSS_IN, LATE, TOKEN, RELAY_DIES, VOICE_CUT, CALL_CUT, ROAD, SIGNALS) and "once" not in row[2] else [row])]


def marks(calls):
    """(condition, result) of each call -> for each condition how many are green and, on a line of its own, the longest
    pause of a call, of either side. A call where a side heard nothing or was not measured in ms is counted apart."""
    kinds, lines = {}, []
    for condition, result in calls:
        kinds.setdefault(condition, []).append(result)
    for condition, results in kinds.items():
        pauses = [max(side["silence_ms"] for side in one["sides"]) for one in results
                  if one["sides"] and all(side["first_ms"] >= 0 and side["silence_ms"] is not None for side in one["sides"])]
        lines.append("%s: green %d of %d" % (condition, sum(one["green"] for one in results), len(results)))
        lines.append("    longest pause: " + ("median %d ms, worst %d ms" % (statistics.median(pauses), max(pauses)) if pauses else "none known")
            + (", no sound or not measured in %d" % (len(results) - len(pauses)) if len(pauses) < len(results) else ""))
    return lines


async def main():
    tools = {"tgcalls": str(Path(sys.argv[1]).resolve())}
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) == 4:
        folder = Path(sys.argv[3]).resolve()
        tools["mthell"] = str(folder / "stand_peer")
        tools["tones"] = [str(folder / "tone500.bin"), str(folder / "tone1000.bin")]
        if (folder / "stand_peer_before").exists():
            tools[BEFORE] = str(folder / "stand_peer_before")
            os.chmod(tools[BEFORE], 0o755)
        if (folder / "road").exists():
            for tool in ("road", "xray"):
                tools[tool] = str(folder / tool)
                os.chmod(tools[tool], 0o755)
        if (folder / "telenok-relay").exists():
            globals()["OUR_RELAY"] = str(folder / "telenok-relay")
            print("our own relay", flush=True)
    rows = [row for row in table("mthell" in tools, "road" in tools) if not ONLY or any(
        part in name_of(row) or part in name_of(row).replace("@", ".") for part in ONLY)]
    if BEFORE in tools:
        # Mixed: all the rows once, then again, and the two take turns at who is first.
        rows.sort(key=lambda row: row[2].get("again", 0))
        rows = [one for row in rows if "mthell" in row[0]
                for one in (row, (*row[:2], {**row[2], BEFORE: True}, *row[3:]))[::-1 if row[2].get("again", 0) % 2 else 1]]
    if not rows:
        sys.exit("no such calls")
    player = Player() if "mthell" in tools else None
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(number, row):
        async with gate:
            result = await call(number, row, tools, out)
        print("done", result["name"], flush=True)
        return result

    def tell(result):
        sides = " | ".join("%s: connected %s, first %s, gap %s s, lost %s s, silence %s ms, silent %s ms" % (
            side["who"], side["connected_ms"], side["first_ms"], side["gap_s"], side["lost_s"], side["silence_ms"],
            side["silent_ms"]) for side in result["sides"])
        sides += " (%s)" % result["mark"] if result.get("mark", "no second lost") != "no second lost" else ""
        print("%s %s: %s%s" % ("green" if result["green"] else "RED  ", result["name"], sides,
                               " BROKEN " + result["broken"] if result.get("broken") else ""), flush=True)

    results = await asyncio.gather(*(one(number, row) for number, row in enumerate(rows)))
    print("load", os.getloadavg(), "of", os.cpu_count())
    results = [finish(result, player) for result in results]
    if not QUIET:
        for result in results:
            tell(result)
    (out / "table.json").write_text(json.dumps(results, indent=1) + "\n")
    summary = marks((row[1], result) for result, row in zip(results, rows))
    (out / "marks.txt").write_text("\n".join(summary) + "\n")
    if not QUIET:
        print("\n".join(summary))
    # The stand is right when calls work on a good network and do not where nothing is open. The rest is what it measures.
    wrong = []
    for result, row in zip(results, rows):
        if result.get("broken"):
            wrong.append("%s: %s" % (result["name"], result["broken"]))
        elif row[1] in (NOTHING, ROAD + "-none") and any(side["connected_ms"] >= 0 or side["first_ms"] >= 0 for side in result["sides"]):
            wrong.append("%s: connected with every way closed" % result["name"])
        elif row[2].get("hole"):
            if result["green"] or (result["sides"][row[2]["at"]]["silence_ms"] or 0) < (HOLE - 1) * 1000:
                wrong.append("%s: %d s without sound were not noticed" % (result["name"], HOLE))
        elif row[2].get("held"):
            if result["green"] or any(0 <= side["first_ms"] < HELD * 1000 for side in result["sides"]):
                wrong.append("%s: the signaling held for %d s was not noticed" % (result["name"], HELD))
        elif row[1] == OPEN and row[0] == ("tgcalls", "tgcalls") and not result["green"]:
            wrong.append("%s: Telegram's own library must be green here" % result["name"])
        elif row[2].get("what") == FLAP and row[0][row[2]["at"]] == "mthell" and "tgcalls" in row[0]:
            # Always in the table: one end changes its network, the other end is Telegram's library. The sound may
            # break for a moment, it must come back.
            if any(not side["at_end"] or not any(side["heard_ms"][-12:]) for side in result["sides"]):
                wrong.append("%s: no sound after a change of network" % result["name"])
    if QUIET:
        print("%d of the stand's own checks failed" % len(wrong))
        (out / "stand.txt").write_text("\n".join(wrong) + "\n")
        return 1 if wrong else 0
    print("\n".join("STAND: " + one for one in wrong) or "the stand's own checks passed")
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--servers"]:
        asyncio.run(servers(sys.argv[2] == "1", *sys.argv[3:]))
    elif sys.argv[1:2] == ["--fade"]:
        fade(sys.argv[2], float(sys.argv[3]), *sys.argv[4:])
    elif sys.argv[1:2] == ["--twin"]:
        asyncio.run(twin_tunnel())
    elif sys.argv[1:2] == ["--tunnel"]:
        asyncio.run(tunnel(int(sys.argv[2]), *sys.argv[3:]))
    elif len(sys.argv) in (3, 4):
        sys.exit(asyncio.run(main()))
    else:
        sys.exit(__doc__)
