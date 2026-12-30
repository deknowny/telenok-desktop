"""The Telegram of the call window's stand: as much of it as two apps need to call each other.

Speaks MTProto with a key made for the run and the application's own schema (mtproto/scheme/api.tl), so the
layer always matches the app. Knows two people, "Stand A" and "Stand B", one chat between them, the bot that
gives the feed its init data, and phone.*: it passes the key exchange and the signaling of a call between the
two and decides nothing about its sound. It can refuse a call and answers for the bot's invitation to Telenok,
well or badly, and writes down each request of it. Everything else is answered with an error and written to the log.

This is a stand: it checks what the call needs and trusts its clients in the rest.
"""
import asyncio
import gzip
import hashlib
import json
import os
import re
import secrets
import struct
import time
import urllib.parse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

DC = 2
BOT = 9051442554  # @telenokapp: the app takes the invitation from this one only.
CROWD = 2000001
VECTOR, TRUE, FALSE = 0x1CB5C415, 0x997275B5, 0xBC799737
RPC_RESULT, RPC_ERROR, GZIP, CONTAINER = 0xF35C6D01, 0x2144CA19, 0x3072CFA1, 0x73F1F8DC


def sha1(data):
    return hashlib.sha1(data).digest()


def sha256(data):
    return hashlib.sha256(data).digest()


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def ige(data, key, iv, encrypt):
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    block = (cipher.encryptor() if encrypt else cipher.decryptor()).update
    # `chained` is xored in before the cipher, `other` after it.
    chained, other = (iv[:16], iv[16:]) if encrypt else (iv[16:], iv[:16])
    result = bytearray()
    for i in range(0, len(data), 16):
        source = data[i:i + 16]
        made = xor(block(xor(source, chained)), other)
        result += made
        chained, other = made, source
    return bytes(result)


def message_key(auth_key, key, to_client):
    """MTProto 2.0's AES key and iv."""
    x = 8 if to_client else 0
    a, b = sha256(key + auth_key[x:x + 36]), sha256(auth_key[40 + x:76 + x] + key)
    return a[:8] + b[8:24] + a[24:], b[:8] + a[8:24] + b[24:]


def pack_bytes(value):
    size = len(value)
    head = bytes([size]) if size < 254 else b"\xfe" + size.to_bytes(3, "little")
    return head + value + bytes(-(len(head) + size) % 4)


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def raw(self, size):
        if self.at + size > len(self.data):
            raise ValueError("short message")
        self.at += size
        return self.data[self.at - size:self.at]

    def number(self, size=4, signed=False):
        return int.from_bytes(self.raw(size), "little", signed=signed)

    def bytes(self):
        size, head = self.number(1), 1
        if size == 254:
            size, head = self.number(3), 4
        value = self.raw(size)
        self.raw(-(head + size) % 4)
        return value


