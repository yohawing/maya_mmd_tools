#!/bin/bash
# Run on macOS with CMake, Ninja and both Rust apple-darwin targets installed.
# Usage: bash tools/build_macos.sh /path/to/devkits [2024 2025 ...]
set -euo pipefail
kits=$(cd "${1:?Specify a directory containing Maya DevKits by year}" && pwd)
shift
cd "$(dirname "$0")/.."
if (( $# == 0 )); then set -- 2024 2025 2026 2027; fi
export MACOSX_DEPLOYMENT_TARGET=12.0
export CARGO_TARGET_DIR="$PWD/external/mmd-anim/target"
for arch in aarch64 x86_64; do
    cargo build --manifest-path external/mmd-anim/Cargo.toml --locked --release \
        --target "$arch-apple-darwin" -p mmd-anim-ffi --features physics-bullet-native
done

sign_universal() {
    for arch in arm64 x86_64; do lipo -archs "$1" | grep -w "$arch"; done
    codesign --force --sign - "$1"
    codesign --verify --strict --all-architectures "$1"
}

native="$PWD/mmd_tools/native/macos"
mkdir -p "$native"
lib=libmmd_runtime_ffi.dylib
lipo -create "$CARGO_TARGET_DIR"/{aarch64,x86_64}-apple-darwin/release/"$lib" -output "$native/$lib"
install_name_tool -id "@loader_path/$lib" "$native/$lib"
sign_universal "$native/$lib"
for version in "$@"; do
    build="build/macos/$version"
    out="plug-ins/$version/Release"
    minimum=$MACOSX_DEPLOYMENT_TARGET
    if [[ "$version" == 2027 ]]; then minimum=14.0; fi
    cmake -S cpp/src -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_OSX_DEPLOYMENT_TARGET="$minimum" -DCMAKE_OSX_ARCHITECTURES="arm64;x86_64" -DCMAKE_SKIP_RPATH=ON \
        -DCMAKE_BUILD_WITH_INSTALL_NAME_DIR=ON -DCMAKE_INSTALL_NAME_DIR=@rpath \
        -DMAYA_VERSION="$version" -DMAYA_DEVKIT_ROOT="$kits/$version" \
        -DMMD_ANIM_FFI_LIB_DIR="$native" -DMMD_ANIM_FFI_LIB="$native/$lib"
    cmake --build "$build" --target mmd_tools_cpp --parallel 6
    cmp "$native/$lib" "$out/$lib"
    sign_universal "$out/mmd_tools_cpp.bundle"
    otool -L "$out/mmd_tools_cpp.bundle" | grep -F "@loader_path/$lib"
done
