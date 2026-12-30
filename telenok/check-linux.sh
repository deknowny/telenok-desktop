#!/bin/bash
# Checks that Telenok's own sources compile, without building the whole app: the same centos_env
# libraries image and toolchain as telenok/build-linux.sh, then cmake configure and only the
# ninja targets that matter (the object files under Telegram/SourceFiles/telenok/ and the
# test_telenok_feed test, which is also run). For a build host without room for the full app
# tree (~7.6 GB): the libraries image is ~10 GB, this tree is ~1-2 GB.
#
# No keys: configured with TDESKTOP_API_TEST, nothing is published.
# The daemon and builder have their own names, so a check never touches a running
# telenok/build-linux.sh. TELENOK_CHECK_OBJECTS (a grep -E pattern over object targets,
# default SourceFiles/telenok/) picks more objects, e.g. a touched tdesktop file.
#
# Output: result-check/check.log, result-check/test_telenok_feed.log.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$PWD
TMP=${TELENOK_BUILD_TMP:-$ROOT/build-tmp}
RESULT=$ROOT/result-check
JOBS=${TELENOK_JOBS:-4}
CPUSET=${TELENOK_CPUSET:-8-11}
MIN_FREE_GB=${TELENOK_MIN_FREE_GB:-25}
OBJECTS=${TELENOK_CHECK_OBJECTS:-SourceFiles/telenok/}
DAEMON=telenok-check-buildkitd
BUILDER=telenok-check
BUILDKIT_IMAGE=${TELENOK_BUILDKIT_IMAGE:-moby/buildkit:buildx-stable-1}

stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

mkdir -p "$TMP/buildkit" "$TMP/buildkit-run" "$RESULT"
free_gb=$(df -BG --output=avail "$TMP" | tail -1 | tr -dc 0-9)
if [ "$free_gb" -lt "$MIN_FREE_GB" ]; then
    echo "only ${free_gb}G free, need at least ${MIN_FREE_GB}G to start" >&2
    exit 1
fi

echo "[$(stamp)] rendering the Dockerfile (jobs $JOBS)"
export DEBUG=${TELENOK_LIBS_DEBUG:-} LTO=${TELENOK_LIBS_LTO:-} JOBS
if python3 -c 'import jinja2' 2>/dev/null; then
    python3 Telegram/build/docker/centos_env/gen_dockerfile.py > "$TMP/Dockerfile.libs"
else
    docker run --rm -e DEBUG -e LTO -e JOBS \
        -v "$ROOT/Telegram/build/docker/centos_env:/src:ro" \
        python:3.13-alpine \
        sh -c 'pip install -q --root-user-action=ignore "Jinja2>=3.1.6,<4" >/dev/null && python /src/gen_dockerfile.py' \
        > "$TMP/Dockerfile.libs"
fi
grep -qx 'FROM builder' "$TMP/Dockerfile.libs"
sed 's/^FROM builder$/FROM builder AS libs/' "$TMP/Dockerfile.libs" > "$TMP/Dockerfile"
cat >> "$TMP/Dockerfile" <<EOF

FROM libs AS check
USER root
ENV CMAKE_BUILD_PARALLEL_LEVEL=$JOBS
COPY --link . /usr/src/tdesktop
RUN --mount=type=cache,id=telenok-check-out,target=/usr/src/tdesktop/out <<'RUNEOF'
mkdir -p /result
cd /usr/src/tdesktop
status=0
{
    if [ ! -f out/build.ninja ] && [ ! -f out/CMakeCache.txt ]; then
        (cd Telegram && ./configure.sh -D TDESKTOP_API_TEST=ON -D DESKTOP_APP_DISABLE_AUTOUPDATE=ON)
    else
        cmake out
    fi
    objects=\$(cd out && ninja -t targets all | grep -oE '^[^:]+\.o' | grep -E "$OBJECTS" | sort -u)
    echo "objects:"
    echo "\$objects"
    (cd out && ninja -k 0 \$objects) || status=1
    cmake --build out --config Release --target test_telenok_feed || status=1
} > /result/check.log 2>&1
test_bin=\$(find out -type f -name test_telenok_feed -perm -u+x | head -1)
if [ -n "\$test_bin" ]; then
    "\$test_bin" > /result/test_telenok_feed.log 2>&1 || status=1
else
    echo "test_telenok_feed was not built" > /result/test_telenok_feed.log
fi
echo "status=\$status" >> /result/check.log
echo "out_tree_bytes=\$(du -sb out | cut -f1)" >> /result/check.log
RUNEOF

FROM scratch AS export
COPY --from=check /result/ /
EOF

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

# TELENOK_CHECK_TARGET=libs builds only the libraries image (the long first step).
target=${TELENOK_CHECK_TARGET:-export}
echo "[$(stamp)] building $target"
start=$(date +%s)
rm -rf "$TMP/check-export"
if [ "$target" = export ]; then
    docker buildx build --builder "$BUILDER" --progress=plain \
        --target export --output type=local,dest="$TMP/check-export" \
        -f "$TMP/Dockerfile" "$ROOT"
    cp "$TMP/check-export/"*.log "$RESULT/"
else
    docker buildx build --builder "$BUILDER" --progress=plain \
        --target "$target" -f "$TMP/Dockerfile" "$ROOT"
fi
echo "[$(stamp)] done in $(( $(date +%s) - start ))s"
if [ "$target" = export ]; then
    tail -n 3 "$RESULT/check.log"
    tail -n 5 "$RESULT/test_telenok_feed.log"
fi
if [ -z "${TELENOK_KEEP_DAEMON:-}" ]; then
    docker stop "$DAEMON" >/dev/null || true
fi
