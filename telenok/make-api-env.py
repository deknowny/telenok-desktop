#!/usr/bin/env python3
"""Write Telenok's api_id/api_hash as a docker env file (mode 600), printing no values.

usage: python3 -I telenok/make-api-env.py <telegram.prod.json> [telenok/secrets/api.env]

The json is {"api_id": <int>, "api_hash": "<hex>"} (garvis telenok/secrets/telegram.prod.json).
The output is gitignored; copy it to the build host with scp and keep it 600 there.
"""
import json
import os
import re
import sys

src = sys.argv[1]
dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "secrets", "api.env")

data = json.load(open(src, encoding="utf-8"))
api_id = int(data["api_id"])
api_hash = str(data["api_hash"])
if api_id <= 0 or not re.fullmatch(r"[0-9a-f]{32}", api_hash):
    sys.exit("unexpected api_id/api_hash format")

os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("TELENOK_API_ID=%d\nTELENOK_API_HASH=%s\n" % (api_id, api_hash))
os.chmod(dst, 0o600)
print("wrote", dst)
