#!/usr/bin/env python3
"""How long has a client of mthell's router to wait where Telegram is closed.

usage: telenok-patience.py <program of telenok-patience.c>      as the group `blocked`, see telenok-blocked.yml

tdesktop gives a connection up after 1, 2, 4 and then always 8 seconds and begins with a new one. Each client here has
an engine of its own that has never seen the network. Only for a runner of CI; addresses are not printed.
"""
import hashlib
import importlib.util
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

spec = importlib.util.spec_from_file_location("blocked", Path(__file__).with_name("telenok-blocked.py"))
blocked = importlib.util.module_from_spec(spec)
spec.loader.exec_module(blocked)


def ask(port, secret, seconds):
    """req_pq_multi to DC 2: whether its answer comes in this time."""
    while True:
        head = bytearray(os.urandom(64))
        if head[0] != 0xEF and head[4:8] != bytes(4) and head[:4] not in (
                b"HEAD", b"POST", b"GET ", b"OPTI", b"\x16\x03\x01\x02", b"\xdd" * 4, b"\xee" * 4):
            break
    head[56:60], head[60:62] = b"\xee" * 4, struct.pack("<h", 2)
    key = hashlib.sha256(bytes(head[8:40]) + secret).digest()
    send = Cipher(algorithms.AES(key), modes.CTR(bytes(head[40:56]))).encryptor()
    back = bytes(head[8:56])[::-1]
    receive = Cipher(algorithms.AES(hashlib.sha256(back[:32] + secret).digest()), modes.CTR(back[32:])).decryptor()
    head[56:] = send.update(bytes(head))[56:]
    nonce = os.urandom(16)
    body = struct.pack("<I", 0xBE7E8EF1) + nonce
    message = struct.pack("<qqi", 0, int(time.time()) << 32, len(body)) + body
    end = time.monotonic() + seconds
    with socket.create_connection(("127.0.0.1", port), 1) as link:
        link.sendall(bytes(head) + send.update(struct.pack("<I", len(message)) + message))
        got = b""
        while (left := end - time.monotonic()) > 0:
            link.settimeout(left)
            try:
                part = link.recv(4096)
            except TimeoutError:
                return False
            if not part:
                time.sleep(max(0, min(1, end - time.monotonic())))
                return False
            got += receive.update(part)
            if nonce in got:
                return True
    return False


def client(program, name, waits, total):
    with tempfile.TemporaryFile("w+") as log:
        process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True)
        _, port, secret = process.stdout.readline().split()
        begin, answered, tries = time.monotonic(), False, 0
        while not answered and time.monotonic() - begin < total:
            answered = ask(int(port), bytes.fromhex(secret), waits[min(tries, len(waits) - 1)])
            tries += 1
        print("== %s: %s after %.1f s, %d connections" % (
            name, "answered" if answered else "NO ANSWER", time.monotonic() - begin, tries), flush=True)
        process.kill()
        process.wait()
        log.seek(0)
        for line in log.read().splitlines()[-40:]:
            print("   ", blocked.shown(line))
    return answered


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.environ.get("GITHUB_ACTIONS"):
        sys.exit(__doc__)
    blocked.rules()
    client(sys.argv[1], "open network, as the app", [1, 2, 4, 8], 60)
    blocked.closed()
    for turn in range(3):
        client(sys.argv[1], "closed, as the app", [1, 2, 4, 8], 90)
        client(sys.argv[1], "closed, patient", [60], 90)
