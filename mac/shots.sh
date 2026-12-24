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

"$app/Contents/MacOS/Telenok" -AppleLanguages '(ru)' -AppleLocale ru_RU > "$out/run.log" 2>&1 &
pid=$!
sleep 25; window "set frontmost to true"; sleep 2; shot 1-start
# «Продолжить на русском» at the window's bottom.
click bottom 23 12; shot 2-qr
# In Russian the link to the phone number stands lower than in English.
click middle 204 6; shot 3-phone
dark true; shot 4-phone-dark-menu; dark false
if kill -0 $pid 2>/dev/null; then echo "alive at the end"; else echo "exited"; tail -40 "$out/run.log"; fi
kill $pid 2>/dev/null
cp ~/Library/Logs/DiagnosticReports/Telenok* "$out/" 2>/dev/null
exit 0
