# harbor

Integration with [Harbor](https://docs.harborframework.com) 0.24.0 (used unmodified).

| Path | What |
|---|---|
| `harbor_agents/claude.py` | `LiveCraftClaude`: Harbor's Claude Code agent with the task's death limit (`death_lifecycle.py`, `death_policy.py`) and continuation of the same session after transient API errors (`api_retry.py`) |
| `harbor_agents/codex.py` | `LiveCraftCodex`: the same for Codex, plus MCP tool timeouts long enough for game actions and the shared 200K context window |
| `harbor_agents/idle.py` | `LiveCraftIdle`: does nothing until the time limit (lower bound / pipeline check) |
| `harbor_agents/keep_going.py` | optional continuation of sessions that end early (`LIVECRAFT_KEEP_GOING=1`); off in every paper run |
| `adapters/visual/` | game-container entry point of the Screen settings: loads the start state, runs the setup commands, attaches the live evaluator (every 20 ticks), records video, saves hourly checkpoints |
| `adapters/code/` | the same for the Basic / Macro settings (dedicated server, mine-ai MCP or the Basic tools, spectator recording) |
| `docker/` | Dockerfiles of `livecraft-game:v2`, `livecraft-code:v2`, `livecraft-agent:v2` (built by `scripts/build_images.sh`) |
| `checks/startup_check.py` | installation check: starts tasks and runs their verifiers without an agent (expect `valid_run` and reward 0) |

`scripts/run.sh` puts this folder on `PYTHONPATH` and passes `-a harbor_agents.claude:LiveCraftClaude` (or `codex:LiveCraftCodex`)
to `harbor run`. Settings reach the game container as environment variables read by each task's compose file:

| Setting | Variables |
|---|---|
| screen-rt / screen-tb | `LIVECRAFT_TIMING=realtime` / `step`, `LIVECRAFT_VISUAL_STATE=0` |
| basic-rt / basic-tb | `LIVECRAFT_CODE_TOOLS=limited`, `LIVECRAFT_CODE_TIMING=realtime` / `step` |
| macro-rt / macro-tb | `LIVECRAFT_CODE_TOOLS=full`, `LIVECRAFT_CODE_TIMING=realtime` / `step` |

Optional: `LIVECRAFT_GL=auto|egl|software` and `LIVECRAFT_GPUS` (rendering of the Screen settings). The setting a
run actually used is recorded in `verifier/result.json` (`timing`).
