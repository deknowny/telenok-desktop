#!/usr/bin/env bash
# fresh-keychain.sh <name>: an empty default keychain, for the CI machine only. An ad-hoc signature is another one after every
# re-signing, so a copy of the app may not read the item of the copy before it, and macOS asks for a password over the window.
set -euo pipefail
[ "${CI:-}" = true ] || { echo "only on the CI machine"; exit 1; }
place="$HOME/Library/Keychains/$1.keychain-db"
security create-keychain -p "" "$place"
security set-keychain-settings "$place"
security unlock-keychain -p "" "$place"
security list-keychains -d user -s "$place"
security default-keychain -d user -s "$place"
# The data belongs to the key of the keychain before: without that key the app says so and shows no sign-in page.
for one in "$HOME/Library/Group Containers/TQ9W23PU82.me.telenok.app" "$HOME/Library/Containers/me.telenok.app"; do
  [ ! -d "$one" ] || mv "$one" "$RUNNER_TEMP/before-$1-$(basename "$one")" || echo "stays: $one"
done
echo "keychain $1"
