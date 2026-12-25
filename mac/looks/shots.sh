#!/bin/bash
# The looks on the stand: shots.sh <Telenok.app that reads files> <folder made by make.py> <directory>. Nobody signs in.
set -uo pipefail
app="$1"; looks="$(cd "$2" && pwd)"; mkdir -p "$3"; out="$(cd "$3" && pwd)"
stand="$(cd "$(dirname "$0")/../stand" && pwd)"; work="$RUNNER_TEMP/stand"; mkdir -p "$work"
python3 -m venv "$work/py" && "$work/py/bin/pip" install -q cryptography==46.0.3 || exit 1
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
curl -fsSL -m 60 -o "$work/api.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl" || exit 1
curl -fsSL -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp" || exit 1
curl -fsSL -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export || exit 1
swiftc -O -o "$RUNNER_TEMP/find-text" "$stand/find-text.swift" || exit 1
swiftc -O -o "$RUNNER_TEMP/circles" "$stand/circles.swift" || exit 1
echo "127.0.0.1 osx.telegram.org" | sudo tee -a /etc/hosts >/dev/null
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
# The bubbles of these looks have no tails.
defaults write me.telenok.app telenok.messageTails -bool false
code=0
for look in calm warm bold; do
  TELENOK_LOOK="$looks/$look/look.json" TG_LOOM_OVERRIDES="$looks/$look/screens" \
    "$work/py/bin/python" "$stand/run.py" "$app" "$work/api.tl" "$work/prime.cpp" "$work/ru.strings" "$out" "$look" || code=1
  # Whether the colours were read and whether a screen was refused.
  grep -h -i -E "^look |override|Loom screen" "$out/$look-app.log" | sort | uniq -c | head -20
  grep -q "^look .* read" "$out/$look-app.log" || { echo "$look: THE COLOURS WERE NOT READ"; code=1; }
done
exit $code
