#!/bin/bash
# Screenshots of a freshly built Telenok (Linux) before login, on a virtual X server.
# usage: xvfb-run -a -s "-screen 0 1280x800x24" telenok-screens.sh <Telenok binary> <out dir>
#
# The app starts with an empty -workdir in a temp dir (no tdata, no account),
# nothing is typed into it and no login happens, so no keys or user data can
# appear. Screens (best effort, every step is attempted; the whole screen):
#   01-start           intro, first screen
#   02-settings        intro "Settings" button (top right): language, connection/proxy
#   03-settings-closed after Escape
#   04-next            Enter on the intro: QR login screen
#   05-phone           click on "Log in using phone number" (under the QR code)
#   06-phone-back      after Escape
set -u
BIN=$1
OUT=$2
TIMEOUT=${TELENOK_WINDOW_TIMEOUT:-60}
mkdir -p "$OUT"
WORKDIR=$(mktemp -d)
LOG=$(mktemp)

shot() {
    import -window root "$OUT/$1.png" && echo "saved $OUT/$1.png"
}

"$BIN" -workdir "$WORKDIR" >"$LOG" 2>&1 &
PID=$!
echo "started pid $PID"

WIN=
for _ in $(seq "$TIMEOUT"); do
    if ! kill -0 "$PID" 2>/dev/null; then
        echo "Telenok exited before showing a window; its output (last lines):"
        tail -n 30 "$LOG" | grep -v -i 'api_hash\|api_id'
        shot 00-no-window
        exit 1
    fi
    WIN=$(xdotool search --onlyvisible --pid "$PID" 2>/dev/null | tail -1)
    [ -n "$WIN" ] && break
    sleep 1
done
if [ -z "$WIN" ]; then
    echo "no window in ${TIMEOUT}s"
    shot 00-no-window
    kill "$PID" 2>/dev/null
    exit 1
fi
echo "window $WIN: $(xdotool getwindowname "$WIN" 2>/dev/null)"
sleep 8
eval "$(xdotool getwindowgeometry --shell "$WIN")"   # WIDTH HEIGHT X Y
echo "geometry ${WIDTH}x${HEIGHT}+${X}+${Y}"
xdotool windowactivate --sync "$WIN" 2>/dev/null || xdotool windowfocus "$WIN"

click() {   # x y relative to the window
    xdotool mousemove --window "$WIN" "$1" "$2" click 1
}

shot 01-start

click $(( WIDTH - 70 )) 35          # intro "Settings" round button
sleep 3
shot 02-settings
xdotool key --window "$WIN" Escape
sleep 2
shot 03-settings-closed

xdotool key --window "$WIN" Return  # "Start Messaging"
sleep 8
shot 04-next

click $(( WIDTH / 2 )) $(( HEIGHT - 75 ))   # "Log in using phone number"
sleep 4
shot 05-phone
xdotool key --window "$WIN" Escape
sleep 2
shot 06-phone-back

kill "$PID" 2>/dev/null
sleep 2
kill -9 "$PID" 2>/dev/null
# The workdir and the app's output are not uploaded.
rm -rf "$WORKDIR" "$LOG"
exit 0
