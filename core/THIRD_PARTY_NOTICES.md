# Third-party acknowledgements

## Mine AI MCP — aibengineering

The code-mode Minecraft MCP tools and their action execution, navigation, survival,
asynchronous action tracking and local SQLite storage are derived from
[aibengineering/mine-ai-mcp](https://github.com/aibengineering/mine-ai-mcp).
This is substantial upstream functionality, not an original implementation by this project.

- Vendored source: `vendor/mine-ai-mcp/`
- Upstream tag: `beat-the-game`
- Upstream commit: `de4fef3260424d973bf81d0eaa15ff1a2f73ecff`
- License: MIT; the complete original copyright and license are retained in
  [vendor/mine-ai-mcp/LICENSE](vendor/mine-ai-mcp/LICENSE).
- Original documentation and dependency lockfile are retained alongside the source.
- Dependencies retain their respective licenses; upstream Git forks remain pinned.

Local integration targets Minecraft Java 1.21.1. LiveCraft owns the world
server, checkpoint export, video recording, Claude Code session and stage tasks.
Those layers are outside the imported MCP implementation. The visual MCP is unchanged.

Local upstream-source changes are documented in
[vendor/mine-ai-mcp/PORT.md](vendor/mine-ai-mcp/PORT.md).
