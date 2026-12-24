#!/usr/bin/env bash
# sign.sh <app>: an ad-hoc signature that keeps the services inside working. Each of Telegram's
# services (animations, pictures, documents) refuses to work outside a sandbox, and a plain
# `codesign --deep` takes that right away: the tabs of the list then stay without icons.
set -euo pipefail
rights="$(mktemp)"
trap 'rm -f "$rights"' EXIT
cat > "$rights" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>com.apple.security.app-sandbox</key><true/></dict></plist>
P
codesign --force --deep --sign - "$1"
count=0
for service in "$1"/Contents/XPCServices/*.xpc; do
  [ -d "$service" ] || continue
  codesign --force --sign - --entitlements "$rights" "$service"
  count=$((count + 1))
done
codesign --force --sign - "$1"
codesign --verify --deep --strict "$1"
echo "signed, services in a sandbox: $count"
