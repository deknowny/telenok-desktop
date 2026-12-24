#!/bin/bash
# Chats on the stand: all.sh <Telenok.app> <directory>. Ours in its own accent, in Telegram's blue and without glass,
# and Telegram's own app beside it; the same invented chats, nobody signs in.
set -euo pipefail
app="$1"; out="$2"; here="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$out"
work="$RUNNER_TEMP/stand"; mkdir -p "$work"
python3 -m venv "$work/py"; "$work/py/bin/pip" install -q cryptography==46.0.3
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
curl -fsSL -m 60 -o "$work/api-233.tl" "$D/a6df181ac4/Telegram/SourceFiles/mtproto/scheme/api.tl"
curl -fsSL -m 60 -o "$work/api-235.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl"
curl -fsSL -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp"
curl -fsSL -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export
if [ ! -d "$work/native/Telegram.app" ]; then
  curl -fsSL -m 180 -o "$work/native.dmg" https://telegram.org/dl/macos
  mount="$(hdiutil attach -nobrowse -readonly "$work/native.dmg" | sed -n 's|.*\(/Volumes/.*\)|\1|p' | head -1)"
  ditto "$mount/Telegram.app" "$work/native/Telegram.app"; hdiutil detach "$mount" >/dev/null
fi
swiftc -O -o "$RUNNER_TEMP/find-text" "$here/find-text.swift"
run() {
  local scheme=235
  case "$(defaults read "$1/Contents/Info" CFBundleShortVersionString)" in 13.2*) scheme=233 ;; esac
  "$work/py/bin/python" "$here/run.py" "$1" "$work/api-$scheme.tl" "$work/prime.cpp" "$work/ru.strings" "$out" "$2"
}
code=0
# Builds on 13.2 have the look that is gone: beside them only Telegram's own app is worth a picture.
case "$(defaults read "$app/Contents/Info" CFBundleShortVersionString)" in
  13.2*) ;;
  *) run "$app" telenok || code=1
     TELENOK_BLUE=1 run "$app" blue || code=1
     TELENOK_PLATES=1 run "$app" plates || code=1 ;;
esac
run "$work/native/Telegram.app" native || code=1
exit $code
