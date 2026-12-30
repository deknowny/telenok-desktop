#!/bin/bash
# Builds Telenok for Linux the official tdesktop way: the centos_env Dockerfile (old glibc,
# static Qt and libraries) plus one stage that builds the app, on a build host shared with
# other work.
#
# Sharing the host: the build runs in its own BuildKit daemon started with `docker run`
# (not the host's shared builder), so it can be limited:
#   --cpuset-cpus (4 cores: `nproc` in every stage says 4, so make -j$(nproc), ninja, meson
#   use 4 jobs), --cpus=4, --cpu-shares=128, `nice -n 19`, and one build step at a time
#   (max-parallelism = 1). CMAKE_BUILD_PARALLEL_LEVEL and cargo jobs are 4 too.
#   TELENOK_CPUSET (default 8-11) and TELENOK_JOBS (default 4) change them.
#
# Keys: telenok/secrets/api.env (gitignored, mode 600, made by telenok/make-api-env.py),
# or TELENOK_API_ENV=/path. They reach the build as a BuildKit secret mount only: not on a
# command line, not in an image layer, not in the build context (.dockerignore).
#
# Disk: everything goes to $TELENOK_BUILD_TMP (default build-tmp/): the rendered Dockerfile,
# the daemon's state (all library layers: this is the reusable "image"; the next build only
# rebuilds the app) and the app's cmake/ninja tree (a cache mount). `rm -rf build-tmp`
# removes all of it. The libraries are built like upstream's GitHub CI (DEBUG= LTO=: no debug
# info, no fat LTO objects). TELENOK_MIN_FREE_GB (default 25) is checked before starting.
#
# Output: result/Telenok and result/telenok-build-stats.txt (time, size, sha256), to compare
# engines later (tdesktop's MTProto vs mthell).
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$PWD
KEYS=${TELENOK_API_ENV:-$ROOT/telenok/secrets/api.env}
TMP=${TELENOK_BUILD_TMP:-$ROOT/build-tmp}
RESULT=$ROOT/result
STATS=$RESULT/telenok-build-stats.txt
CONFIG=${CONFIG:-Release}
JOBS=${TELENOK_JOBS:-4}
CPUSET=${TELENOK_CPUSET:-8-11}
MIN_FREE_GB=${TELENOK_MIN_FREE_GB:-25}
DAEMON=telenok-buildkitd
BUILDER=telenok-tdesktop
BUILDKIT_IMAGE=${TELENOK_BUILDKIT_IMAGE:-moby/buildkit:buildx-stable-1}

stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

if [ ! -f "$KEYS" ]; then
    echo "no keys file: $KEYS (see telenok/make-api-env.py)" >&2
    exit 1
fi
if [ "$(stat -c %a "$KEYS" 2>/dev/null || stat -f %Lp "$KEYS")" != "600" ]; then
    echo "keys file must be mode 600: $KEYS" >&2
    exit 1
fi
mkdir -p "$TMP/buildkit" "$TMP/buildkit-run" "$RESULT"
free_gb=$(df -BG --output=avail "$TMP" | tail -1 | tr -dc 0-9)
if [ "$free_gb" -lt "$MIN_FREE_GB" ]; then
    echo "only ${free_gb}G free, need at least ${MIN_FREE_GB}G to start" >&2
    exit 1
fi

# 1. The Dockerfile: upstream's libraries image + the app stage.
echo "[$(stamp)] rendering the Dockerfile (jobs $JOBS)"
export DEBUG=${TELENOK_LIBS_DEBUG:-} LTO=${TELENOK_LIBS_LTO:-} JOBS
if python3 -c 'import jinja2' 2>/dev/null; then
    python3 Telegram/build/docker/centos_env/gen_dockerfile.py > "$TMP/Dockerfile.libs"
else
    # No jinja2/pip/venv on the host: render in a throwaway python container.
    docker run --rm -e DEBUG -e LTO -e JOBS \
        -v "$ROOT/Telegram/build/docker/centos_env:/src:ro" \
        python:3.13-alpine \
        sh -c 'pip install -q --root-user-action=ignore "Jinja2>=3.1.6,<4" >/dev/null && python /src/gen_dockerfile.py' \
        > "$TMP/Dockerfile.libs"
fi
grep -qx 'FROM builder' "$TMP/Dockerfile.libs"
sed 's/^FROM builder$/FROM builder AS libs/' "$TMP/Dockerfile.libs" > "$TMP/Dockerfile"
cat >> "$TMP/Dockerfile" <<EOF

