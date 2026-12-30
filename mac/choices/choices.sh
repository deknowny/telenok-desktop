#!/bin/bash
# choices.sh <Telenok.app> <directory>: the stand's things for choices.py. Nobody signs in.
set -uo pipefail
app="$1"; mkdir -p "$2"; out="$(cd "$2" && pwd)"; here="$(cd "$(dirname "$0")" && pwd)"; stand="$here/../stand"
work="$RUNNER_TEMP/stand"; mkdir -p "$work"
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
(python3 -m venv "$work/py" && "$work/py/bin/pip" install -q cryptography==46.0.3 pillow==12.0.0) & a=$!
(curl -fsSL -m 60 -o "$work/api.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl" \
  && curl -fsSL -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp" \
  && curl -fsSL -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export) & b=$!
swiftc -O -o "$RUNNER_TEMP/find-text" "$stand/find-text.swift" & c=$!
wait $a && wait $b && wait $c || exit 1
echo "127.0.0.1 osx.telegram.org" | sudo tee -a /etc/hosts >/dev/null
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
"$work/py/bin/python" "$here/choices.py" "$app" "$work/api.tl" "$work/prime.cpp" "$work/ru.strings" "$out"
