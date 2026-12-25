#!/bin/bash
# Screenshots of a freshly built Telenok (Linux) before login, on a virtual X server.
# usage: xvfb-run -a -s "-screen 0 1280x800x24" telenok-screens.sh <Telenok binary> <out dir>
#
# The app starts with an empty -workdir in a temp dir (no tdata, no account),
# nothing is typed into it and no login happens, so no keys or user data can
# appear. Screens (best effort, every step is attempted; the whole screen):
#   01-start           first screen, no feed
#   02-settings        its settings: language, connection/proxy
#   02-settings-language  the language list: English and Russian only
#   03-settings-closed after Escape
#   04-next            Enter: the QR login screen
#   05-phone           a second start, "Log in using phone number" of the QR screen
#   06-phone-back      after Escape
#   10..16-demo-*      the feed's demo in the dark theme, in Russian (see below)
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
sleep 20
eval "$(xdotool getwindowgeometry --shell "$WIN")"   # WIDTH HEIGHT X Y
echo "geometry ${WIDTH}x${HEIGHT}+${X}+${Y}"
xdotool windowactivate --sync "$WIN" 2>/dev/null || xdotool windowfocus "$WIN"
# 01-start.png is the proof that the app works: the workflow is red without it.
if ! kill -0 "$PID" 2>/dev/null; then
    echo "Telenok exited after its window opened"
    exit 1
fi

click() {   # x y relative to the window
    xdotool mousemove --window "$WIN" "$1" "$2" click 1
}

shot 01-start

xdotool key --window "$WIN" Return  # the QR screen
sleep 8
shot 04-next

click 750 59                        # "Settings": the QR screen has it, the start one does not
sleep 3
shot 02-settings
click 349 146                       # "Language"
sleep 6
shot 02-settings-language
xdotool key --window "$WIN" Escape
sleep 2
xdotool key --window "$WIN" Escape
sleep 2
shot 03-settings-closed

kill "$PID" 2>/dev/null
sleep 2
kill -9 "$PID" 2>/dev/null
rm -rf "$WORKDIR"
WORKDIR=$(mktemp -d)
"$BIN" -workdir "$WORKDIR" >"$LOG" 2>&1 &
PID=$!
sleep 25
WIN=$(xdotool search --onlyvisible --pid "$PID" 2>/dev/null | tail -1)
xdotool windowactivate --sync "$WIN" 2>/dev/null || xdotool windowfocus "$WIN"
xdotool key --window "$WIN" Return  # the QR screen
sleep 8
click 408 498                       # "Log in using phone number"
sleep 4
shot 05-phone
xdotool key --window "$WIN" Escape
sleep 2
shot 06-phone-back

kill "$PID" 2>/dev/null
sleep 2
kill -9 "$PID" 2>/dev/null

# The interface in Russian, as the owner sees it: one start with
# TELENOK_LANG=ru downloads Telegram's Russian pack without logging in (as
# the intro's «Продолжить на русском») and keeps it in the work dir; every
# demo starts from a copy of that work dir.
rm -rf "$WORKDIR"
LANGDIR=$(mktemp -d)
TELENOK_LANG=ru "$BIN" -workdir "$LANGDIR" >"$LOG" 2>&1 &
PID=$!
sleep 30
kill "$PID" 2>/dev/null
sleep 3
kill -9 "$PID" 2>/dev/null
echo "language prep work dir: $(ls "$LANGDIR" | tr '\n' ' ')"

