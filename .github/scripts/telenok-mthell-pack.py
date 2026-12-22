#!/usr/bin/env python3
"""Builds mthell's engine for the desktop app and publishes it for CI.

    telenok-mthell-pack.py <garvis checkout> <output directory> [--publish]

The engine's source is closed, so the workflows of this public repository get
a prebuilt static library: an archive encrypted with the key of the secret
TELENOK_MTHELL_KEY, an asset of the prerelease mthell-<commit>. The version
in use is .github/telenok-mthell.json, which this script writes.

The build is pure Rust, both targets build on a Mac. Run it in Citrus's lane:
    citrus lane run heavy -- python3 -I .github/scripts/telenok-mthell-pack.py ...
The key is read from the file named by TELENOK_MTHELL_KEY_FILE.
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
REPO = "deknowny/telenok-desktop"


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def main():
    publish = "--publish" in sys.argv
    garvis, out = [pathlib.Path(a).resolve() for a in sys.argv[1:] if a != "--publish"]
    fork = pathlib.Path(__file__).resolve().parents[2]
    key = pathlib.Path(os.environ["TELENOK_MTHELL_KEY_FILE"]).resolve(strict=True)
    if run(["git", "-C", garvis, "status", "--porcelain"], capture_output=True).stdout:
        sys.exit("the garvis checkout has changes: the version would not name what was built")
    commit = run(["git", "-C", garvis, "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True).stdout.strip()
    home = pathlib.Path.home()
    remap = " ".join(f"--remap-path-prefix={path}/=" for path in (home, garvis))
    crate = garvis / "crates/telegram/mthell-engine-ffi"
    tag = f"mthell-{commit}"
    assets, archives = {}, []
    for name, (target, library, flags) in TARGETS.items():
        env = dict(os.environ, RUSTFLAGS=f"-Cpanic=abort {flags} {remap}".strip(),
                   CARGO_PROFILE_RELEASE_LTO="false", CARGO_PROFILE_RELEASE_DEBUG="0",
                   CARGO_PROFILE_RELEASE_STRIP="debuginfo")
        run(["cargo", "build", "--release", "--locked", "-p", "mthell-engine-ffi",
             "--features", "prefixed-symbols", "--target", target], cwd=garvis, env=env)
        target_dir = pathlib.Path(json.loads(run(
            ["cargo", "metadata", "--no-deps", "--format-version", "1"],
            cwd=garvis, capture_output=True).stdout)["target_directory"])
        root = out / name
        (root / "include").mkdir(parents=True, exist_ok=True)
        (root / "lib").mkdir(exist_ok=True)
        shutil.copy(crate / "include/mthell_engine.h", root / "include")
        shutil.copy(target_dir / target / "release" / library, root / "lib")
        plain = out / f"{tag}-{name}.tar.gz"
        run(["tar", "-czf", plain, "-C", root, "include", "lib"])
        sealed = out / f"{plain.name}.enc"
        run(["openssl", "enc", "-aes-256-ctr", "-pbkdf2", "-iter", "200000", "-salt",
             "-pass", f"file:{key}", "-in", plain, "-out", sealed])
        assets[name] = {"asset": sealed.name, "sha256": hashlib.sha256(plain.read_bytes()).hexdigest()}
        archives.append(sealed)
        print(name, plain.stat().st_size, "bytes")
    if publish:
        run(["gh", "release", "create", tag, *archives, "--repo", REPO, "--prerelease",
             "--title", tag, "--notes", "A build dependency of Telenok Desktop's workflows."])
        (fork / ".github/telenok-mthell.json").write_text(
            json.dumps({"tag": tag, "targets": assets}, indent=2) + "\n")


if __name__ == "__main__":
    main()
