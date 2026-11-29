#!/bin/bash
# Build the three local images the tasks use (nothing is pulled from a LiveCraft registry):
#   livecraft-game:v2   Screen settings: Fabric 1.21.1 client + mod + Gym server
#   livecraft-code:v2   Basic / Macro settings: game image + dedicated server + mine-ai MCP + Basic tools
#   livecraft-agent:v2  agent container: Claude Code 2.1.306, Codex 0.165.0, visual MCP client
# Building downloads Minecraft: Java Edition from Mojang. You must own the game and accept the Minecraft EULA
# (https://aka.ms/MinecraftEULA):   MINECRAFT_EULA=true scripts/build_images.sh
# Proxy variables (HTTP_PROXY / HTTPS_PROXY / NO_PROXY) are passed to the build if set.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${MINECRAFT_EULA:-} != true ]]; then
    echo "Set MINECRAFT_EULA=true to accept the Minecraft EULA (https://aka.ms/MinecraftEULA); the build downloads the game." >&2
    exit 2
fi
proxy=()
for v in HTTP_PROXY HTTPS_PROXY NO_PROXY http_proxy https_proxy no_proxy; do [[ -n ${!v:-} ]] && proxy+=(--build-arg "$v"); done
export DOCKER_BUILDKIT=1
docker build "${proxy[@]}" --build-arg MINECRAFT_EULA=true -t livecraft-game:v2 -f harbor/docker/game.Dockerfile .
docker build "${proxy[@]}" --build-arg GAME_IMAGE=livecraft-game:v2 -t livecraft-code:v2 -f harbor/docker/code.Dockerfile .
docker build "${proxy[@]}" -t livecraft-agent:v2 -f harbor/docker/agent.Dockerfile .
docker run --rm livecraft-agent:v2 sh -c 'claude --version && codex --version'
echo "Images ready: livecraft-game:v2 livecraft-code:v2 livecraft-agent:v2"
