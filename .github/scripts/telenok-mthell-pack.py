#!/usr/bin/env python3
"""Builds mthell's engine for the desktop app, on our Mac only.

    telenok-mthell-pack.py <garvis checkout> <output directory>

Gives <output>/linux and <output>/windows with include/ and lib/, what
-D TELENOK_MTHELL_DIR takes. The engine's source is closed and the library is
not published: nothing here uploads it. Run it in Citrus's lane:
    citrus lane run heavy -- python3 -I .github/scripts/telenok-mthell-pack.py ...
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

TARGETS = {
    "linux": ("x86_64-unknown-linux-gnu", "libmtproto_engine_ffi.a", ""),
    "windows": ("x86_64-pc-windows-msvc", "mtproto_engine_ffi.lib", "-Ctarget-feature=+crt-static"),
}

def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def main():
    garvis, out = [pathlib.Path(a).resolve() for a in sys.argv[1:]]
    if run(["git", "-C", garvis, "status", "--porcelain"], capture_output=True).stdout:
        sys.exit("the garvis checkout has changes: the commit would not name what was built")
    commit = run(["git", "-C", garvis, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    # The workspace reads patched crates from vendor/, which git ignores.
    run(["sh", "scripts/vendor-patches.sh"], cwd=garvis)
    remap = " ".join(f"--remap-path-prefix={path}/=" for path in (pathlib.Path.home(), garvis))
    crate = garvis / "crates/telegram/mthell-engine-ffi"
    target_dir = pathlib.Path(json.loads(run(
        ["cargo", "metadata", "--no-deps", "--format-version", "1"],
        cwd=garvis, capture_output=True).stdout)["target_directory"])
    for name, (target, library, flags) in TARGETS.items():
        env = dict(os.environ, RUSTFLAGS=f"-Cpanic=abort {flags} {remap}",
                   CARGO_PROFILE_RELEASE_LTO="false", CARGO_PROFILE_RELEASE_DEBUG="0",
                   CARGO_PROFILE_RELEASE_STRIP="debuginfo")
        run(["cargo", "build", "--release", "--locked", "-p", "mthell-engine-ffi",
             "--features", "prefixed-symbols", "--target", target], cwd=garvis, env=env)
        root = out / name
        (root / "include").mkdir(parents=True, exist_ok=True)
        (root / "lib").mkdir(exist_ok=True)
        shutil.copy(crate / "include/mthell_engine.h", root / "include")
        built = root / "lib" / library
        shutil.copy(target_dir / target / "release" / library, built)
        (root / "garvis-commit").write_text(commit + "\n")
        print(name, commit, built.stat().st_size, "bytes", hashlib.sha256(built.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