class Schema:
    LINE = re.compile(r"^([\w.]+)#([0-9a-f]+)\s+(.*?)\s*=\s*([^;]+);")

    def __init__(self, text):
        self.names, self.ids, self.types = {}, {}, {}
        functions = False
        for line in text.splitlines():
            if line.startswith("---"):
                functions = "functions" in line
            match = self.LINE.match(line)
            if not match or match[1] == "vector":
                continue
            fields = [tuple(field.split(":", 1)) for field in match[3].split()
                      if ":" in field and not field.startswith("{")]
            item = (match[1], int(match[2], 16), fields, match[4].strip())
            self.names[item[0]] = self.ids[item[1]] = item
            if not functions:
                self.types.setdefault(item[3], []).append(item)

    def read(self, reader):
        """A boxed object or call as a dict; `_` is its name."""
        number = reader.number()
        if number in (TRUE, FALSE):
            return number == TRUE
        if number == GZIP:
            return self.read(Reader(gzip.decompress(reader.bytes())))
        if number not in self.ids:
            raise ValueError("unknown constructor %08x" % number)
        name, _, fields, _ = self.ids[number]
        result = {"_": name}
        for field, kind in fields:
            if "?" in kind:
                condition, kind = kind.split("?", 1)
                flags, bit = condition.split(".")
                present = result[flags] >> int(bit) & 1
                if kind == "true":
                    result[field] = bool(present)
                    continue
                if not present:
                    continue
            result[field] = self.read_field(reader, kind)
        return result

    def read_field(self, reader, kind):
        if kind == "#" or kind == "int":
            return reader.number(4, kind == "int")
        if kind in ("long", "double"):
            return reader.number(8)
        if kind in ("int128", "int256"):
            return reader.raw(int(kind[3:]) // 8)
        if kind == "bytes":
            return reader.bytes()
        if kind == "string":
            return reader.bytes().decode("utf-8", "replace")
        if kind.startswith("Vector<"):
            if reader.number() != VECTOR:
                raise ValueError("not a vector")
            return [self.read_field(reader, kind[7:-1]) for _ in range(reader.number())]
        return self.read(reader)

    def write(self, value):
        """A dict as `read` returns it; what the type requires and the dict lacks is empty."""
        name, number, fields, _ = self.names[value["_"]]
        flags = {}
        for field, kind in fields:
            if "?" in kind and value.get(field) not in (None, False):
                holder, bit = kind.split("?")[0].split(".")
                flags[holder] = flags.get(holder, 0) | 1 << int(bit)
        unknown = set(value) - {"_"} - {field for field, _ in fields}
        if unknown:
            raise ValueError("%s has no %s" % (name, unknown))
        result = struct.pack("<I", number)
        for field, kind in fields:
            if kind == "#":
                result += struct.pack("<I", flags.get(field, 0))
            elif "?" in kind:
                if value.get(field) not in (None, False) and not kind.endswith("?true"):
                    result += self.write_field(value[field], kind.split("?", 1)[1])
            else:
                result += self.write_field(value.get(field), kind)
        return result

    def write_field(self, value, kind):
        if kind == "int":
            return struct.pack("<I", (value or 0) & 0xFFFFFFFF)
        if kind == "long":
            return struct.pack("<Q", (value or 0) & 0xFFFFFFFFFFFFFFFF)
        if kind == "double":
            return struct.pack("<d", value or 0)
        if kind in ("string", "bytes"):
            return pack_bytes(value.encode() if isinstance(value, str) else value or b"")
        if kind == "Bool":
            return struct.pack("<I", TRUE if value else FALSE)
        if kind.startswith("Vector<"):
            items = value or []
            return struct.pack("<II", VECTOR, len(items)) + b"".join(
                self.write_field(item, kind[7:-1]) for item in items)
        return self.write(value if value is not None else {"_": self.types[kind][0][0]})


class Session:
    def __init__(self, key, number):
        self.key, self.number, self.sent = key, number, 0
        self.connection = None
        self.updates = False


class Key:
    """An authorization key; `person` is known for the permanent one it is bound to."""

    def __init__(self, data):
        self.data, self.id = data, sha1(data)[-8:]
        self.permanent = self
        self.person = None
        self.salt = secrets.randbits(63)


class RpcError(Exception):
    pass


class Late(Exception):
    """The answer goes out later."""

    def __init__(self, seconds, result):
        super().__init__(seconds)
        self.seconds, self.result = seconds, result


class Telegram:
    """`turn` and `reflector` are what a call's two sides are told to connect through."""

    def __init__(self, scheme, prime, servers, log, version=None):
        self.schema, self.prime, self.servers, self.version = Schema(scheme), prime, servers, version
        self.log = log
        # A build signed beforehand has the stand's lasting key inside: signing it here again would hide what our signature does.
        lasting = os.environ.get("TELENOK_STAND_KEY")
        self.private = serialization.load_pem_private_key(open(lasting, "rb").read(), None) if lasting \
            else rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = self.private.public_key()
        numbers = public.public_numbers()
        self.fingerprint = int.from_bytes(sha1(
            pack_bytes(numbers.n.to_bytes(256, "big")) + pack_bytes(b"\x01\x00\x01"))[-8:], "little")
        self.pem = public.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.PKCS1)
        self.keys, self.sessions = {}, {}
        self.people = [1000001, 1000002]
        self.waiting = list(self.people)  # Who enters with the next token.
        self.init_data = {}
        self.call = None
        self.events = []
        self.unanswered = {}
        self.last_id = 0
        self.bot = BOT
        self.refusal = None  # The error a call is answered with.
        self.invitation = "given"  # Or "refused", "late", "another".
        self.asked = None
        self.sent, self.pts = [], 1
        self.crowd = []  # Names of more people, each with a chat, for screenshots.

    def event(self, name, **more):
        self.events.append({"at": round(time.time(), 3), "event": name, **more})
        self.log("%s %s" % (name, more or ""))

    # The transport: obfuscated2 with abridged or padded intermediate frames.

    async def serve(self, reader, writer):
        try:
            head = await reader.readexactly(64)
            back = head[8:56][::-1]
            receive = Cipher(algorithms.AES(head[8:40]), modes.CTR(head[40:56])).decryptor()
            send = Cipher(algorithms.AES(back[:32]), modes.CTR(back[32:])).encryptor()
            kind = receive.update(head)[56:60]
            if kind not in (b"\xef" * 4, b"\xee" * 4, b"\xdd" * 4):
                return
            abridged = kind == b"\xef" * 4

            async def take(size):
                return receive.update(await reader.readexactly(size))

            def put(data):
                if writer.is_closing():
                    return
                if not abridged:
                    frame = struct.pack("<I", len(data)) + data
                elif len(data) // 4 < 127:
                    frame = bytes([len(data) // 4]) + data
                else:
                    frame = b"\x7f" + (len(data) // 4).to_bytes(3, "little") + data
                writer.write(send.update(frame))

            state = {}
            while True:
                if abridged:
                    size = (await take(1))[0] & 0x7F
                    if size == 0x7F:
                        size = int.from_bytes(await take(3), "little")
                    size *= 4
                else:
                    size = int.from_bytes(await take(4), "little") & 0x7FFFFFFF
                if size > 1 << 24:
                    return
                self.packet(await take(size), put, state)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        except Exception as error:  # One broken connection must not end the stand.
            self.event("connection failed", error=repr(error))
        finally:
            writer.close()

    def message_id(self, answer):
        now = int(time.time() * (1 << 32)) & ~3
        self.last_id = max(now, self.last_id + 4)
        return self.last_id | (1 if answer else 3)

    def packet(self, data, put, state):
        if data[:8] == bytes(8):
            size = int.from_bytes(data[16:20], "little")
            answer = self.handshake(Reader(data[20:20 + size]), state)
            if answer:
                put(bytes(8) + struct.pack("<QI", self.message_id(True), len(answer)) + answer)
            return
        key = self.keys.get(data[:8])
        if not key:
            put(struct.pack("<i", -404))
            return
        body = data[24:24 + (len(data) - 24) // 16 * 16]
        plain = ige(body, *message_key(key.data, data[8:24], False), False)
        if sha256(key.data[88:120] + plain)[8:24] != data[8:24]:
            raise ValueError("wrong message key")
        reader = Reader(plain)
        key.salt = reader.number(8)
        number = reader.number(8)
        session = self.sessions.get((key.id, number))
        created = session is None
        if created:
            session = self.sessions[(key.id, number)] = Session(key, number)
        session.connection = put
        message, _, size = reader.number(8), reader.number(), reader.number()
        if created:
            self.send(session, struct.pack("<IQQQ", 0x9EC20908, message, secrets.randbits(63), key.salt), False)
        self.message(session, message, reader.raw(size))

    def send(self, session, body, answer=True):
        if not session.connection:
            return
        key = session.key
        plain = struct.pack("<QQQII", key.salt, session.number, self.message_id(answer),
                            session.sent * 2 + 1, len(body)) + body
        session.sent += 1
        plain += secrets.token_bytes(12 + -(len(plain) + 12) % 16)
        check = sha256(key.data[96:128] + plain)[8:24]
        session.connection(key.id + check + ige(plain, *message_key(key.data, check, True), True))

    # Making a key.

    def handshake(self, reader, state):
        what = reader.number()
        if what in (0xBE7E8EF1, 0x60469778):  # req_pq_multi, req_pq
            state["nonce"], state["server"] = reader.raw(16), secrets.token_bytes(16)
            pq = 1229739323 * 1402015859
            return (struct.pack("<I", 0x05162463) + state["nonce"] + state["server"]
                    + pack_bytes(pq.to_bytes(8, "big")) + struct.pack("<IIQ", VECTOR, 1, self.fingerprint))
        if what == 0x62D6B459 or "nonce" not in state:  # msgs_ack
            return None
        nonces = state["nonce"] + state["server"]
        if reader.raw(32) != nonces:
            raise ValueError("wrong nonce")
        if what == 0xD712E4BE:  # req_DH_params
            reader.bytes(), reader.bytes(), reader.number(8)
            number = self.private.private_numbers()
            padded = pow(int.from_bytes(reader.bytes(), "big"), number.d,
                         number.public_numbers.n).to_bytes(256, "big")
            temporary = xor(padded[:32], sha256(padded[32:]))
            hashed = ige(padded[32:], temporary, bytes(32), False)
            inner = hashed[:192][::-1]
            if sha256(temporary + inner) != hashed[192:]:
                raise ValueError("wrong hash of the inner data")
            inner = Reader(inner)
            inner.number(), inner.bytes(), inner.bytes(), inner.bytes()
            if inner.raw(32) != nonces:
                raise ValueError("wrong inner nonce")
            new = state["new"] = inner.raw(32)
            server = state["server"]
            state["key"] = (sha1(new + server) + sha1(server + new)[:12],
                            sha1(server + new)[12:] + sha1(new + new) + new[:4])
            state["a"] = secrets.randbits(2047)
            answer = (struct.pack("<I", 0xB5890DBA) + nonces + struct.pack("<I", 3)
                      + pack_bytes(self.prime.to_bytes(256, "big"))
                      + pack_bytes(pow(3, state["a"], self.prime).to_bytes(256, "big"))
                      + struct.pack("<I", int(time.time())))
            answer = sha1(answer) + answer
            answer += bytes(-len(answer) % 16)
            return struct.pack("<I", 0xD0E8075C) + nonces + pack_bytes(ige(answer, *state["key"], True))
        if what == 0xF5045F1F:  # set_client_DH_params
            inner = Reader(ige(reader.bytes(), *state["key"], False)[20:])
            inner.number(), inner.raw(32), inner.number(8)
            shared = pow(int.from_bytes(inner.bytes(), "big"), state["a"], self.prime)
            key = Key(shared.to_bytes(256, "big"))
            key.salt = int.from_bytes(xor(state["new"][:8], state["server"][:8]), "little")
            self.keys[key.id] = key
            return struct.pack("<I", 0x3BCBF734) + nonces + sha1(
                state["new"] + b"\x01" + sha1(key.data)[:8])[-16:]
        raise ValueError("unknown handshake %08x" % what)

    # Messages and calls of methods.

    def message(self, session, number, body):
        reader = Reader(body)
        what = reader.number()
        if what == CONTAINER:
            for _ in range(reader.number()):
                inner, _, size = reader.number(8), reader.number(), reader.number()
                self.message(session, inner, reader.raw(size))
        elif what == GZIP:
            self.message(session, number, gzip.decompress(reader.bytes()))
        elif what in (0x7ABE77EC, 0xF3427B8C):  # ping, ping_delay_disconnect
            self.send(session, struct.pack("<IQQ", 0x347773C5, number, reader.number(8)))
        elif what == 0xB921BD04:  # get_future_salts
            now = int(time.time())
            self.send(session, struct.pack("<IQIIIIQ", 0xAE500895, number, now, 1, now - 60, now + 86400,
                                           session.key.salt))
        elif what == 0xE7512126:  # destroy_session
            self.send(session, struct.pack("<IQ", 0x62D350C9, reader.number(8)))
        elif what == 0x58E4A740:  # rpc_drop_answer
            self.send(session, struct.pack("<IQI", RPC_RESULT, number, 0x5E2AD36E))
        elif what == 0xDA69FB52:  # msgs_state_req
            reader.number()
            self.send(session, struct.pack("<IQ", 0x04DEB57D, number) + pack_bytes(b"\x04" * reader.number()))
        elif what in (0x62D6B459, 0x9299359F, 0x8CC0D131, 0x04DEB57D, 0x7D861A08):
            pass  # Acks and states: nothing is sent again here.
        else:
            self.rpc(session, number, body)

    def rpc(self, session, number, body):
        name = "?"
        try:
            query = self.schema.read(Reader(body))
            while isinstance(query.get("query"), dict):  # An inline bot's query is a string.
                query = query["query"]
            name = query["_"]
            method = getattr(self, "on_" + name.replace(".", "_"), None)
            if method is None:
                self.unanswered[name] = self.unanswered.get(name, 0) + 1
                raise RpcError("STAND_NOT_SUPPORTED")
            result = method(session, query)
            if isinstance(result, bool):
                answer = struct.pack("<I", TRUE if result else FALSE)
            elif isinstance(result, list):
                answer = struct.pack("<II", VECTOR, len(result)) + b"".join(map(self.schema.write, result))
            else:
                answer = self.schema.write(result)
        except Late as late:
            # As Telegram does: after 4 s of silence the app connects anew and sends the request again.
            self.send(session, struct.pack("<IIIQ", 0x62D6B459, VECTOR, 1, number), False)
            answer = struct.pack("<IQ", RPC_RESULT, number) + self.schema.write(late.result)
            asyncio.get_running_loop().call_later(late.seconds, self.send, session, answer)
            return
        except RpcError as error:
            answer = struct.pack("<II", RPC_ERROR, getattr(error, "code", 400)) + pack_bytes(str(error).encode())
        except Exception as error:
            self.event("method failed", method=name, error=repr(error), body=body[:80].hex() if name == "?" else "")
            answer = struct.pack("<II", RPC_ERROR, 400) + pack_bytes(b"STAND_FAILED")
        self.send(session, struct.pack("<IQ", RPC_RESULT, number) + answer)

    def push(self, person, *updates):
        body = self.schema.write(self.updates(person, *updates))
        for session in self.sessions.values():
            if session.updates and session.key.permanent.person == person:
                self.send(session, body, False)

    # What the methods answer with.

    def me(self, session):
        person = session.key.permanent.person
        if person is None:
            raise RpcError("AUTH_KEY_UNREGISTERED")
        return person

    def other(self, person):
        return self.people[self.people.index(person) ^ 1]

    def known(self, person):
        return CROWD <= person < CROWD + len(self.crowd)

    def user(self, person, viewer):
        if self.known(person):
            return {"_": "user", "id": person, "access_hash": 9, "first_name": self.crowd[person - CROWD],
                    "status": {"_": "userStatusRecently"}}
        if person not in self.people:
            return {"_": "user", "id": person, "access_hash": 7, "bot": True, "first_name": "Stand Bot",
                    "username": "telenokapp", "bot_info_version": 1}
        mine = person == viewer
        return {"_": "user", "id": person, "access_hash": person * 7, "self": mine, "contact": not mine,
                "mutual_contact": not mine, "first_name": "Stand", "last_name": self.surname(person),
                "phone": "9990%d" % person, "status": {"_": "userStatusOnline", "expires": int(time.time()) + 3600}}

    def surname(self, person):
        index = self.people.index(person)
        return "AB"[index] if index < 2 else str(index + 1)

    def users(self, person):
        return [self.user(one, person) for one in [person, self.other(person)] + ([BOT] if self.sent else [])
                + [CROWD + i for i in range(len(self.crowd))]]

    def crowd_message(self, i):
        return {"_": "message", "id": 1000 + i, "from_id": self.peer(CROWD + i), "peer_id": self.peer(CROWD + i),
                "date": int(time.time()) - 3600 * (i + 1), "message": "Message number %d in this chat" % (i + 1)}

    def crowd_dialog(self, i):
        unread = 3 if i % 4 == 0 else 0
        return {"_": "dialog", "peer": self.peer(CROWD + i), "top_message": 1000 + i, "unread_count": unread,
                "read_inbox_max_id": 0 if unread else 1000 + i, "read_outbox_max_id": 1000 + i}

    def talk(self, person):
        """Messages both ways, the newest first."""
        lines = ["Did you see the new version?", "Yes, it looks the same as on the phone now",
                 "The bar at the bottom too?", "Calls, chats and my picture", "Good. And the button near the search?",
                 "It opens a new chat, a group or a channel", "Then I will move my things to the computer today",
                 "Write me when you are there"]
        now = int(time.time())
        return [{**self.text(person), "id": 1 + i, "out": (i % 2 == 1) == (person == self.people[0]),
                 "from_id": self.peer(self.people[0 if i % 2 else 1]), "date": now - 500 + 30 * i,
                 "message": line} for i, line in enumerate(lines)][::-1]

    def updates(self, person, *updates):
        return {"_": "updates", "updates": list(updates), "users": self.users(person), "chats": [],
                "date": int(time.time()), "seq": 0}

    def peer(self, person):
        return {"_": "peerUser", "user_id": person}

    def target(self, person, value):
        if value["_"] in ("inputUserSelf", "inputPeerSelf"):
            return person
        return value.get("user_id")

    def text(self, person):
        return {"_": "message", "id": 1, "out": person == self.people[0], "from_id": self.peer(self.people[0]),
                "peer_id": self.peer(self.other(person)), "date": int(time.time()) - 600, "message": "Stand"}

    def invited(self, person):
        """The invitations as the person has them."""
        return [{"_": "message", "id": number, "out": person == sender, "from_id": self.peer(sender),
                 "peer_id": self.peer(self.other(person)), "date": date, "via_bot_id": BOT,
                 "message": "Stand invitation %d" % (number - 1)} for number, sender, date in self.sent]

    def last(self, person):
        if self.crowd:
            return self.talk(person)[0]
        return self.invited(person)[-1] if self.sent else self.text(person)

    def dialog(self, person):
        return {"_": "dialog", "peer": self.peer(self.other(person)), "top_message": self.last(person)["id"],
                "read_inbox_max_id": 1, "read_outbox_max_id": 1}

    def state(self):
        return {"_": "updates.state", "pts": self.pts, "qts": 0, "date": int(time.time()), "seq": 0}

    def on_help_getConfig(self, session, query):
        now = int(time.time())
        address = {"_": "dcOption", "id": DC, "ip_address": "149.154.167.51", "port": 443, "static": True}
        return {"_": "config", "date": now, "expires": now + 3600, "this_dc": DC, "dc_options": [address],
                "dc_txt_domain_name": "stand.invalid", "chat_size_max": 200, "megagroup_size_max": 200000,
                "forwarded_count_max": 100, "online_update_period_ms": 210000, "offline_blur_timeout_ms": 5000,
                "offline_idle_timeout_ms": 30000, "online_cloud_timeout_ms": 300000,
                "notify_cloud_delay_ms": 30000, "notify_default_delay_ms": 1500, "push_chat_period_ms": 60000,
                "push_chat_limit": 2, "edit_time_limit": 172800, "revoke_time_limit": 172800,
                "revoke_pm_time_limit": 172800, "rating_e_decay": 2419200, "stickers_recent_limit": 200,
                "channels_read_media_period": 604800, "call_receive_timeout_ms": 20000,
                "call_ring_timeout_ms": 90000, "call_connect_timeout_ms": 30000, "call_packet_timeout_ms": 10000,
                "me_url_prefix": "https://t.me/", "caption_length_max": 1024, "message_length_max": 4096,
                "webfile_dc_id": DC}

    def on_help_getNearestDc(self, session, query):
        return {"_": "nearestDc", "country": "ES", "this_dc": DC, "nearest_dc": DC}

    def on_help_getAppConfig(self, session, query):
        return {"_": "help.appConfig", "hash": 1, "config": {"_": "jsonObject", "value": [
            # As Telegram has it: without this a signed-out app offers only the phone number.
            {"_": "jsonObjectValue", "key": "qr_login_code", "value": {"_": "jsonString", "value": "primary"}}]}}

    def on_auth_bindTempAuthKey(self, session, query):
        permanent = self.keys.get(struct.pack("<Q", query["perm_auth_key_id"]))
        if not permanent:
            raise RpcError("ENCRYPTED_MESSAGE_INVALID")
        session.key.permanent = permanent
        return True

    def on_auth_exportLoginToken(self, session, query):
        permanent = session.key.permanent
        if permanent.person is None and not self.waiting:
            return {"_": "auth.loginToken", "expires": int(time.time()) + 600, "token": b"stand"}
        if permanent.person is None:
            permanent.person = self.waiting.pop(0)
            self.event("entered", person=permanent.person)
        return {"_": "auth.loginTokenSuccess", "authorization": {
            "_": "auth.authorization", "user": self.user(permanent.person, permanent.person)}}

    def on_auth_exportAuthorization(self, session, query):
        """Pictures come from the data centre of the files, and the app asks to be let in there as itself."""
        return {"_": "auth.exportedAuthorization", "id": self.me(session), "bytes": b"stand"}

    def on_auth_importAuthorization(self, session, query):
        person = session.key.permanent.person = query["id"]
        return {"_": "auth.authorization", "user": self.user(person, person)}

    def on_auth_logOut(self, session, query):
        """The button of the app itself; a session ended elsewhere is another way out."""
        self.event("left", person=self.me(session))
        session.key.permanent.person = None
        return {"_": "auth.loggedOut"}

    def on_auth_sendCode(self, session, query):
        """Nobody enters by a number here, the number itself is what is checked."""
        self.event("number", number=query["phone_number"])
        raise RpcError("PHONE_NUMBER_INVALID")

    def on_updates_getState(self, session, query):
        self.me(session)
        session.updates = True
        return self.state()

    def on_updates_getDifference(self, session, query):
        self.me(session)
        session.updates = True
        return {"_": "updates.differenceEmpty", "date": int(time.time()), "seq": 0}

    def on_account_updateStatus(self, session, query):
        return True

    def on_users_getUsers(self, session, query):
        person = self.me(session)
        asked = [self.target(person, value) for value in query["id"]]
        return [self.user(one, person) for one in asked if one in self.people + [self.bot]]

    def on_users_getFullUser(self, session, query):
        person = self.me(session)
        whom = self.target(person, query["id"])
        return {"_": "users.userFull", "full_user": {
            "_": "userFull", "id": whom, "phone_calls_available": whom in self.people and whom != person,
            "settings": {"_": "peerSettings"}, "notify_settings": {"_": "peerNotifySettings"}},
            "users": self.users(person)}

    def on_contacts_getContacts(self, session, query):
        person = self.me(session)
        return {"_": "contacts.contacts", "contacts": [
            {"_": "contact", "user_id": self.other(person), "mutual": True}], "saved_count": 1,
            "users": self.users(person)}

    def on_messages_getDialogs(self, session, query):
        person = self.me(session)
        crowd = range(len(self.crowd))
        return {"_": "messages.dialogs", "dialogs": [] if query.get("folder_id") else
                [self.dialog(person)] + [self.crowd_dialog(i) for i in crowd],
                "messages": [self.last(person)] + [self.crowd_message(i) for i in crowd],
                "users": self.users(person)}

    def on_messages_getPinnedDialogs(self, session, query):
        return {"_": "messages.peerDialogs", "users": self.users(self.me(session)), "state": self.state()}

    def on_messages_getPeerDialogs(self, session, query):
        person = self.me(session)
        if all(one["_"] == "inputDialogPeerFolder" for one in query["peers"]):
            # The archive, and it is empty: a chat in its place is an answer Telegram never gives, and a debug build falls on it.
            return {"_": "messages.peerDialogs", "users": self.users(person), "state": self.state()}
        return {"_": "messages.peerDialogs", "dialogs": [self.dialog(person)], "messages": [self.last(person)],
                "users": self.users(person), "state": self.state()}

    def on_messages_getHistory(self, session, query):
        person = self.me(session)
        whom = self.target(person, query["peer"])
        if self.crowd:
            messages = ([] if query["max_id"] else self.talk(person) if whom == self.other(person)
                        else [self.crowd_message(whom - CROWD)] if self.known(whom) else [])
            return {"_": "messages.messages", "messages": messages, "users": self.users(person)}
        known = whom == self.other(person) and not query["max_id"]
        return {"_": "messages.messages", "messages": self.invited(person)[::-1] + [self.text(person)] if known else [],
                "users": self.users(person)}

    def on_account_getNotifySettings(self, session, query):
        return {"_": "peerNotifySettings", "mute_until": 0}

    def on_langpack_getLanguages(self, session, query):
        """One more than the app offers."""
        return [{"_": "langPackLanguage", "official": True, "name": name, "native_name": native, "lang_code": code,
                 "plural_code": code, "strings_count": 1, "translated_count": 1, "translations_url": "stand"}
                for name, native, code in (("English", "English", "en"), ("Russian", "Русский", "ru"),
                                           ("German", "Deutsch", "de"))]

    def on_langpack_getLangPack(self, session, query):
        return {"_": "langPackDifference", "lang_code": query["lang_code"], "from_version": 0, "version": 1,
                "strings": []}

    def on_langpack_getStrings(self, session, query):
        return []

    def on_langpack_getDifference(self, session, query):
        return {"_": "langPackDifference", "lang_code": query["lang_code"], "from_version": query["from_version"],
                "version": 1, "strings": []}

    def on_messages_getPeerSettings(self, session, query):
        return {"_": "messages.peerSettings", "settings": {"_": "peerSettings"},
                "users": self.users(self.me(session))}

    def on_messages_getDialogFilters(self, session, query):
        return {"_": "messages.dialogFilters"}

    def on_messages_readHistory(self, session, query):
        return {"_": "messages.affectedMessages", "pts": 1, "pts_count": 0}

    # The feed's bot: its init data is what the feed's server gives the app a token for.

    def on_contacts_resolveUsername(self, session, query):
        person = self.me(session)
        if query["username"].lower() != "telenokapp":
            raise RpcError("USERNAME_NOT_OCCUPIED")
        return {"_": "contacts.resolvedPeer", "peer": self.peer(self.bot),
                "users": [self.user(self.bot, person)]}

    def on_messages_requestWebView(self, session, query):
        person = self.me(session)
        data = urllib.parse.urlencode({
            "query_id": secrets.token_hex(8), "user": json.dumps({"id": person, "first_name": "Stand"}),
            "auth_date": int(time.time()), "hash": secrets.token_hex(32)})
        self.init_data[data] = person
        self.event("init data", person=person)
        return {"_": "webViewResultUrl", "url": "%s#tgWebAppData=%s&tgWebAppVersion=9.0" % (
            query.get("url", ""), urllib.parse.quote(data, safe=""))}

    on_messages_requestSimpleWebView = on_messages_requestWebView

    # The invitation to Telenok after a call.

    def on_messages_getInlineBotResults(self, session, query):
        person = self.me(session)
        self.event("invitation asked", person=person, bot=self.target(person, query["bot"]),
                   peer=self.target(person, query["peer"]), query=query["query"])
        if self.invitation == "refused":
            raise RpcError("BOT_RESPONSE_TIMEOUT")
        self.asked = secrets.randbits(62)
        result = {"_": "messages.botResults", "query_id": self.asked, "cache_time": 0, "results": [{
            "_": "botInlineResult", "type": "article", "title": "Stand",
            "id": "another" if self.invitation == "another" else "telenok-app-invite-v1",
            "send_message": {"_": "botInlineMessageText", "message": "Stand invitation"}}]}
        if self.invitation == "late":
            raise Late(18, result)
        return result

    def on_messages_sendInlineBotResult(self, session, query):
        person = self.me(session)
        whom = self.target(person, query["peer"])
        self.event("invitation sent", person=person, peer=whom, id=query["id"],
                   asked=query["query_id"] == self.asked, random=query["random_id"])
        if whom != self.other(person):
            raise RpcError("PEER_ID_INVALID")
        self.sent.append((len(self.sent) + 2, person, int(time.time())))
        self.pts += 1

        def new(viewer):
            return {"_": "updateNewMessage", "message": self.last(viewer), "pts": self.pts, "pts_count": 1}

        self.push(whom, new(whom))
        return self.updates(person, {"_": "updateMessageID", "id": self.sent[-1][0],
                                     "random_id": query["random_id"]}, new(person))

    # Calls.

    def on_messages_getDhConfig(self, session, query):
        return {"_": "messages.dhConfig", "g": 3, "p": self.prime.to_bytes(256, "big"), "version": 1,
                "random": secrets.token_bytes(256)}

    def on_phone_getCallConfig(self, session, query):
        return {"_": "dataJSON", "data": "{}"}

    def on_phone_saveCallDebug(self, session, query):
        return True

    def on_phone_saveCallLog(self, session, query):
        return True

    def phone_call(self, kind, **more):
        call = self.call
        return {"_": kind, "id": call["id"], "access_hash": call["hash"], "date": call["date"],
                "admin_id": call["from"], "participant_id": call["to"], "protocol": self.protocol(), **more}

    def protocol(self):
        """What both can: Telegram names one version."""
        call = self.call
        common = [one for one in call["versions"][0]
                  if len(call["versions"]) == 1 or one in call["versions"][1]]
        if len(call["versions"]) == 2:
            chosen = self.version or max(common, key=lambda one: tuple(map(int, one.split("."))))
            if chosen not in common:
                raise RpcError("CALL_PROTOCOL_LAYER_INVALID")
            common = [chosen]
        return {"_": "phoneCallProtocol", "udp_p2p": True, "udp_reflector": True, "min_layer": 65,
                "max_layer": 92, "library_versions": common}

    def answered(self, person, call):
        return {"_": "phone.phoneCall", "phone_call": call, "users": self.users(person)}

    def tell(self, person, call):
        self.push(person, {"_": "updatePhoneCall", "phone_call": call})

    def current(self, session, query, side=None):
        person = self.me(session)
        call = self.call
        peer = query["peer"]
        if (not call or call["ended"] or peer["id"] != call["id"] or peer["access_hash"] != call["hash"]
                or person not in (call["from"], call["to"]) or side and call[side] != person):
            raise RpcError("CALL_PEER_INVALID")
        return person, call

    def on_phone_requestCall(self, session, query):
        person = self.me(session)
        whom = self.target(person, query["user_id"])
        if whom != self.other(person):
            raise RpcError("USER_ID_INVALID")
        if self.refusal:
            self.event("refused", person=person, error=self.refusal)
            raise RpcError(self.refusal)
        self.call = {"id": secrets.randbits(62), "hash": secrets.randbits(62), "date": int(time.time()),
                     "from": person, "to": whom, "versions": [query["protocol"]["library_versions"]],
                     "ended": None, "signaling": {person: 0, whom: 0}}
        self.event("requested", person=person, versions=query["protocol"]["library_versions"])
        self.tell(whom, self.phone_call("phoneCallRequested", g_a_hash=query["g_a_hash"]))
        return self.answered(person, self.phone_call("phoneCallWaiting"))

    def on_phone_receivedCall(self, session, query):
        _, call = self.current(session, query, "to")
        self.event("ringing", person=call["to"])
        self.tell(call["from"], self.phone_call("phoneCallWaiting", receive_date=int(time.time())))
        return True

    def on_phone_acceptCall(self, session, query):
        person, call = self.current(session, query, "to")
        call["versions"].append(query["protocol"]["library_versions"])
        call["g_b"] = query["g_b"]
        self.event("accepted", person=person)
        self.tell(call["from"], self.phone_call("phoneCallAccepted", g_b=query["g_b"]))
        return self.answered(person, self.phone_call("phoneCallWaiting"))

    def on_phone_confirmCall(self, session, query):
        person, call = self.current(session, query, "from")
        connections = self.servers()

        def ready(g):
            return self.phone_call("phoneCall", g_a_or_b=g, key_fingerprint=query["key_fingerprint"],
                                   connections=connections, start_date=int(time.time()))

        self.event("confirmed", person=person, version=self.protocol()["library_versions"][0])
        self.tell(call["to"], ready(query["g_a"]))
        return self.answered(person, ready(call["g_b"]))

    def on_phone_sendSignalingData(self, session, query):
        person, call = self.current(session, query)
        call["signaling"][person] += 1
        self.push(self.other(person), {
            "_": "updatePhoneCallSignalingData", "phone_call_id": call["id"], "data": query["data"]})
        return True

    def on_phone_discardCall(self, session, query):
        person, call = self.current(session, query)
        reason = query["reason"]["_"]
        call["ended"] = reason
        self.event("discarded", person=person, reason=reason, duration=query["duration"])
        ended = {"_": "updatePhoneCall", "phone_call": {
            "_": "phoneCallDiscarded", "id": call["id"], "reason": query["reason"],
            "duration": query["duration"]}}
        self.push(self.other(person), ended)
        return self.updates(person, ended)
