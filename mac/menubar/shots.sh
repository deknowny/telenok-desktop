#!/bin/bash
# shots.sh <directory>: main.swift's pictures. Only on a runner of CI.
set -euo pipefail
[ "${CI:-}" = true ] || { echo "only on the CI machine"; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$1"; out="$(cd "$1" && pwd)"; work="$RUNNER_TEMP/menubar"; mkdir -p "$work"
U=https://raw.githubusercontent.com/TelegramMessenger/telegram-macos/46a3378ec05122a2adddd6ba32e0419f6c770a26/Telegram-Mac/Assets.xcassets/StatusIcon.imageset
curl -fsSL --retry 5 -o "$work/Contents.json" "$U/Contents.json"
name="$(python3 -c 'import json, sys; print([one["filename"] for one in json.load(open(sys.argv[1]))["images"] if one.get("filename")][-1])' "$work/Contents.json")"
curl -fsSL --retry 5 -o "$work/telegram.${name##*.}" "$U/$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$name")"
python3 - "$here/../look.py" "$work/status.swift" <<'P'
import re, sys
text = re.search(r'STATUS = """(.*?)"""', open(sys.argv[1]).read(), re.S).group(1).replace("\\\\", "\\")
open(sys.argv[2], "w").write("import AppKit\n" + text.replace("private func", "func").replace("TelegramThemeHooks.shared.image(.statusIcon)", "Hooks.mark"))
P
swiftc -o "$work/menubar" "$here/main.swift" "$work/status.swift"
"$work/menubar" "$here/../status.svg" "$work/telegram.${name##*.}" "$out" & app=$!
for one in true false; do
  osascript -e "tell application \"System Events\" to tell appearance preferences to set dark mode to $one"; sleep 5
  screencapture -x "$out/menubar-dark-$one.png"
done
kill $app
