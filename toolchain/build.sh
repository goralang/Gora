#!/bin/sh
# Run in the source checkout. The SDK mode is for fresh, verified CI trees.
set -eu
tools=$(cd "${0%/*}" && pwd -P)
cd "$tools/.."
root=$(pwd -P)
cc=${CLANG:-clang}
case $# in
0)
    mode=source
    case $(uname -s) in
        Linux) platform=posix ;;
        Darwin) platform=darwin ;;
        *) echo "Use toolchain/build.ps1 on Windows" >&2; exit 2 ;;
    esac
    version=$(cat VERSION)
    printf '%s\n' "$version" | grep -Eq '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$' || exit 1
    rev=$(git rev-parse --verify HEAD)
    changes=$(git status --porcelain)
    version="$version-dev+g$(printf '%.12s' "$rev")"
    if [ -n "$changes" ]; then version="$version.dirty"; fi
    archive=toolchain/seed.ll.gz
    expected=$(awk -F '"' '$2=="archive" {print $4}' toolchain/seed.json)
    if [ "$platform" = darwin ]; then
        actual=$(shasum -a 256 "$archive")
    else
        actual=$(sha256sum "$archive")
    fi
    [ "${actual%% *}" = "$expected" ] || { echo "wrong LLVM seed archive" >&2; exit 1; }
    mkdir -p dist
    dir=$(mktemp -d "$root/dist/gorac.XXXXXXXX")
    trap 'rm -rf "$dir"' EXIT
    log="$dir/evidence"
    lib="$dir/internal/llvm"
    mkdir -p "$lib" "$log" "$dir/bootstrap"
    cp internal/llvm/runtime.ll internal/llvm/values.ll "internal/llvm/$platform.ll" "$lib/"
    cp toolchain/seed.json "$dir/bootstrap/"
    cat "$lib/runtime.ll" "$lib/values.ll" "$lib/$platform.ll" >"$dir/bootstrap/seed.ll"
    gzip -dc "$archive" >>"$dir/bootstrap/seed.ll"
    source="$root/examples/gorac.gr"
    "$cc" -std=c11 -O1 "-DGORA_VERSION=\"$version\"" "-DGORA_REVISION=\"$rev\"" -c toolchain/host.c -o "$lib/host.o"
    ;;
3)
    [ "$1" = --sdk ] || exit 2
    mode=sdk
    dir=$(cd "$2" && pwd -P)
    log=$(cd "$3" && pwd -P)
    lib="$dir/internal/llvm"
    source="$dir/examples/gorac.gr"
    [ ! -e "$dir/gorac" ] && [ ! -e "$lib/host.o" ] || exit 1
    "$cc" -std=c11 -O1 -c "$dir/bootstrap/host.c" -o "$lib/host.o"
    ;;
*) exit 2 ;;
esac
"$cc" -Wno-override-module -O1 "$dir/bootstrap/seed.ll" "$lib/host.o" -o "$dir/stage0"
"$dir/stage0" run "$tools/rebuild.gr" -- "$dir" "$source" "$log" "$mode"
if [ "$mode" = source ]; then
    mkdir -p dist/sdk/internal/llvm dist/build-evidence
    mv "$log"/*.ll "$log/manifest.json" dist/build-evidence/
    mv "$lib"/*.ll "$lib/host.o" dist/sdk/internal/llvm/
    mv "$dir/gorac" dist/sdk/gorac
fi
