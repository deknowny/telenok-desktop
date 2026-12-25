#!/bin/bash
# The first start on a Mac that never had the app: first.sh <Telenok.app> <directory>. As a person does it: from a browser, into Applications, a double click.
# Every window on the way is on a picture. One question is expected, the system's "downloaded from the Internet"; any other is a failure.
set -uo pipefail
app=/Applications/Telenok.app; out="$2"; mkdir -p "$out"
swiftc -O -o "$RUNNER_TEMP/find-text" "$(dirname "$0")/../stand/find-text.swift" || exit 1
ditto "$1" "$app"
xattr -r -w com.apple.quarantine "0083;$(printf %x "$(date +%s)");Safari;$(uuidgen)" "$app"
spctl -a -vv "$app" 2>&1 | tee "$out/gatekeeper.txt"
grep -q "Notarized Developer ID" "$out/gatekeeper.txt" || { echo "NOT ACCEPTED"; exit 1; }
open "$app" > "$out/open.txt" 2>&1 &  # It waits until a person answers the question.
sleep 12; screencapture -x "$out/1-question.png"
found="$("$RUNNER_TEMP/find-text" "Открыть" "Open")"
echo "the system's question: ${found:-none}"
[ -n "$found" ] && cliclick "c:${found% *},${found#* }"
sleep 30; screencapture -x "$out/2-first-window.png"
pgrep -x Telenok >/dev/null && echo "it runs" || { echo "IT DOES NOT RUN"; exit 1; }
code=0
for word in "Не открывать" "Переместить в Корзину" "Move to Trash" "Запретить" "Не разрешать" "Don’t Allow" "Связка ключей" "Разрешать всегда" "Always Allow"; do
  "$RUNNER_TEMP/find-text" "$word" >/dev/null && { echo "A WINDOW ASKS: $word"; code=1; }
done
osascript -e 'tell application "Telenok" to quit' ; sleep 6
open "$app" & sleep 15; screencapture -x "$out/3-second-start.png"
pgrep -x Telenok >/dev/null && echo "it runs again" || { echo "IT DOES NOT RUN AGAIN"; code=1; }
pkill -x Telenok
exit $code
