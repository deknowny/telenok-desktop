#!/bin/bash
# Screens before login: shots.sh <Telenok.app> <directory>. The whole desktop of an ordinary Mac in Russian: wallpaper,
# menu bar, Dock, the window at its own size. Nothing is typed and nobody signs in.
set -uo pipefail
app="$1"; out="$2"; mkdir -p "$out"
shot() { screencapture -x "$out/$1.png"; }
dark() { osascript -e "tell application \"System Events\" to tell appearance preferences to set dark mode to $1"; sleep 4; }
window() { osascript -e "tell application \"System Events\" to tell (first process whose unix id is $pid) to $1"; }
# A point on the window's middle line, <from> its middle or its bottom: the window's height differs between systems.
click() {
  local x y w h
  IFS=', ' read -r x y w h <<< "$(window 'get (position of window 1) & (size of window 1)')"
  case "$1" in middle) y=$((y + h / 2 + $2)) ;; bottom) y=$((y + h - $2)) ;; esac
  echo "window $w x $h, click $((x + w / 2)),$y"
  cliclick "c:$((x + w / 2)),$y"; sleep "$3"
}
command -v cliclick >/dev/null || brew install cliclick >/dev/null 2>&1
command -v displayplacer >/dev/null || brew install displayplacer >/dev/null 2>&1 \
  || brew install jakehilborn/jakehilborn/displayplacer >/dev/null 2>&1

displayplacer list > "$out/display.txt" 2>&1
id="$(sed -n 's/^Persistent screen id: //p' "$out/display.txt" | head -1)"
# As close to a MacBook's as the runner has.
for mode in "1512x982 scaling:on" "1440x900 scaling:on" "1440x900" "1600x900" "1680x1050" "1920x1080"; do
  if displayplacer "id:$id res:$mode" >> "$out/display.txt" 2>&1; then echo "display $mode"; break; fi
done
defaults write -g AppleLanguages -array ru
defaults write -g AppleLocale ru_RU
sudo systemsetup -settimezone Europe/Moscow >/dev/null 2>&1
ls -1 "/System/Library/Desktop Pictures" > "$out/wallpapers.txt"
for picture in "/System/Library/CoreServices/DefaultDesktop.heic" "/System/Library/Desktop Pictures/"*.heic \
               "/System/Library/Desktop Pictures/"*.madesktop; do
  [ -f "$picture" ] || continue
  # The picture as a plain image: the runner does not draw the moving and downloaded ones.
  sips -s format jpeg "$picture" --out "$HOME/wallpaper.jpg" >/dev/null 2>&1 || continue
  osascript -e "tell application \"System Events\" to tell every desktop to set picture to \"$HOME/wallpaper.jpg\""
  echo "wallpaper $picture"; break
done
# No system hint over the screen and no badge of the runner's own settings.
defaults write com.apple.WindowManager EnableStandardClickToShowDesktop -bool false
defaults write com.apple.systempreferences AttentionPrefBundleIDs 0
killall WindowManager Dock Finder SystemUIServer ControlCenter 2>/dev/null; sleep 8

swiftc -O -o "$RUNNER_TEMP/find-text" "$(dirname "$0")/stand/find-text.swift"
# One app's screens: the first one, the QR code and the number, each in a light and in a dark system.
screens() {
  local name="$1" bin="$2"
  "$bin" -AppleLanguages '(ru)' -AppleLocale ru_RU > "$out/$name.log" 2>&1 &
  pid=$!
  sleep 20; window "set frontmost to true"; sleep 2; shot "$name-1-first"
  # «Продолжить на русском» at the window's bottom, where the app offers it.
  for try in 1 2 3; do
    read -r x y <<< "$("$RUNNER_TEMP/find-text" "Продолжить на русском")"
    echo "russian offered ${x:-no} ${y:-}"; [ -n "${x:-}" ] || break
    window "set frontmost to true"; cliclick "m:$x,$y" w:300 "c:$x,$y"; sleep 8
  done
  shot "$name-2-qr-light"
  dark true; shot "$name-3-qr-dark"; dark false
  read -r x y <<< "$("$RUNNER_TEMP/find-text" "Вход по номеру телефона")"
  echo "phone link ${x:-not found} ${y:-}"; [ -n "${x:-}" ] && cliclick "c:$x,$y"; sleep 6; shot "$name-4-phone-light"
  dark true; shot "$name-5-phone-dark"; dark false
  if kill -0 $pid 2>/dev/null; then echo "$name alive at the end"; else echo "$name exited"; tail -40 "$out/$name.log"; fi
  kill $pid 2>/dev/null; sleep 3
}
# Another app alone: ONLY=<name>, for a version of Telegram's own.
if [ -n "${ONLY:-}" ]; then screens "$ONLY" "$app/Contents/MacOS/Telegram"; exit 0; fi
screens telenok "$app/Contents/MacOS/Telenok"
cp ~/Library/Logs/DiagnosticReports/Telenok* "$out/" 2>/dev/null
# The same app in Telegram's own blue.
[ -n "${BLUE:-}" ] && { export TELENOK_BLUE=1; screens telenok-blue "$app/Contents/MacOS/Telenok"; unset TELENOK_BLUE; }
# The same app with plates in place of the glass, for builds that know the switch.
[ -n "${PLATES:-}" ] && { export TELENOK_PLATES=1; screens telenok-plates "$app/Contents/MacOS/Telenok"; unset TELENOK_PLATES; }

# Telegram's own app on the same desktop, to lay our screens beside it. A failure here does not touch ours.
if [ -n "${NATIVE:-}" ] && curl -fsSL --max-time 180 https://telegram.org/dl/macos -o "$HOME/native.dmg"; then
  mount="$(hdiutil attach -nobrowse -readonly "$HOME/native.dmg" | sed -n 's|.*\(/Volumes/.*\)|\1|p' | head -1)"
  ditto "$mount/Telegram.app" /Applications/Telegram.app; hdiutil detach "$mount" >/dev/null
  echo "native $(defaults read /Applications/Telegram.app/Contents/Info CFBundleShortVersionString)"
  screens native /Applications/Telegram.app/Contents/MacOS/Telegram
fi
# Telegram Desktop for the Mac is another program with a look of its own; its first screen leads on by Return.
if [ -n "${NATIVE:-}" ] && curl -fsSL --max-time 180 https://telegram.org/dl/desktop/mac -o "$HOME/desktop.dmg"; then
  mount="$(hdiutil attach -nobrowse -readonly "$HOME/desktop.dmg" | sed -n 's|.*\(/Volumes/.*\)|\1|p' | head -1)"
  mkdir -p "$HOME/desktop"; ditto "$mount/Telegram.app" "$HOME/desktop/Telegram.app"; hdiutil detach "$mount" >/dev/null
  echo "desktop $(defaults read "$HOME/desktop/Telegram.app/Contents/Info" CFBundleShortVersionString)"
  "$HOME/desktop/Telegram.app/Contents/MacOS/Telegram" -AppleLanguages '(ru)' -AppleLocale ru_RU > "$out/desktop.log" 2>&1 &
  pid=$!
  sleep 15; window "set frontmost to true"; sleep 2; shot desktop-1-first
  osascript -e 'tell application "System Events" to key code 36'; sleep 8; shot desktop-2-qr-light
  dark true; shot desktop-3-qr-dark; dark false
  kill $pid 2>/dev/null
fi
exit 0
