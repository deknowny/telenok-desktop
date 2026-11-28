#!/bin/bash
# Builds Telenok for Linux the official tdesktop way: in the centos_env docker image
# (old glibc, static Qt and libraries).
#
# Keys: telenok/secrets/api.env (gitignored, mode 600, made by telenok/make-api-env.py),
# or TELENOK_API_ENV=/path/to/api.env. They reach the container through --env-file only,
# never through the command line.
#
# Disk: everything temporary goes to $TELENOK_BUILD_TMP (default build-tmp/: the rendered
# Dockerfile, the app's cmake/ninja tree), so `rm -rf build-tmp` cleans up.
# The image (tdesktop:centos_env) and result/ stay. The libraries are built like upstream's
# GitHub CI (DEBUG= LTO=: no debug info, no fat LTO objects), which roughly halves the image;
# set TELENOK_LIBS_DEBUG=1 / TELENOK_LIBS_LTO=1 for upstream's local defaults.
#
# Output: result/Telenok and result/telenok-build-stats.txt (time, size, sha256), to compare
# engines later (tdesktop's MTProto vs mthell).
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$PWD
KEYS=${TELENOK_API_ENV:-$ROOT/telenok/secrets/api.env}
IMAGE=${TELENOK_IMAGE:-tdesktop:centos_env}
TMP=${TELENOK_BUILD_TMP:-$ROOT/build-tmp}
RESULT=$ROOT/result
STATS=$RESULT/telenok-build-stats.txt
CONFIG=${CONFIG:-Release}

if [ ! -f "$KEYS" ]; then
    echo "no keys file: $KEYS (see telenok/make-api-env.py)" >&2
    exit 1
fi
if [ "$(stat -c %a "$KEYS" 2>/dev/null || stat -f %Lp "$KEYS")" != "600" ]; then
    echo "keys file must be mode 600: $KEYS" >&2
    exit 1
fi

mkdir -p "$TMP/out" "$RESULT"
stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "[$(stamp)] rendering the Dockerfile"
    export DEBUG=${TELENOK_LIBS_DEBUG:-} LTO=${TELENOK_LIBS_LTO:-} JOBS=${TELENOK_JOBS:-}
    if python3 -c 'import jinja2' 2>/dev/null; then
        python3 Telegram/build/docker/centos_env/gen_dockerfile.py > "$TMP/Dockerfile"
    else
        # No jinja2/pip/venv on the host: render in a throwaway python container.
        docker run --rm -e DEBUG -e LTO -e JOBS \
            -v "$ROOT/Telegram/build/docker/centos_env:/src:ro" \
            python:3.13-alpine \
            sh -c 'pip install -q --root-user-action=ignore "Jinja2>=3.1.6,<4" >/dev/null && python /src/gen_dockerfile.py' \
            > "$TMP/Dockerfile"
    fi
    test -s "$TMP/Dockerfile"

    echo "[$(stamp)] building image $IMAGE"
    image_start=$(date +%s)
    DOCKER_BUILDKIT=1 docker build --rm --progress=plain -t "$IMAGE" - < "$TMP/Dockerfile"
    {
        echo "image=$IMAGE"
        echo "image_build_seconds=$(( $(date +%s) - image_start ))"
        echo "image_libs_debug=${TELENOK_LIBS_DEBUG:-0} image_libs_lto=${TELENOK_LIBS_LTO:-0}"
    } >> "$STATS"
fi

echo "[$(stamp)] building Telenok"
start=$(date +%s)
docker run --rm \
    -u "$(id -u)" \
    -v "$ROOT:/usr/src/tdesktop" \
    -v "$TMP/out:/usr/src/tdesktop/out" \
    --env-file "$KEYS" \
    -e CONFIG="$CONFIG" \
    "$IMAGE" \
    bash -c 'exec /usr/src/tdesktop/Telegram/build/docker/centos_env/build.sh \
        -D TDESKTOP_API_ID="$TELENOK_API_ID" \
        -D TDESKTOP_API_HASH="$TELENOK_API_HASH" \
        -D DESKTOP_APP_DISABLE_AUTOUPDATE=ON'
seconds=$(( $(date +%s) - start ))

cp "$TMP/out/$CONFIG/Telenok" "$RESULT/Telenok"
BIN=$RESULT/Telenok
{
    echo "date=$(stamp)"
    echo "commit=$(git -c safe.directory="$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "engine=tdesktop-mtproto"
    echo "config=$CONFIG"
    echo "app_build_seconds=$seconds"
    echo "binary=$BIN"
    echo "binary_bytes=$(stat -c %s "$BIN" 2>/dev/null || stat -f %z "$BIN")"
    echo "sha256=$(sha256sum "$BIN" 2>/dev/null | cut -d' ' -f1)"
    echo "out_tree_bytes=$(du -sb "$TMP/out" 2>/dev/null | cut -f1)"
} >> "$STATS"
echo "[$(stamp)] done in ${seconds}s: $BIN"
tail -n 9 "$STATS"
