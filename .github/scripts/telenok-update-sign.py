#!/usr/bin/env python3
"""Signs a package of an update from a build and writes the map of updates for it. Not for CI: the key is not there.

usage: telenok-update-sign.py <td-update-....unsigned> <key.pem> <key id> <out dir>

The out dir gets the signed package and `current`, where the other platforms' lines stay as they were. See
docs/telenok-updates.md.
"""
import base64
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import hashlib

NAMES = {"win-x64": "win64", "linux-x64": "linux"}


def openssl(*arguments):
    return subprocess.run(["openssl", *map(str, arguments)], check=True, capture_output=True).stdout


def main(unsigned, key, key_id, out):
    name = unsigned.name.removesuffix(".unsigned")
    parts = re.fullmatch(r"td-update-(win-x64|linux-x64)-(\d+)", name)
    if name == unsigned.name or not parts:
        sys.exit("not an unsigned package: %s" % unsigned.name)
    data = unsigned.read_bytes()
    # Magic, format, channel, os, arch, version, time, manifest: as in core/update_verify.cpp.
    if data[:4] != b"TDUP" or data[8] != 0:
        sys.exit("not a package of the stable channel")
    version = struct.unpack_from("<Q", data, 11)[0] >> 32
    if version != int(parts[2]):
        sys.exit("the package is of the version %d" % version)
    size, = struct.unpack_from("<I", data, 27)
    signed = 31 + size  # What is signed ends here.
    known = [one for one in json.loads(data[31:signed])["keys"] if one["id"] == key_id]
    if not known:
        sys.exit("the app does not know the key %s" % key_id)
    raw = openssl("pkey", "-in", key, "-pubout", "-outform", "DER")[-32:]
    text = known[0]["x"]
    if base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)) != raw:
        sys.exit("the file is not the key %s" % key_id)
    manifest_signature, = struct.unpack_from("<I", data, signed)
    count = signed + 4 + manifest_signature
    if struct.unpack_from("<I", data, count)[0]:
        sys.exit("the package has a signature already")
    rest = data[count + 4:]
    payload, = struct.unpack_from("<I", rest)
    if len(rest) != 4 + payload:
        sys.exit("the package is cut")
    with tempfile.TemporaryDirectory() as folder:
        message, signature, public = (Path(folder) / one for one in ("message", "signature", "public"))
        message.write_bytes(data[:signed] + hashlib.sha256(rest[4:]).digest())
        openssl("pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", message, "-out", signature)
        public.write_bytes(openssl("pkey", "-in", key, "-pubout"))
        openssl("pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", public, "-in", message, "-sigfile", signature)
        proof = signature.read_bytes()
    own = key_id.encode()
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_bytes(data[:count] + struct.pack("<II", 1, len(own)) + own
                             + struct.pack("<I", len(proof)) + proof + rest)
    current = out / "current"
    updates = json.loads(current.read_text()) if current.exists() else {}
    updates[NAMES[parts[1]]] = {"stable": {"released": str(version),
                                           "link": "/td-update-%s-{version}" % parts[1]}}
    current.write_text(json.dumps(updates, indent=1) + "\n")
    print(out / name)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
