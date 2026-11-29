# LiveCraft port

Source: https://github.com/aibengineering/mine-ai-mcp
Tag: beat-the-game
Commit: de4fef3260424d973bf81d0eaa15ff1a2f73ecff
License: MIT, original LICENSE retained.

The `src` tree, docs, package.json and bun.lock were copied from this commit.
Docker, upstream Claude launcher, scenario platform and world provisioning are
not used. Run the MCP tool host against LiveCraft's vanilla 1.21.1 server.

Local changes:

- `src/server/config.ts`: optional `--world-id` supplied by the world owner.
- `src/server/runtime-host.ts`: use this identity for SQLite namespaces when present.
  The original fallback uses the server port; LiveCraft allocates a new port when
  resuming a world, which would otherwise make saved notes/action receipts disappear.
- `src/server/runtime-supervisor.ts`: optional `MINE_AI_ALLOWED_HOSTS` env (comma-separated hostnames) added to the
  MCP endpoint's allowed Host names, so a container can serve it under its service name (Harbor code tasks); `src/server/http.ts`
  accepts the same names for requests the supervisor forwards (it still binds to loopback only).
- No action behavior is intentionally rewritten. Minecraft version is passed as
  `--version 1.21.1` by the external adapter.

SQLite is embedded in Bun, with files under each world's `mine-ai-data` directory;
there is no MySQL server or other database service. Persistent storage is necessary
for the upstream action receipts, deduplication and interrupted-action recovery.

The outer `MineAiWorld` adapter restarts a disconnected or failed MCP host on the
same world and data directory. It does not retry physical actions. Ordinary input
errors, failed actions, wait timeouts and cancellations do not trigger this restart.
Upstream async receipts report interrupted execution after process loss; they do
not promise to continue an arbitrary action at its last instruction.
