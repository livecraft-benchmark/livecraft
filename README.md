<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.png">
  <img src="assets/wordmark.png" alt="LiveCraft" width="440">
</picture>

<h3>Benchmarking Long-Horizon Visual Agents in Real-Time Open Worlds</h3>

<p><b>The world keeps running while the agent thinks.</b></p>

<p>
  <a href="https://livecraft-benchmark.github.io/"><img alt="Project page" src="https://img.shields.io/badge/Project-Page-2B74C4?style=flat-square"></a>
  <a href="https://arxiv.org/abs/2611.40397"><img alt="Paper on arXiv" src="https://img.shields.io/badge/arXiv-2611.40397-B31B1B?style=flat-square"></a>
  <a href="https://huggingface.co/datasets/livecraft-benchmark/livecraft-maps"><img alt="Dataset: 70 maps on Hugging Face" src="https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-70%20maps-BF9A3F?style=flat-square"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-5FA06D?style=flat-square"></a>
  <img alt="Minecraft Java 1.21.1" src="https://img.shields.io/badge/Minecraft-Java%201.21.1-4F9F93?style=flat-square">
  <img alt="Harbor 0.24.0" src="https://img.shields.io/badge/Harbor-0.24.0-3D4B57?style=flat-square">
  <img alt="Python 3.12 or newer" src="https://img.shields.io/badge/Python-3.12%2B-2E5A85?style=flat-square">
</p>

<p>
  <a href="https://livecraft-benchmark.github.io/"><b>Project page</b></a> ·
  <a href="https://livecraft-benchmark.github.io/#leaderboard"><b>Leaderboard</b></a> ·
  <a href="https://livecraft-benchmark.github.io/tasks.html"><b>Task gallery</b></a> ·
  <a href="https://huggingface.co/datasets/livecraft-benchmark/livecraft-maps"><b>Maps on Hugging Face</b></a> ·
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#citation"><b>Citation</b></a>
</p>

<img src="assets/teaser.gif" alt="Six recordings of agent runs: the dragon fight, the Nether, a parkour course, a dropper, a combat map and a one-block survival map" width="100%">

<sub>Recordings of evaluated agent runs.</sub>

</div>

<br>

LiveCraft evaluates LLM agents in Minecraft: Java Edition 1.21.1. Agents work in a world that keeps running while they
think. They play either from screenshots with keyboard and mouse, or through text tools. A separate verifier scores
their progress from the game state. This repository contains everything needed to run the evaluation exactly as in
the paper: the six settings, the 8 survival stages, the continuous mainline and 70 community maps.

<table>
<tr>
<td width="50%" valign="top">

**🖥️ Pixels in, keys out**<br>
In the primary Screen-RT setting the agent gets 960×540 screenshots and acts with keyboard and mouse, as a player does.

</td>
<td width="50%" valign="top">

**⏱️ A world that does not wait**<br>
The game runs at 20 ticks per second from the first action, also while the model thinks. A turn-based clock is there for comparison.

</td>
</tr>
<tr>
<td valign="top">

**🧭 79 tasks, hours long**<br>
Eight survival stages up to the Ender Dragon, one continuous ten-hour mainline, and 70 community maps in ten categories.

</td>
<td valign="top">

**✅ Scored from the world state**<br>
A separate verifier checks inventory, position, advancements and map counters that the agent cannot see, so partial progress counts.

</td>
</tr>
</table>