FROM libs AS app
USER root
ENV CMAKE_BUILD_PARALLEL_LEVEL=$JOBS
COPY --link . /usr/src/tdesktop
RUN --mount=type=secret,id=api,target=/run/secrets/api.env \\
    --mount=type=cache,id=telenok-out,target=/usr/src/tdesktop/out <<'RUNEOF'
set -a; . /run/secrets/api.env; set +a
cd /usr/src/tdesktop
start=\$(date +%s)
Telegram/build/docker/centos_env/build.sh \\
    -D TDESKTOP_API_ID="\$TELENOK_API_ID" \\
    -D TDESKTOP_API_HASH="\$TELENOK_API_HASH" \\
    -D DESKTOP_APP_DISABLE_AUTOUPDATE=ON
mkdir -p /result
cp out/$CONFIG/Telenok /result/Telenok
echo "app_build_seconds=\$(( \$(date +%s) - start ))" > /result/app-build.txt
echo "out_tree_bytes=\$(du -sb out | cut -f1)" >> /result/app-build.txt
RUNEOF

FROM scratch AS export
COPY --from=app /result/ /
EOF

# 2. Our own BuildKit daemon, limited.
cat > "$TMP/buildkitd.toml" <<EOF
[worker.oci]
  max-parallelism = 1
  gc = false
[worker.containerd]
  enabled = false
EOF
if ! docker inspect -f '{{.State.Running}}' "$DAEMON" 2>/dev/null | grep -q true; then
    docker rm -f "$DAEMON" >/dev/null 2>&1 || true
    echo "[$(stamp)] starting $DAEMON (cpuset $CPUSET, cpus 4, cpu-shares 128, nice 19)"
    docker run -d --rm --name "$DAEMON" --privileged \
        --cpuset-cpus="$CPUSET" --cpus=4 --cpu-shares=128 \
        -v "$TMP/buildkit:/var/lib/buildkit" \
        -v "$TMP/buildkit-run:/run/buildkit" \
        -v "$TMP/buildkitd.toml:/etc/buildkit/buildkitd.toml:ro" \
        --entrypoint nice "$BUILDKIT_IMAGE" -n 19 \
        buildkitd --config /etc/buildkit/buildkitd.toml --addr unix:///run/buildkit/buildkitd.sock >/dev/null
    for _ in $(seq 30); do
        [ -S "$TMP/buildkit-run/buildkitd.sock" ] && break
        sleep 1
    done
fi
if ! docker buildx inspect "$BUILDER" >/dev/null 2>&1; then
    docker buildx create --name "$BUILDER" --driver remote "unix://$TMP/buildkit-run/buildkitd.sock" >/dev/null
fi

# 3. Build: libraries (cached in the daemon's state after the first time), then the app.
echo "[$(stamp)] building"
start=$(date +%s)
rm -rf "$TMP/export"
docker buildx build --builder "$BUILDER" --progress=plain \
    --secret id=api,src="$KEYS" \
    --target export --output type=local,dest="$TMP/export" \
    -f "$TMP/Dockerfile" "$ROOT"
seconds=$(( $(date +%s) - start ))

cp "$TMP/export/Telenok" "$RESULT/Telenok"
BIN=$RESULT/Telenok
{
    echo "date=$(stamp)"
    echo "commit=$(git -c safe.directory="$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "engine=tdesktop-mtproto"
    echo "config=$CONFIG jobs=$JOBS cpuset=$CPUSET libs_debug=${TELENOK_LIBS_DEBUG:-0} libs_lto=${TELENOK_LIBS_LTO:-0}"
    echo "total_build_seconds=$seconds"
    cat "$TMP/export/app-build.txt"
    echo "binary=$BIN"
    echo "binary_bytes=$(stat -c %s "$BIN" 2>/dev/null || stat -f %z "$BIN")"
    echo "sha256=$(sha256sum "$BIN" 2>/dev/null | cut -d' ' -f1)"
    echo "build_tmp_bytes=$(du -sb "$TMP" 2>/dev/null | cut -f1)"
} >> "$STATS"
echo "[$(stamp)] done in ${seconds}s: $BIN"
tail -n 11 "$STATS"
if [ -z "${TELENOK_KEEP_DAEMON:-}" ]; then
    docker stop "$DAEMON" >/dev/null || true
fi
