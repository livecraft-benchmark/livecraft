# tasks

| Path | What |
|---|---|
| `visual/<task>/` | the 79 tasks for the Screen settings (8 stages, the continuous mainline, 70 maps) |
| `code/<task>-code/` | the same 79 tasks for the Basic and Macro settings |
| `sets/*.txt` | task sets for `scripts/run.sh --tasks`: `stages`, `long-horizon`, `lite` (the 20 Lite maps), `full` (70 maps); `maps.json` maps task names to map ids |
| `maps-SHA256SUMS` | checksums of the 70 map worlds (installed by `scripts/fetch_maps.py`) |
| `data/` | task sources: the mainline spec (`mainline/mainline-v3.json`, resolved form read by the evaluator, agent prompts), every map's `meta.json` (creator, source page, category, difficulty) and `eval.json`, the map sets, the `meta.json` schema |

Each task folder is a Harbor task:

| File | Content |
|---|---|
| `instruction.md` | the prompt the agent receives |
| `task.toml` | time limit, agent image, the game MCP server (visual: `gym_mcp.py` over stdio; code: streamable HTTP on the game container) |
| `environment/docker-compose.yaml` | the game service (`livecraft-game:v2` or `livecraft-code:v2`) next to Harbor's agent container; the setting is chosen by environment variables of `harbor run` |
| `environment/scene/` | read-only start state: the world (`world.zip`), `eval.json` (maps: start commands, time limit, failure condition, scored units) or `mainline.json` + `mainline-spec.json` (stages, continuous mainline) |
| `tests/` | the verifier: pauses the game, takes the evaluator's final report, writes `reward.txt` and `result.json` |

Map worlds (`environment/scene/world.zip` of the `scene-*` tasks) are not in git; `scripts/fetch_maps.py` installs them.
The stages start from canonical saves made from seed 2024 (`environment/scene/world.zip` of `mainline-stage-b` to `-h`;
stage A and the continuous mainline start a new world).