# The feed's demo (TELENOK_FEED_DEMO: iOS's debug account posts, no server,
# no account), dark theme, the window over the whole screen:
#   10-demo-new, 11-demo-new-scrolled, 12-demo-following, 13-demo-mine,
#   14-demo-thread; 15-demo-extra (an album, a link preview, a long text
#   with «Подробнее»: TELENOK_FEED_DEMO_EXTRA), 16-demo-extra-thread (the
#   album on top of its thread)
demo() {   # name tab thread scrolls [extra] [theme]
    rm -rf "$WORKDIR"
    WORKDIR=$(mktemp -d)
    cp -a "$LANGDIR/." "$WORKDIR/"
    env TELENOK_FEED_DEMO=1 TELENOK_THEME="${6:-dark}" TELENOK_FEED_DEMO_TAB="$2" \
        ${3:+TELENOK_FEED_DEMO_THREAD=1} \
        ${5:+TELENOK_FEED_DEMO_EXTRA=1} \
        "$BIN" -workdir "$WORKDIR" >"$LOG" 2>&1 &
    PID=$!
    WIN=
    for _ in $(seq "$TIMEOUT"); do
        WIN=$(xdotool search --onlyvisible --pid "$PID" 2>/dev/null | tail -1)
        [ -n "$WIN" ] && break
        sleep 1
    done
    if [ -n "$WIN" ]; then
        xdotool windowmove "$WIN" 0 0 windowsize "$WIN" 1280 800 2>/dev/null
        sleep 8
        if [ "$4" -gt 0 ]; then
            xdotool mousemove --window "$WIN" "${SCROLL_X:-900}" 500
            for _ in $(seq "$4"); do
                xdotool click 5
                sleep 0.2
            done
            sleep 2
        fi
        shot "$1"
    else
        echo "demo $1: no window"
    fi
    kill "$PID" 2>/dev/null
    sleep 2
    kill -9 "$PID" 2>/dev/null
}
demo 10-demo-new 0 "" 0
demo 11-demo-new-scrolled 0 "" 6
demo 12-demo-following 1 "" 0
demo 13-demo-mine 2 "" 0
demo 14-demo-thread 0 1 0
demo 15-demo-extra 0 "" 0 1
demo 16-demo-extra-thread 0 1 0 1

# The invitation after a call the other side's app could not take, no call.
export TELENOK_FEED_DEMO_INVITE=1
demo 17-call-invite-dark 0 "" 0
demo 18-call-invite-light 0 "" 0 "" light
unset TELENOK_FEED_DEMO_INVITE

# Settings -> Licenses: the list, and the texts of one library over it.
SCROLL_X=640
export TELENOK_FEED_DEMO_LICENSES=list
demo 30-licenses-dark 0 "" 0
demo 31-licenses-light 0 "" 0 "" light
demo 32-licenses-scrolled 0 "" 40
export TELENOK_FEED_DEMO_LICENSES=rock
demo 33-license-rock-dark 0 "" 0
demo 34-license-rock-light 0 "" 0 "" light
demo 35-license-rock-scrolled 0 "" 40
unset TELENOK_FEED_DEMO_LICENSES SCROLL_X

# The phone field in Russian: a number typed with the trunk «8», then one
# pasted over it. Nothing is submitted, no code is asked for.
#   20-phone-empty, 21-phone-typed-8, 22-phone-pasted-7-8
rm -rf "$WORKDIR"
WORKDIR=$(mktemp -d)
cp -a "$LANGDIR/." "$WORKDIR/"
"$BIN" -workdir "$WORKDIR" >"$LOG" 2>&1 &
PID=$!
sleep 25
WIN=$(xdotool search --onlyvisible --pid "$PID" 2>/dev/null | tail -1)
xdotool windowactivate --sync "$WIN" 2>/dev/null || xdotool windowfocus "$WIN"
xdotool key --window "$WIN" Return
sleep 8
click 408 498
sleep 4
shot 20-phone-empty
xdotool type --delay 150 89123456789
sleep 1
shot 21-phone-typed-8
printf '+7 8 (912) 345-67-80' | xclip -selection clipboard -loops 1 &
sleep 1
xdotool key ctrl+a
xdotool key ctrl+v
sleep 1
shot 22-phone-pasted-7-8
kill "$PID" 2>/dev/null
sleep 2
kill -9 "$PID" 2>/dev/null

# The workdirs and the app's output are not uploaded.
rm -rf "$WORKDIR" "$LANGDIR" "$LOG"
exit 0
