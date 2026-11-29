# Agent container: Claude Code 2.1.306 and Codex 0.165.0 (the versions used in the paper) as native binaries on PATH,
# so Harbor skips its own install step, and the visual MCP client (gym_mcp.py). Agents play through MCP only.
FROM node:22.23.4-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv bash curl ca-certificates git procps tmux \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1001 --shell /bin/bash agent \
    && mkdir -p /app /opt/task \
    && chown agent:agent /app
# Claude Code: the native binary of the npm release (same file as Anthropic's native installer).
RUN mkdir /tmp/claude && cd /tmp/claude && npm pack -s @anthropic-ai/claude-code-linux-x64@2.1.306 \
    && tar -xzf anthropic-ai-claude-code-linux-x64-*.tgz && install -m 755 package/claude /usr/local/bin/claude \
    && cd / && rm -rf /tmp/claude /root/.npm && claude --version | grep -q '^2.1.306 '
# Codex: the native binaries of the npm release (codex, its code-mode host and the bundled ripgrep).
RUN mkdir /tmp/codex && cd /tmp/codex && npm pack -s @openai/codex@0.165.0-linux-x64 && tar -xzf openai-codex-*.tgz \
    && install -m 755 $(find package -type f -name codex -path '*x86_64*') /usr/local/bin/codex \
    && install -m 755 $(find package -type f -name codex-code-mode-host) /usr/local/bin/codex-code-mode-host \
    && install -m 755 $(find package -type f -name rg) /usr/local/bin/rg \
    && cd / && rm -rf /tmp/codex /root/.npm && codex --version | grep -q '0.165.0'
COPY --chmod=644 core/livecraft/gym_mcp.py /opt/task/gym_mcp.py
WORKDIR /app
CMD ["sleep", "infinity"]
