#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_root="${LIVECRAFT_RUNTIME:-$(dirname "$project_root")/.runtimes/livecraft}"
bun_executable="${LIVECRAFT_BUN:-$runtime_root/bun/bun-linux-x64/bun}"
if [[ ! -x "$bun_executable" ]]; then
  mkdir -p "$runtime_root/bun"
  download_file="$(mktemp)"
  trap 'rm -f "$download_file"' EXIT
  curl -fL https://github.com/oven-sh/bun/releases/download/bun-v1.4.4/bun-linux-x64.zip -o "$download_file"
  unzip -o "$download_file" -d "$runtime_root/bun"
fi
"$bun_executable" --version
cd "$project_root/vendor/mine-ai-mcp"
"$bun_executable" install --production --frozen-lockfile
