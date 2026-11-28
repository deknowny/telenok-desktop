#!/bin/bash
# Builds Telenok for Linux the official tdesktop way: in the centos_env docker image
# (old glibc, static Qt and libraries), output in out/Release/Telenok.
#
# Keys: telenok/secrets/api.env (gitignored, mode 600, made by telenok/make-api-env.py),
# or TELENOK_API_ENV=/path/to/api.env. They reach the container through --env-file only,
# never through the command line.
#
# Needs ~60+ GB free for docker (the image builds Qt, WebRTC, FFmpeg... — hours the first time).
# Stats (time, size, sha256) go to out/telenok-build-stats.txt for comparing engines later.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$PWD
KEYS=${TELENOK_API_ENV:-$ROOT/telenok/secrets/api.env}
IMAGE=${TELENOK_IMAGE:-tdesktop:centos_env}
STATS=$ROOT/out/telenok-build-stats.txt

if [ ! -f "$KEYS" ]; then
    echo "no keys file: $KEYS (see telenok/make-api-env.py)" >&2
    exit 1
fi
if [ "$(stat -c %a "$KEYS" 2>/dev/null || stat -f %Lp "$KEYS")" != "600" ]; then
    echo "keys file must be mode 600: $KEYS" >&2
    exit 1
fi

mkdir -p "$ROOT/out"
stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "[$(stamp)] building image $IMAGE"
    image_start=$(date +%s)
    (
        cd Telegram/build/docker/centos_env
        poetry install
        poetry run gen_dockerfile | DOCKER_BUILDKIT=1 docker build -t "$IMAGE" -
    )
    echo "image_build_seconds=$(( $(date +%s) - image_start ))" >> "$STATS"
fi

echo "[$(stamp)] building Telenok"
start=$(date +%s)
docker run --rm \
    -u "$(id -u)" \
    -v "$ROOT:/usr/src/tdesktop" \
    --env-file "$KEYS" \
    -e CONFIG="${CONFIG:-Release}" \
    "$IMAGE" \
    bash -c 'exec /usr/src/tdesktop/Telegram/build/docker/centos_env/build.sh \
        -D TDESKTOP_API_ID="$TELENOK_API_ID" \
        -D TDESKTOP_API_HASH="$TELENOK_API_HASH" \
        -D DESKTOP_APP_DISABLE_AUTOUPDATE=ON'
seconds=$(( $(date +%s) - start ))

BIN=$ROOT/out/${CONFIG:-Release}/Telenok
{
    echo "date=$(stamp)"
    echo "commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "engine=tdesktop-mtproto"
    echo "app_build_seconds=$seconds"
    echo "binary=$BIN"
    echo "binary_bytes=$(stat -c %s "$BIN" 2>/dev/null || stat -f %z "$BIN")"
    echo "sha256=$(sha256sum "$BIN" 2>/dev/null | cut -d' ' -f1)"
} >> "$STATS"
echo "[$(stamp)] done in ${seconds}s: $BIN"
tail -n 7 "$STATS"
