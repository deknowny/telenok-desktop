#!/usr/bin/env bash
# Takes mthell's prebuilt engine from a private repository, TELENOK_ENGINE_REPO:
#
#   telenok-mthell-fetch.sh <linux|windows> <directory>
#
# .github/telenok-mthell.json names its commit and the library's sha256; without
# that file the app is built without mthell. TELENOK_MTHELL_SSH_KEY is a deploy
# key that only reads that repository. An app with the engine inside is not
# published: only TELENOK_PUBLIC=1, set here without it, lets the artifact out.
set -euo pipefail
name="$1"
dir="$2"
# Git Bash's tar does not take D:\...
if command -v cygpath >/dev/null; then dir="$(cygpath -u "$dir")"; fi
pin=.github/telenok-mthell.json
if [ ! -f "$pin" ]; then
    echo "TELENOK_PUBLIC=1" >> "$GITHUB_ENV"
    echo "no $pin: building without mthell"
    exit 0
fi
[ -n "${TELENOK_MTHELL_SSH_KEY:-}" ] || { echo "TELENOK_MTHELL_READ_KEY secret is not set"; exit 1; }
commit="$(jq -er .commit "$pin")"
sum="$(jq -er --arg name "$name" '.[$name]' "$pin")"
# The key lives in a directory of its own and goes away with the script.
keys="$(mktemp -d)"
trap 'rm -rf "$keys"' EXIT
(umask 077; printf '%s\n' "$TELENOK_MTHELL_SSH_KEY" > "$keys/id")
echo "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl" > "$keys/known_hosts"
export GIT_SSH_COMMAND="ssh -i $keys/id -o IdentitiesOnly=yes -o UserKnownHostsFile=$keys/known_hosts -o StrictHostKeyChecking=yes"
git init -q "$dir.git"
git -C "$dir.git" fetch -q --depth 1 "git@github.com:${TELENOK_ENGINE_REPO:?}.git" "$commit"
mkdir -p "$dir"
git -C "$dir.git" archive "$commit" "$name" | tar -x -C "$dir" --strip-components=1
rm -rf "$dir.git"
cd "$dir"
echo "$sum *$(ls lib/*)" | sha256sum -c --quiet -
echo "mthell $(cat garvis-commit)"
