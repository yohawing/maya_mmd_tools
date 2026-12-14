"""Build pinned release inputs in private staging directories on Windows and macOS.

Run "uvx nox -s build_macos" for Mac artifacts or "uvx nox -s prepare_release"
on Windows for both platforms plus the quick gate and ZIP. Commit native
source edits first. Review and commit generated binaries before tagging.

Set the SSH destination and remote DevKit directory once per checkout:
    git config --local mmdtools.macSSH "builder@mac.local"
    git config --local mmdtools.macDevkits "devkits"
The directory can be absolute or relative to the SSH user's home.
Use SSH config for keys. The Mac needs Xcode CLI tools, uv, Rust with
aarch64-apple-darwin and x86_64-apple-darwin, and DevKit include/lib under
<macDevkits>/<year>. Windows needs VS C++ tools, Rust,
CMake, Ninja and the Maya DevKits. Neither task pushes or publishes.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from tests.release.package import load_manifest
from tools.nox import native

REMOTE = """set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
kits=$1
case "$kits" in
    /*) ;;
    *) kits="$HOME/$kits" ;;
esac
test -d "$kits" || { echo "Missing DevKit directory: $kits" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
tar xzf -
tar xf sources.tar
tar xf anim.tar
uv run --no-project --with cmake --with ninja bash tools/build_macos.sh "$kits" >&2
uv run --no-project python -c '
import ctypes
lib = ctypes.CDLL("mmd_tools/native/macos/libmmd_runtime_ffi.dylib")
lib.mmd_runtime_feature_flags.restype = ctypes.c_uint64
if lib.mmd_runtime_abi_version() != 3 or lib.mmd_runtime_feature_flags() & 3 != 3:
    raise SystemExit("Incompatible runtime")
' >&2
COPYFILE_DISABLE=1 tar czf - mmd_tools/native/macos/*.dylib plug-ins/*/Release/*.bundle plug-ins/*/Release/*.dylib
"""


def _git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def _sources(root, stage):
    head = _git(root, "rev-parse", "HEAD")
    if _git(root, "status", "--porcelain", "--", "cpp/src", "tools/build_macos.sh"):
        raise RuntimeError("Commit native source changes before building a release")
    pin = _git(root, "rev-parse", f"{head}:external/mmd-anim")
    print(f"Building {head} with mmd-anim {pin}", flush=True)
    _git(root, "archive", "-o", str(stage / "sources.tar"), head, "cpp/src", "tools/build_macos.sh")
    _git(
        root / "external/mmd-anim",
        "archive",
        "--prefix=external/mmd-anim/",
        "-o",
        str(stage / "anim.tar"),
        pin,
        "Cargo.toml",
        "Cargo.lock",
        "crates",
    )
    return head


def _paths(manifest, platform):
    spec = manifest["platforms"][platform]
    yield spec["native_runtime"]
    for version in manifest["maya_versions"]:
        for key in ("plugin", "runtime"):
            yield spec[key].format(maya_version=version)


def _mac_setting(root, key):
    value = _git(root, "config", "--local", "--default=", "--get", key)
    if not value:
        raise RuntimeError(f"Configure the Mac build host with git config --local {key} <value>")
    return value


def _mac(root, stage, paths):
    options = _mac_setting(root, "mmdtools.macSSH")
    kits = _mac_setting(root, "mmdtools.macDevkits")
    upload = stage / "upload.tgz"
    with tarfile.open(upload, "w:gz") as archive:
        for name in ("sources.tar", "anim.tar"):
            archive.add(stage / name, arcname=name)
    cmd = [
        "ssh",
        "-T",
        "-oBatchMode=yes",
        "-oConnectTimeout=12",
        "-oServerAliveInterval=30",
        *shlex.split(options),
        shlex.join(["bash", "-c", REMOTE, "build_macos", kits]),
    ]
    with upload.open("rb") as src, (stage / "mac.tgz").open("wb") as dst:
        subprocess.run(cmd, stdin=src, stdout=dst, check=True)
    with tarfile.open(stage / "mac.tgz") as archive:
        for name in paths:
            item = archive.getmember(name)
            if not item.isfile() or not item.size:
                raise ValueError(f"Invalid Mac artifact: {name}")
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(item) as src, path.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def _windows(session, stage, manifest):
    for name in ("sources.tar", "anim.tar"):
        subprocess.run(["tar", "-xf", name], cwd=stage, check=True)
    anim = stage / "external/mmd-anim"
    target = anim / "target"
    native._run_in_vs_dev_cmd(
        session,
        stage,
        [
            "cargo",
            "build",
            "--locked",
            "--release",
            "--manifest-path",
            str(anim / "Cargo.toml"),
            "--target-dir",
            str(target),
            "-p",
            "mmd-anim-ffi",
            "--features",
            "physics-bullet-native",
        ],
    )
    dll = stage / manifest["platforms"]["windows"]["native_runtime"]
    dll.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(target / "release" / dll.name, dll)
    for version in manifest["maya_versions"]:
        native._cmake_configure(session, stage, version, "Release")
        native._cmake_build(session, stage, version, "Release")


def _install(root, stage, paths):
    changed = []
    try:
        for name in paths:
            destination = root / name
            if destination.is_file() and destination.read_bytes() == (stage / name).read_bytes():
                continue
            backup = stage / "backup" / name
            if destination.exists():
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, backup)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / name, destination)
            changed.append((destination, backup))
    except BaseException:
        for destination, backup in reversed(changed):
            if backup.exists():
                os.replace(backup, destination)
            else:
                destination.unlink()
        raise


def build(session, root: Path, *, windows: bool):
    manifest = load_manifest(root / "tests/release/package_manifest.json")
    paths = list(_paths(manifest, "macos"))
    if windows:
        paths.extend(_paths(manifest, "windows"))
    (root / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root / "build") as temp:
        stage = Path(temp)
        head = _sources(root, stage)
        _mac(root, stage, _paths(manifest, "macos"))
        if windows:
            _windows(session, stage, manifest)
        if head != _git(root, "rev-parse", "HEAD"):
            raise RuntimeError("HEAD changed during build")
        _install(root, stage, paths)
