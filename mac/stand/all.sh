#!/bin/bash
# Chats on the stand: all.sh <Telenok.app> <directory>. Ours in its own accent, in Telegram's blue and without glass,
# and Telegram's own app beside it; the same invented chats, nobody signs in.
set -euo pipefail
app="$1"; out="$2"; here="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$out"
work="$RUNNER_TEMP/stand"; mkdir -p "$work"
python3 -m venv "$work/py"; "$work/py/bin/pip" install -q cryptography==46.0.3
# Away from where it was built: a debug build may take its library from there, with Telegram's own key in it.
case "$app" in */dd/Build/*) mv "${app%%/dd/Build/*}/dd" "$work/built"; app="$work/built/Build/${app##*/dd/Build/}" ;; esac
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/api-233.tl" "$D/a6df181ac4/Telegram/SourceFiles/mtproto/scheme/api.tl"
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/api-234.tl" "$D/cfcbbde709/Telegram/SourceFiles/mtproto/scheme/api.tl"
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/api-235.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl"
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp"
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export
if [ ! -d "$work/native/Telegram.app" ]; then
  curl -fsSL -m 180 -o "$work/native.dmg" https://telegram.org/dl/macos
  mount="$(hdiutil attach -nobrowse -readonly "$work/native.dmg" | sed -n 's|.*\(/Volumes/.*\)|\1|p' | head -1)"
  ditto "$mount/Telegram.app" "$work/native/Telegram.app"; hdiutil detach "$mount" >/dev/null
fi
swiftc -O -o "$RUNNER_TEMP/find-text" "$here/find-text.swift"
swiftc -O -o "$RUNNER_TEMP/circles" "$here/circles.swift"
swiftc -O -o "$RUNNER_TEMP/scroll-down" "$here/scroll-down.swift"
run() {
  local scheme=235
  case "$(defaults read "$1/Contents/Info" CFBundleShortVersionString)" in 13.2*) scheme=233 ;; esac
  scheme="${3:-$scheme}"
  echo "$2 is $(defaults read "$1/Contents/Info" CFBundleShortVersionString) build $(defaults read "$1/Contents/Info" CFBundleVersion)"
  "$work/py/bin/python" "$here/run.py" "$1" "$work/api-$scheme.tl" "$work/prime.cpp" "$work/ru.strings" "$out" "$2"
}
# The App Store has 13.3.0 yet, and that is the look people know.
curl -fsSL -m 180 -o "$work/133.zip" https://osx.telegram.org/updates/Telegram-13.3.0.283611.app.zip
mkdir -p "$work/133"; ditto -x -k "$work/133.zip" "$work/133"
# Nothing updates itself from here on: everything needed is already taken.
echo "127.0.0.1 osx.telegram.org" | sudo tee -a /etc/hosts >/dev/null
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
# Its sign-in screens come before the stand takes Telegram's addresses.
# On a copy: with a network the app updates itself in place, and the stand would then show another version.
version() { defaults read "$1/Contents/Info" CFBundleShortVersionString; }
if [ -n "${SIGN_IN:-}" ]; then
  ditto "$work/133/Telegram.app" "$work/133-sign-in/Telegram.app"
  ONLY=store bash "$here/../shots.sh" "$work/133-sign-in/Telegram.app" "$out"
  echo "sign-in copy after its shots: $(version "$work/133-sign-in/Telegram.app")"
fi
code=0
# Telegram's own app is the first to run here: a first run on a clean Mac has lost circles of the list, whose fault is that?
run "$work/native/Telegram.app" native || code=1
# Builds on 13.2 have the look that is gone: beside them only Telegram's own app is worth a picture.
case "$(defaults read "$app/Contents/Info" CFBundleShortVersionString)" in
  13.2*) ;;
  *) run "$app" signin || code=1
     run "$app" number || code=1
     run "$app" telenok || code=1
     TELENOK_BLUE=1 run "$app" blue || code=1
     TELENOK_PLATES=1 run "$app" plates || code=1 ;;
esac
# Its layer is not in the public sources: the older of the two first.
run "$work/133/Telegram.app" store 234 || run "$work/133/Telegram.app" store235 235 || echo "::warning::Telegram 13.3.0 is not whole on the stand"
exit $code
