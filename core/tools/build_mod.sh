#!/usr/bin/env bash
# Compile the mod and refresh build/launch.json (used by the Python launcher).
set -euo pipefail
cd "$(dirname "$0")/.."
source env.sh
# The game/build hosts are reachable directly; the proxy breaks Loom's downloader.
unset https_proxy HTTPS_PROXY http_proxy HTTP_PROXY all_proxy ALL_PROXY
cd mod
status=0
./gradlew --no-daemon -q exportLaunch exportServerLaunch > build-mod.log 2>&1 || status=$?
grep -v "Picked up JAVA_TOOL_OPTIONS" build-mod.log || true
exit "$status"
