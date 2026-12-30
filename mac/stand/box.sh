#!/usr/bin/env bash
# box.sh <app>: sign.sh, and the app itself in a sandbox too, with the rights of upstream's Telegram-Sandbox.entitlements
# that an ad-hoc signature may carry.
set -euo pipefail
bash "$(dirname "$0")/sign.sh" "$1"
rights="$(mktemp)"
trap 'rm -f "$rights"' EXIT
cat > "$rights" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>com.apple.security.app-sandbox</key><true/>
<key>com.apple.security.application-groups</key><array>
<string>TQ9W23PU82.me.telenok.app</string><string>TQ9W23PU82.me.telenok.app.TelegramShare</string></array>
<key>com.apple.security.device.audio-input</key><true/>
<key>com.apple.security.device.camera</key><true/>
<key>com.apple.security.files.downloads.read-write</key><true/>
<key>com.apple.security.files.user-selected.read-write</key><true/>
<key>com.apple.security.network.client</key><true/>
<key>com.apple.security.network.server</key><true/>
<key>com.apple.security.personal-information.location</key><true/>
</dict></plist>
P
codesign --force --sign - --entitlements "$rights" "$1"
codesign --verify --deep --strict "$1"
echo "the app is in a sandbox"
