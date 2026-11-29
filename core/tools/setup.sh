#!/usr/bin/env bash
# One-time setup of the isolated runtime under ../.runtimes/livecraft:
# JDK 21 (runs the game), JDK 25 (runs Gradle/Loom), the mod build, and the venv
# ../.venvs/livecraft. Nothing outside those directories is touched.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUNTIME="$(dirname "$ROOT")/.runtimes/livecraft"
VENV="$(dirname "$ROOT")/.venvs/livecraft"
mkdir -p "$RUNTIME/tmp"
export TMPDIR="$RUNTIME/tmp"

for version in 21 25; do
    if [ ! -x "$RUNTIME/jdk$version/bin/java" ]; then
        echo "Downloading Temurin JDK $version"
        curl -fsSL -o "$TMPDIR/jdk$version.tar.gz" \
            "https://api.adoptium.net/v3/binary/latest/$version/ga/linux/x64/jdk/hotspot/normal/eclipse"
        mkdir -p "$RUNTIME/jdk$version"
        tar -xzf "$TMPDIR/jdk$version.tar.gz" -C "$RUNTIME/jdk$version" --strip-components=1
        rm "$TMPDIR/jdk$version.tar.gz"
    fi
done

echo "Building the mod (first run downloads Minecraft 1.21.1, ~1.5 GB of Gradle cache)"
"$ROOT/tools/build_mod.sh"

if [ ! -x "$VENV/bin/python" ]; then
    UV="$(dirname "$ROOT")/.bootstrap/bin/uv"
    if [ -x "$UV" ]; then
        UV_CACHE_DIR="$(dirname "$ROOT")/.cache/uv" "$UV" venv -q --python 3.10 "$VENV"
    else
        python3 -m venv "$VENV"
    fi
fi
if [ -x "$(dirname "$ROOT")/.bootstrap/bin/uv" ]; then
    UV_CACHE_DIR="$(dirname "$ROOT")/.cache/uv" "$(dirname "$ROOT")/.bootstrap/bin/uv" pip install -q \
        --python "$VENV/bin/python" -e "$ROOT[test]"
else
    "$VENV/bin/pip" install -q -e "$ROOT[test]"
fi
echo "Ready: $VENV/bin/python -m pytest $ROOT/tests"
