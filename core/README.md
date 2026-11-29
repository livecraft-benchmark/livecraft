# core: the LiveCraft environment

Minecraft Java **1.21.1** (Fabric, vanilla content) as an agent environment: a Gymnasium environment with RGB pixels
in and raw keyboard/mouse out, an HTTP + MCP server for LLM agents, a code interface, and the evaluator shared by every
task. It builds on the keyboard/mouse Gym contract of [MineStudio](https://github.com/CraftJarvis/MineStudio).

For benchmark runs you don't need this folder directly: the Docker images package it (see the top-level README).
Use it to work on the environment or use it as a library.

| Path | What |
|---|---|
| `mod/` | Fabric mod (mixins only, no Fabric API): tick-exact control of the client and integrated server, virtual input, headless EGL rendering, evaluation host (`HostOps`, `Probe`) and dedicated-server timing |
| `livecraft/gym_env.py`, `backend.py`, `launcher.py` | `MinecraftEnv` (Gymnasium) and the game process |
| `livecraft/gym_server.py`, `gym_mcp.py` | Screen settings: HTTP server (`/look`, `/act`, real-time or paused clock) and the MCP client the agent uses |
| `livecraft/code_mcp.py`, `mine_ai_world.py`, `code_limited/` | Basic / Macro settings: the mine-ai MCP (`vendor/mine-ai-mcp`) on the dedicated server, and the Basic tools |
| `livecraft/mainline/` | the evaluator (`evaluator.py`: runs the mainline spec and every map `eval.json`) and the dedicated-server host |
| `tests/` | unit tests; `tests/integration/` runs the real client (`LIVECRAFT_GAME=1`) |

## Setup (outside Docker)

```bash
tools/setup.sh                      # JDK 21 + 25 into ../.runtimes/livecraft, builds the mod (Loom downloads Minecraft), creates ../.venvs/livecraft
tools/setup_mine_ai.sh              # Bun + mine-ai dependencies, for the code interface
../.venvs/livecraft/bin/python -m pytest tests
```

The mod build downloads Minecraft from Mojang; by running it you accept the [Minecraft EULA](https://aka.ms/MinecraftEULA).

## Use

```python
from livecraft import MinecraftEnv

with MinecraftEnv(resolution=(960, 540), gl="egl", gpu=0) as env:   # gl="software" needs no GPU
    obs, info = env.reset(seed=42)
    obs, _, terminated, truncated, info = env.step({"forward": 1, "camera": [0, 30], "frames": 10})
    env.step({"inventory": 1})
    env.step({"cursor": [480, 270], "attack": 1, "frames": 2})        # click on an open screen
    state = env.evaluation.read_state()          # host-only: inventory, container slots, position, ...
    env.save_world("checkpoint.zip")             # reload with MinecraftEnv(world_path=...)
```

HTTP + MCP for LLM agents:

```bash
python -m livecraft.gym_server --token-file run/token --reset-seed 1 --gl egl --gpu 0
python -m livecraft.gym_mcp --url http://127.0.0.1:8765
```

Watch and play a world in the browser (keyboard/mouse, host console, pause / single step):

```bash
python -m livecraft.live --world path/to/world --gl egl --port 8800
```

## How a step works

```
Python MinecraftEnv ──(gym_env.py)
   └─ ProBackend (backend.py) ── loopback socket ──► Fabric mod in the 1.21.1 client
        MinecraftProcess (launcher.py)                 Controller: one request = one tick
          java + mod classpath (mod/build/launch.json)   VirtualInput: GLFW-equivalent key/mouse events
          software: private Xvfb + Mesa                  ServerSync: integrated server ticks only on request
          egl: no X server, EGL context on a GPU         NetSync: packets delivered before the next step
```

A step works like this: release keys and buttons that are no longer held, move the cursor or camera, press new keys
and then buttons, run one client tick, deliver all client packets to the server, run one server tick, deliver all
server packets to the client, render, and read back the frame. Input goes through the game's own
`KeyboardHandler` / `MouseHandler`, so screens apply the game's own click, shift-click and drag logic.

In the Screen settings, a pointer is drawn on open screens (inventory, crafting table) at the cursor position. The
mod asks for a pointer texture that is not in its resources, so the game draws its missing-texture square
(magenta/black, 16×16). This is how the pointer looked in every paper run, and it
is kept unchanged for reproducibility.
