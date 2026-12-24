#!/bin/bash
# Screens before login, in Russian: shots.sh <Telenok.app> <directory>. Nothing is typed and nobody signs in.
set -uo pipefail
app="$1"; out="$2"; mkdir -p "$out"
click() { cliclick "c:$1"; sleep "$2"; }
shot() { screencapture -x "$out/$1.png"; }
dark() { osascript -e "tell application \"System Events\" to tell appearance preferences to set dark mode to $1"; sleep 3; }
command -v cliclick >/dev/null || brew install cliclick >/dev/null 2>&1
"$app/Contents/MacOS/Telenok" -AppleLanguages '(ru)' -AppleLocale ru_RU > "$out/run.log" 2>&1 &
pid=$!
sleep 25; shot 1-start
# «Продолжить на русском» at the window's bottom.
click 449,667 12; shot 2-qr
# In Russian the link stands lower than in English.
click 449,602 6; shot 3-phone
dark true; shot 4-phone-dark-menu; dark false
if kill -0 $pid 2>/dev/null; then echo "alive at the end"; else echo "exited"; tail -40 "$out/run.log"; fi
kill $pid 2>/dev/null
cp ~/Library/Logs/DiagnosticReports/Telenok* "$out/" 2>/dev/null
exit 0
