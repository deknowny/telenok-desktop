# An ordinary Mac's desktop in Russian: source desktop.sh <directory>.
out="$1"; mkdir -p "$out"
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

# The stand has Telegram's addresses to itself: the engine must not go round them to the real one.
if [ "$out" != first ]; then
  export TELENOK_ROUTES=telegram; launchctl setenv TELENOK_ROUTES telegram
fi
