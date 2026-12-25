#!/bin/bash
# Our look on the stand: shots.sh <Telenok.app that reads files> <folder made by make.py> <directory>. Nobody signs in.
set -uo pipefail
app="$1"; looks="$(cd "$2" && pwd)"; mkdir -p "$3"; out="$(cd "$3" && pwd)"
stand="$(cd "$(dirname "$0")/../stand" && pwd)"; work="$RUNNER_TEMP/stand"; mkdir -p "$work"
python3 -m venv "$work/py" && "$work/py/bin/pip" install -q cryptography==46.0.3 || exit 1
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/api.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl" || exit 1
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp" || exit 1
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export || exit 1
swiftc -O -o "$RUNNER_TEMP/find-text" "$stand/find-text.swift" || exit 1
swiftc -O -o "$RUNNER_TEMP/circles" "$stand/circles.swift" || exit 1
swiftc -O -o "$RUNNER_TEMP/scroll-down" "$stand/scroll-down.swift" || exit 1
echo "127.0.0.1 osx.telegram.org" | sudo tee -a /etc/hosts >/dev/null
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
if [ -n "${GREY:-}" ]; then
  export PREVIEW="$RUNNER_TEMP/preview.dylib" TELENOK_PLATES=1
  clang -fobjc-arc -dynamiclib -framework AppKit -framework QuartzCore -o "$PREVIEW" "$(dirname "$0")/preview.m" && codesign --force --sign - "$PREVIEW" || exit 1
  # "Online" takes the text's accent in the new build; the earlier one takes the buttons', which this picture has nowhere else.
  python3 -c 'import json, sys; p = sys.argv[1]; look = json.load(open(p)); dark = look["dark"]; dark["accent"] = dark["basicAccent"] = dark["link"]; json.dump(look, open(p, "w"))' "$looks/look.json" || exit 1
fi
# The owner's choice was shown without tails.
defaults write me.telenok.app telenok.messageTails -bool false
TELENOK_LOOK="$looks/look.json" TG_LOOM_OVERRIDES="$looks/screens" \
  "$work/py/bin/python" "$(dirname "$0")/scenes.py" "$app" "$work/api.tl" "$work/prime.cpp" "$work/ru.strings" "$out"
code=$?
# Whether the colours were read and whether a screen was refused.
grep -h -i -E "^look |^preview|dyld|override|Loom screen" "$out/app.log" | sort | uniq -c | head -20
grep -q "^look .* read" "$out/app.log" || { echo "THE COLOURS WERE NOT READ"; code=1; }
exit $code