> LiveCraft is NOT AN OFFICIAL MINECRAFT PRODUCT. It is not approved by or associated with Mojang or Microsoft.
> The game is never distributed with this repository: building the images downloads Minecraft from Mojang and
> requires accepting the [Minecraft EULA](https://aka.ms/MinecraftEULA). You need to own Minecraft: Java Edition. The
> game runs in offline mode, only for automated headless evaluation.

## Results at a glance

Mean task score (0 to 100) on **LiveCraft-Lite**, the default set of 29 tasks, one run per task and setting, medium
reasoning effort. **Under Screen-RT no system solves any of the 29 tasks.** The [leaderboard](https://livecraft-benchmark.github.io/#leaderboard)
has every collection, per-task scores, deaths and turns.

| Agent system | Harness | Screen-RT | Screen-TB | Basic-RT | Basic-TB | Macro-RT | Macro-TB |
|---|---|--:|--:|--:|--:|--:|--:|
| Claude Opus 5.5 | Claude Code 2.1.306 | **17.0** | **15.7** | **35.4** | **45.8** | **57.7** | **57.0** |
| DeepSeek V4.1 Flash | Claude Code 2.1.306 | 12.2 | 11.5 | 27.8 | 35.0 | 44.4 | 41.6 |
| GLM-5.3-flash | Claude Code 2.1.306 | 9.2 | 9.9 | 21.1 | 23.8 | 41.0 | 36.6 |
| GPT-6-astra | Codex 0.165.0 | 7.3 | 8.5 | 22.3 | 36.1 | 39.3 | 44.4 |

## Settings

Each task can be played in six settings: three interfaces, each with two world clocks. **RT** (real time) means the
world runs at 20 ticks per second from the agent's first action, including while the model thinks. **TB**
(turn-based) means the world pauses between actions.

| Setting | Agent sees / does | Clock | Game container |
|---|---|---|---|
| `screen-rt` | 960×540 screenshots; keyboard and mouse (`look`, `act`) | real time | Fabric client |
| `screen-tb` | same | paused between actions | Fabric client |
| `basic-rt` | Basic tools: text observations limited to what a player can see; low-level actions | real time | dedicated server + bot |
| `basic-tb` | same | paused while the model thinks | dedicated server + bot |
| `macro-rt` | Macro tools: the full [mine-ai MCP](https://github.com/aibengineering/mine-ai-mcp) (pathfinding, mining, crafting, fighting, …) | real time | dedicated server + bot |
| `macro-tb` | same | paused while the model thinks | dedicated server + bot |

All interfaces use the same task definitions and the same evaluator (`core/livecraft/mainline/evaluator.py`). The
evaluator samples the game state every 20 ticks.

## Tasks

| Set (`--tasks`) | Tasks | Time limit per run | Score |
|---|---|---|---|
| `stages` | survival stages A–H, from shelter to the Ender Dragon (each starts from a canonical save) | 2 h | tasks passed / tasks |
| `long-horizon` | the continuous mainline: one survival run from an empty inventory to the dragon, 18 milestones | 10 h | 100 × checkpoints / 76 |
| `lite` | the 20 Lite maps (2 per category) | 2–3 h | points out of 100 (`eval.json`) |
| `full` | all 70 community maps (the Lite maps plus 50 more) | 2–3 h | points out of 100 |

**LiveCraft-Lite** is `stages` + `long-horizon` + `lite` (29 tasks) and **LiveCraft-Full** adds the other 50 maps
(79 tasks).

The ten map categories are Parkour, Dropper, Maze, Find button, Escape, Puzzle, Monument, Combat, Survival map and
Minigame. Task folder names use `ctm` for Monument, `pve-arena` for Combat and `survival-challenge` for Survival
map. Every task folder is a [Harbor](https://docs.harborframework.com) task, available in two copies:
`tasks/visual/<task>` and `tasks/code/<task>-code`.

## Requirements

- Linux x86_64 with Docker Engine and Docker Compose v2.
- An NVIDIA GPU with the NVIDIA Container Toolkit, recommended for the Screen settings. Every task's compose file
  requests a GPU. The game picks a nearly idle GPU (`LIVECRAFT_GPUS=0,1` restricts the choice); without one it
  falls back to CPU rendering.
- Resources per trial: the agent container uses 2 CPUs and 2 GB. The game container uses 4 CPUs and 8 GB (Screen) or
  6 CPUs and 10 GB (Basic / Macro). Don't run more trials at once than your CPU count allows.
- About 25 GB of disk for the images and 1.7 GB for the map worlds.
- Python ≥ 3.12 for Harbor 0.24.0.
- Model API access: an Anthropic-compatible endpoint for Claude Code, or an OpenAI-compatible endpoint for Codex.

## Quick start

```bash
# 1. Build the images. This downloads Minecraft from Mojang (you accept the EULA) plus the agent CLIs; ~20 min the first time.
MINECRAFT_EULA=true scripts/build_images.sh

# 2. Install Harbor, the version used in the paper.
python3.12 -m venv .venv && .venv/bin/pip install harbor==0.24.0 && export PATH="$PWD/.venv/bin:$PATH"

# 3. Get the 70 map worlds (1.7 GB, a separate package) and install them into the map tasks.
#    Each world is checked against tasks/maps-SHA256SUMS.
pip install -U huggingface_hub
hf download livecraft-benchmark/livecraft-maps --repo-type dataset --local-dir livecraft-maps
python3 scripts/fetch_maps.py --from livecraft-maps
#    Without the hf tool, download and install in one step:
#    python3 scripts/fetch_maps.py --url https://huggingface.co/datasets/livecraft-benchmark/livecraft-maps/resolve/main

# 4. Check the installation without a model: start tasks, run their verifiers, expect valid runs with reward 0.
python3 -I -B harbor/checks/startup_check.py --only mainline-stage-a scene-maze-amazeing
LIVECRAFT_CODE_TOOLS=limited python3 -I -B harbor/checks/startup_check.py --root tasks/code --only mainline-stage-a-code

# 5. Run an agent.
export ANTHROPIC_API_KEY=...            # or ANTHROPIC_AUTH_TOKEN + ANTHROPIC_BASE_URL for a gateway
scripts/run.sh --agent claude-code --model <model> --setting screen-rt --tasks stages
export OPENAI_API_KEY=...               # optionally OPENAI_BASE_URL
scripts/run.sh --agent codex --model <model> --setting basic-tb --tasks lite
```

`scripts/run.sh --help` lists every option. Each job runs one setting on one task set. Results go to
`jobs/<job>/<trial>/`:

| Path | Content |
|---|---|
| `verifier/reward.txt` | the score, 0–1 (stages: tasks passed / tasks; maps: points / 100) |
| `verifier/result.json` | per-task results with the game tick at which each passed, deaths, `valid_run`, timing (`mode`, calls, think time, measured game speed) |
| `verifier/recordings/` | video of the whole run, plus the agent's actions |
| `verifier/checkpoints/` | world saves every hour of play and at the end |
| `agent/` | the agent's full session log |

If a run is ended by an environment error, it gets no reward. Harbor records it as a verifier error, not as a score
of 0, so rerun those trials. A run ends when the agent stops, when the time limit is reached, or when the death
limit (50 deaths per task, 200 for the continuous mainline), a map failure condition, or completion of every task
ends it.

## Reproducing the paper

This repository is a frozen copy of the evaluation used in the paper:

- **Code**: identical to the code inside the paper's images. That covers the Fabric mod, Gym server, visual MCP,
  Basic and Macro tools, evaluator, game-container start scripts and the Harbor agents (`harbor/harbor_agents`).
- **Tasks**: the task files under `tasks/visual` and `tasks/code` are the ones the paper ran: prompts, `task.toml`,
  verifiers, compose files, start configuration, mainline saves and map worlds. Prompts, start configuration,
  scoring and worlds are unchanged byte for byte. In `task.toml`, the compose files and the verifiers, image
  references point to the local tags and the environment's package, paths and variables carry the LiveCraft name.
- **Images**: built from the same pinned bases (Python 3.10.22, Temurin JDK 21.0.12.1 and 25.0.4.1, Node 22.23.4),
  the same Python packages (`harbor/docker/requirements-runtime.txt`), Bun 1.4.4 with mine-ai's frozen lockfile, the
  official Minecraft 1.21.1 client and server, Claude Code 2.1.306 and Codex 0.165.0.
- **Run configuration** (`scripts/run.sh`): Harbor 0.24.0, one run per task and setting, reasoning effort `medium`,
  verifier timeout ×5. The same 200K context window for every model: Claude Code runs with
  `CLAUDE_CODE_DISABLE_1M_CONTEXT=1`, and Codex with `LIVECRAFT_CONTEXT_WINDOW=200000` and local compaction for non-OpenAI
  models. Claude Code also gets `CLAUDE_CODE_MAX_OUTPUT_TOKENS=32768`, `API_TIMEOUT_MS=180000` and
  `ENABLE_TOOL_SEARCH=false`. The MCP tool-call timeout is 10 min (Screen) or 30 min (Basic / Macro).
- **Paper task sets**: the main table uses `stages` and `lite` in all six settings; the continuous mainline uses
  `long-horizon` with one run per system; the Full maps were run in a subset of settings.

## Layout

| Path | What |
|---|---|
| `core/` | the environment: Fabric mod (`mod/`), Python package `livecraft` (Gym environment, visual MCP, code interface, evaluator), Basic tools (`code_limited/`), vendored mine-ai MCP (`vendor/`), unit tests |
| `harbor/` | Harbor integration: agents (`harbor_agents/`: Claude Code / Codex with the death limit and API-error retry; `idle` = do-nothing lower bound), game-container start scripts (`adapters/`), Dockerfiles (`docker/`), installation check (`checks/`) |
| `tasks/` | the Harbor tasks (`visual/`, `code/`), task sets (`sets/`), map world checksums, and the task sources in `data/` (mainline spec and prompts, each map's `meta.json` with creator and source and its `eval.json`) |
| `scripts/` | `build_images.sh`, `fetch_maps.py`, `run.sh` |

The environment can also be used as a library outside Harbor; see [core/README.md](core/README.md).

## Development and tests

```bash
cd core && python3 -m venv .venv && .venv/bin/pip install -e ".[test]" && .venv/bin/python -m pytest
```

## Citation

```bibtex
@misc{xie2026livecraft,
  title         = {LiveCraft: Benchmarking Long-Horizon Visual Agents in Real-Time Open Worlds},
  author        = {Xie, Chengxing and Hong, Deyao and Zhu, Erle and Su, Mingyu and Yang, Tongkai and Wang, Hongning},
  year          = {2026},
  eprint        = {2611.40397},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  url           = {https://arxiv.org/abs/2611.40397}
}
```

## License and acknowledgements

The code is released under the MIT License ([LICENSE](LICENSE)). LiveCraft builds on
[MineStudio](https://github.com/CraftJarvis/MineStudio) and
[mine-ai-mcp](https://github.com/aibengineering/mine-ai-mcp); their notices are kept in
[core/LICENSE](core/LICENSE) and [core/THIRD_PARTY_NOTICES.md](core/THIRD_PARTY_NOTICES.md). The community maps belong
to their creators, who are credited in [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md), in each map's `meta.json` and
on the [map package page](https://huggingface.co/datasets/livecraft-benchmark/livecraft-maps); the worlds are distributed
there, separately from this repository, for non-commercial research.
The images in `assets/` show the LiveCraft logo and recordings of agent runs in Minecraft and in
community maps; they illustrate the benchmark and are not covered by the MIT License.
Minecraft is a trademark of Mojang Synergies AB.
