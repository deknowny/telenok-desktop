#!/bin/bash
# Unpacks mthell's prebuilt engine for a workflow (telenok-mthell-pack.py):
#   telenok-mthell-fetch.sh linux|windows <directory>
# Needs GH_TOKEN, GITHUB_REPOSITORY and TELENOK_MTHELL_KEY. Without the
# version file the app is built without the engine and nothing is unpacked.
set -euo pipefail
name="$1"
dir="$2"
version="$(cd "$(dirname "$0")/.." && pwd)/telenok-mthell.json"
if [ ! -f "$version" ]; then
  echo "no $version: building without mthell"
  exit 0
fi
[ -n "${TELENOK_MTHELL_KEY:-}" ] || { echo "TELENOK_MTHELL_KEY secret is not set"; exit 1; }
tag="$(jq -r .tag "$version")"
asset="$(jq -r ".targets.$name.asset" "$version")"
sha="$(jq -r ".targets.$name.sha256" "$version")"
work="$(mktemp -d)"
gh release download "$tag" -R "$GITHUB_REPOSITORY" -p "$asset" -D "$work"
openssl enc -d -aes-256-ctr -pbkdf2 -iter 200000 -pass env:TELENOK_MTHELL_KEY \
  -in "$work/$asset" -out "$work/engine.tar.gz"
echo "$sha  $work/engine.tar.gz" | sha256sum -c -
mkdir -p "$dir"
tar -xzf "$work/engine.tar.gz" -C "$dir"
echo "mthell $tag for $name"
