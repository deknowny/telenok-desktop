#!/usr/bin/env bash
# Puts a finished build into a private repository, TELENOK_BUILDS_REPO:
#
#   build-store.sh mac <directory>, or --check: only whether the repository answers
#
# as a branch of its own, builds/<platform>-<run id>-<attempt>. GitHub takes files up to 100 MB,
# so larger ones go in parts (cat <file>.part-* > <file>). TELENOK_MTHELL_SSH_KEY
# is the deploy key that writes there; the engine's own commit is pinned by hash.
set -euo pipefail
[ -n "${TELENOK_MTHELL_SSH_KEY:-}" ] || { echo "TELENOK_MTHELL_BUILDS_KEY secret is not set"; exit 1; }
# The key lives in a directory of its own and goes away with the script.
keys="$(mktemp -d)"
trap 'rm -rf "$keys"' EXIT
(umask 077; printf '%s\n' "$TELENOK_MTHELL_SSH_KEY" > "$keys/id")
echo "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl" > "$keys/known_hosts"
export GIT_SSH_COMMAND="ssh -i $keys/id -o IdentitiesOnly=yes -o UserKnownHostsFile=$keys/known_hosts -o StrictHostKeyChecking=yes"
place="git@github.com:${TELENOK_BUILDS_REPO:?}.git"
if [ "$1" = --check ]; then
    git ls-remote --heads "$place" "builds/mac-*" | wc -l
    exit "${PIPESTATUS[0]}"
fi
branch="builds/$1-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
cp -R "$2" "$keys/build"
cd "$keys/build"
find . -type f -size +90M | while read -r file; do
    split -b 90m "$file" "$file.part-"
    rm "$file"
done
git init -q -b "$branch" .
git config core.autocrlf false
git add -A
git -c user.name=telenok-ci -c user.email=ci@telenok.invalid commit -q -m "$1 ${GITHUB_SHA}"
git push -q "$place" "HEAD:refs/heads/$branch"
echo "stored as $branch"
