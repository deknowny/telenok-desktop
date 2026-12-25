#!/usr/bin/env python3
"""Do answers come whole from mthell's router by a way around, in each framing a client may ask for.

usage: telenok-frames.py <program of telenok-patience.c>      as the group `blocked`, see telenok-blocked.yml

Abridged (what tdesktop speaks with a plain secret) counts in words of 4 bytes, padded intermediate (with a `dd` one)
in bytes. Three questions in a connection: after a frame of another length than it says nothing can be read.
Only for a runner of CI; prints lengths alone.
"""
from collections import Counter
import hashlib
import importlib.util
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

spec = importlib.util.spec_from_file_location("blocked", Path(__file__).with_name("telenok-blocked.py"))
blocked = importlib.util.module_from_spec(spec)
spec.loader.exec_module(blocked)
ABRIDGED, INTERMEDIATE, PADDED = b"\xef", b"\xee", b"\xdd"


class Broken(Exception):
    pass


def frame(framing, message):
    if framing == ABRIDGED:
        return bytes([len(message) // 4]) + message
    tail = os.urandom(os.urandom(1)[0] % 16) if framing == PADDED else b""
    return struct.pack("<I", len(message) + len(tail)) + message + tail


def talk(port, secret, framing, seconds, questions=3):
    """What each answer has after its message, in bytes; Broken when an answer is not one."""
    while True:
        head = bytearray(os.urandom(64))
        if head[0] != 0xEF and head[4:8] != bytes(4) and head[:4] not in (
                b"HEAD", b"POST", b"GET ", b"OPTI", b"\x16\x03\x01\x02", b"\xdd" * 4, b"\xee" * 4):
            break
    head[56:60], head[60:62] = framing * 4, struct.pack("<h", 2)
    send = Cipher(algorithms.AES(hashlib.sha256(bytes(head[8:40]) + secret).digest()),
                  modes.CTR(bytes(head[40:56]))).encryptor()
    back = bytes(head[8:56])[::-1]
    receive = Cipher(algorithms.AES(hashlib.sha256(back[:32] + secret).digest()), modes.CTR(back[32:])).decryptor()
    head[56:] = send.update(bytes(head))[56:]
    tails, got = [], b""
    with socket.create_connection(("127.0.0.1", port), 1) as link:
        link.settimeout(seconds)

        def take(count):
            nonlocal got
            while len(got) < count:
                part = link.recv(4096)
                if not part:
                    raise Broken("closed")
                got += receive.update(part)
            taken, got = got[:count], got[count:]
            return taken

        opening = bytes(head)
        for _ in range(questions):
            nonce = os.urandom(16)
            body = struct.pack("<I", 0xBE7E8EF1) + nonce
            link.sendall(opening + send.update(frame(framing, struct.pack("<qqi", 0, int(time.time()) << 32, len(body)) + body)))
            opening = b""
            try:
                length = take(1)[0] * 4 if framing == ABRIDGED else struct.unpack("<I", take(4))[0]
                if not 40 <= length < 508:
                    raise Broken("length")
                answer = take(length)
            except TimeoutError:
                raise Broken("no answer") from None
            if answer[:8] != bytes(8) or answer[24:40] != nonce:
                raise Broken("not an answer")
            tails.append(length - 20 - struct.unpack("<I", answer[16:20])[0])
    return tails


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.environ.get("GITHUB_ACTIONS"):
        sys.exit(__doc__)
    blocked.closed()
    process = subprocess.Popen([sys.argv[1]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True)
    _, port, secret = process.stdout.readline().split()
    port, secret = int(port), bytes.fromhex(secret)
    talk(port, secret, INTERMEDIATE, 60, 1)
    print("the way around is found", flush=True)
    for name, framing in ("abridged", ABRIDGED), ("intermediate", INTERMEDIATE), ("padded", PADDED):
        whole, broken, tails = 0, Counter(), Counter()
        for _ in range(20):
            try:
                tails.update(talk(port, secret, framing, 5))
                whole += 1
            except (Broken, OSError) as error:
                broken[str(error) if isinstance(error, Broken) else type(error).__name__] += 1
        print("%s: %d of 20 connections whole, broken %s, bytes after the message %s" % (
            name, whole, dict(broken), dict(sorted(tails.items()))), flush=True)
    process.kill()
