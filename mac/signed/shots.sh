#!/bin/bash
# The signed app as it is, with chats of the stand: shots.sh <Telenok-stand's Telenok.app> <directory>. No colours, screens or
# painting of ours are laid over it, so these pictures say what a person will see. Nobody signs in.
set -uo pipefail
app="$1"; mkdir -p "$2"; out="$(cd "$2" && pwd)"
here="$(cd "$(dirname "$0")/.." && pwd)"; stand="$here/stand"; work="$RUNNER_TEMP/stand"; mkdir -p "$work"
python3 -m venv "$work/py" && "$work/py/bin/pip" install -q cryptography==46.0.3 || exit 1
D=https://raw.githubusercontent.com/telegramdesktop/tdesktop
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/api.tl" "$D/38dc2f5bb8/Telegram/SourceFiles/mtproto/scheme/api.tl" || exit 1
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/prime.cpp" "$D/dev/Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp" || exit 1
curl -fsSL --retry 5 --retry-all-errors -m 60 -o "$work/ru.strings" https://translations.telegram.org/ru/macos/export || exit 1
for tool in find-text circles scroll-down; do swiftc -O -o "$RUNNER_TEMP/$tool" "$stand/$tool.swift" || exit 1; done
echo "127.0.0.1 osx.telegram.org" | sudo tee -a /etc/hosts >/dev/null
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
# The short walk of the previews: the chat, the list's end, the calls, the settings.
sed 's/if os.environ.get("PREVIEW"):/if True:/' "$here/looks/scenes.py" > "$here/looks/scenes-signed.py"
grep -c '^        if True:' "$here/looks/scenes-signed.py" || exit 1
unset PREVIEW TELENOK_LOOK TG_LOOM_OVERRIDES TELENOK_PLATES TELENOK_GLASS
"$work/py/bin/python" "$here/looks/scenes-signed.py" "$app" "$work/api.tl" "$work/prime.cpp" "$work/ru.strings" "$out"
