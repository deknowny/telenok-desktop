#!/bin/bash
# list.sh <Telenok.app that reads files> <folder made by make.py, or -> <directory> <ru|en> [film]: list.py's things. Nobody signs in.
# "-" is the look inside the app itself.
set -uo pipefail
app="$1"; looks="$2"; mkdir -p "$3"; out="$(cd "$3" && pwd)"; language="$4"; film="${5:-}"
here="$(cd "$(dirname "$0")" && pwd)"; stand="$here/../stand"; work="$RUNNER_TEMP/stand"; mkdir -p "$work"
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
(python3 -m venv "$work/py" && "$work/py/bin/pip" install -q cryptography==46.0.3 pillow) & a=$!
(curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/api.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl" \
  && curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp" \
  && curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export) & b=$!
(swiftc -O -o "$RUNNER_TEMP/find-text" "$stand/find-text.swift" && swiftc -O -o "$RUNNER_TEMP/scroll" "$here/scroll.swift" && swiftc -O -o "$RUNNER_TEMP/window" "$here/window.swift" && swiftc -O -o "$RUNNER_TEMP/mouse-click" "$here/../mouse-click.swift") & c=$!
if [ "$app" = native ]; then  # Telegram itself, to put ours beside it.
  curl -fsSL --retry 3 -m 180 -o "$work/native.dmg" https://telegram.org/dl/macos || exit 1
  mount="$(hdiutil attach -nobrowse -readonly "$work/native.dmg" | sed -n 's|.*\(/Volumes/.*\)|\1|p' | head -1)"
  mkdir -p "$work/native"; ditto "$mount/Telegram.app" "$work/native/Telegram.app"; hdiutil detach "$mount" >/dev/null
  app="$work/native/Telegram.app"; echo "native $(defaults read "$app/Contents/Info" CFBundleShortVersionString)"
fi
wait $a && wait $b && wait $c || exit 1
if [ "$film" = button ]; then
  export ARROW="$RUNNER_TEMP/arrow.dylib" TELENOK_ARROW="$here/arrow.png"
  clang -fobjc-arc -dynamiclib -framework AppKit -o "$ARROW" "$here/arrow.m" && codesign --force --sign - "$ARROW" || exit 1
fi
if [ -f "$looks/trial" ]; then
  export PREVIEW="$RUNNER_TEMP/trial.dylib"
  clang -fobjc-arc -dynamiclib -framework AppKit -framework QuartzCore -o "$PREVIEW" "$here/trial.m" && codesign --force --sign - "$PREVIEW" || exit 1
fi
echo "127.0.0.1 osx.telegram.org" | sudo tee -a /etc/hosts >/dev/null
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
[ "$language" = ru ] || { defaults write -g AppleLanguages -array "$language"; killall SystemUIServer ControlCenter Dock 2>/dev/null; sleep 4; }
if [ "$looks" != - ]; then
  looks="$(cd "$looks" && pwd)"; export TELENOK_LOOK="$looks/look.json" TG_LOOM_OVERRIDES="$looks/screens"
fi
"$work/py/bin/python" "$here/list.py" "$app" "$work/api.tl" "$work/prime.cpp" "$work/ru.strings" "$out" "$language" $film
code=$?
grep -h -i -E "^look |^preview|dyld|override|Loom screen|falls back" "$out/app.log" | sort | uniq -c | head -20
exit $code
