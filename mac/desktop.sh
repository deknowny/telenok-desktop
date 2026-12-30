# An ordinary Mac's desktop in Russian: source desktop.sh <directory>.
out="$1"; mkdir -p "$out"
command -v cliclick >/dev/null || brew install cliclick >/dev/null 2>&1
command -v displayplacer >/dev/null || brew install displayplacer >/dev/null 2>&1 \
  || brew install jakehilborn/jakehilborn/displayplacer >/dev/null 2>&1

if [ -n "${STORE_SCREEN:-}" ]; then
  clang -fobjc-arc -framework Cocoa -o "$RUNNER_TEMP/screen" mac/looks/screen.m || exit 1
  nohup "$RUNNER_TEMP/screen" $STORE_SCREEN > "$out/screen.txt" 2>&1 &
  for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 2; ! grep -q '^ready' "$out/screen.txt" || break; done
  tail -3 "$out/screen.txt"; grep -q '^ready' "$out/screen.txt" || exit 1
fi
displayplacer list > "$out/display.txt" 2>&1
id="$(sed -n 's/^Persistent screen id: //p' "$out/display.txt" | head -1)"
# As close to a MacBook's as the runner has.
[ -n "${STORE_SCREEN:-}" ] || for mode in "1512x982 scaling:on" "1440x900 scaling:on" "1440x900" "1600x900" "1680x1050" "1920x1080"; do
  if displayplacer "id:$id res:$mode" >> "$out/display.txt" 2>&1; then echo "display $mode"; break; fi
done
defaults write -g AppleLanguages -array ru
defaults write -g AppleLocale ru_RU
zone=Europe/Moscow
# The App Store's pictures are of an ordinary afternoon, whenever they are taken: about three o'clock, and the chats go back an hour or two.
[ -z "${STORE_SCREEN:-}" ] || case "$(date -u +%H)" in
  0[0-1]) zone=Pacific/Honolulu ;; 0[2-3]) zone=Asia/Vladivostok ;; 0[4-6]) zone=Asia/Tokyo ;; 0[7-9]) zone=Asia/Yekaterinburg ;;
  1[0-2]) zone=Europe/Moscow ;; 1[3-5]) zone=Europe/London ;; 1[6-8]) zone=America/Sao_Paulo ;; 19|2[0-1]) zone=America/New_York ;; *) zone=America/Los_Angeles ;;
esac
sudo systemsetup -settimezone "$zone" >/dev/null 2>&1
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
if [ -n "${STORE_SCREEN:-}" ]; then  # The runner's System Settings has a badge that cannot be answered.
  defaults export com.apple.dock "$RUNNER_TEMP/dock.plist"
  python3 - "$RUNNER_TEMP/dock.plist" <<'P'
import plistlib, sys
with open(sys.argv[1], "rb") as f: dock = plistlib.load(f)
dock["persistent-apps"] = [one for one in dock.get("persistent-apps", []) if "systempreferences" not in str(one).lower() and "System%20Settings" not in str(one)]
with open(sys.argv[1], "wb") as f: plistlib.dump(dock, f)
P
  defaults import com.apple.dock "$RUNNER_TEMP/dock.plist"
  defaults write com.apple.dock autohide -bool true
fi
killall WindowManager Dock Finder SystemUIServer ControlCenter 2>/dev/null; sleep 8

# The stand has Telegram's addresses to itself: the engine must not go round them to the real one.
if [ "$out" != first ]; then
  export TELENOK_ROUTES=telegram; launchctl setenv TELENOK_ROUTES telegram
fi
