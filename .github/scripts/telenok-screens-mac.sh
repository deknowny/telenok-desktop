#!/bin/bash
# The first window of a freshly built Telenok.app, before login: an empty
# -workdir, no account. usage: telenok-screens-mac.sh <Telenok.app> <out dir>
# 01-start.png is there only when the app opened a window and stayed alive.
set -u
APP=$1
OUT=$2
mkdir -p "$OUT"
WORKDIR=$(mktemp -d)
LOG=$(mktemp)
cat > "$WORKDIR.swift" <<'SWIFT'
import CoreGraphics
let pid = Int(CommandLine.arguments[1])!
let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
for w in list where (w[kCGWindowOwnerPID as String] as? Int) == pid {
    let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
    if let width = b["Width"] as? Double, let height = b["Height"] as? Double, width > 200, height > 200 {
        print(w[kCGWindowNumber as String] as? Int ?? 0, Int(width), Int(height))
        break
    }
}
SWIFT
swiftc -o "$WORKDIR.windows" "$WORKDIR.swift" || exit 1

"$APP/Contents/MacOS/Telenok" -workdir "$WORKDIR/" >"$LOG" 2>&1 &
PID=$!
WINDOW=
for _ in $(seq 60); do
    if ! kill -0 "$PID" 2>/dev/null; then break; fi
    WINDOW=$("$WORKDIR.windows" "$PID")
    [ -n "$WINDOW" ] && break
    sleep 1
done
echo "window: ${WINDOW:-none}"
sleep 20   # the guest feed loads from the feed server
if [ -z "$WINDOW" ] || ! kill -0 "$PID" 2>/dev/null; then
    echo "Telenok opened no window or exited; its output:"
    tail -n 30 "$LOG" | grep -v -i 'api_hash\|api_id'
    screencapture -x "$OUT/00-no-window.png"
    kill "$PID" 2>/dev/null
    exit 1
fi
screencapture -x "$OUT/01-start.png"
kill "$PID" 2>/dev/null
