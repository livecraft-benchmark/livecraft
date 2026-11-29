"""MinecraftEnv backend: one 1.21.1 client driven through the environment mod."""
from pathlib import Path
import shutil

import numpy as np

from .launcher import MinecraftProcess

WORLD_NAME = "gym-world"
# GLFW key codes for the default 1.21.1 key bindings.
KEYS = {
    "forward": 87, "back": 83, "left": 65, "right": 68, "jump": 32,
    "sneak": 340, "sprint": 341, "inventory": 69, "drop": 81, "swapHands": 70, "ESC": 256,
    **{f"hotbar.{i}": 48 + i for i in range(1, 10)},
}
MOUSE = {"attack": 0, "use": 1, "pickItem": 2}
# At mouseSensitivity 0.5 the game turns 0.15 degrees per mouse pixel. On a
# screen the same mouse delta moves the cursor; the legacy engine moved it in
# GUI units, i.e. gui_scale times further, which the Gym keeps. The effective
# scale is capped by the game so the GUI fits (e.g. 1 at 640x360).
PIXELS_PER_DEGREE = 20 / 3


class ProBackend:
    """Duck-typed backend for MinecraftEnv; see FakeBackend in the tests."""

    def __init__(self, resolution, world_dir=None, gui_scale=2, world_resource_pack=True, **options):
        """options go to MinecraftProcess, e.g. gl="egl", gpu=1. world_resource_pack=False
        drops a map's bundled resources.zip (e.g. shaders that 1.21.1 cannot compile)."""
        self.resolution = tuple(resolution)
        self.gui_scale = gui_scale
        self._world_dir = world_dir
        self._world_resource_pack = world_resource_pack
        self._seed = 0
        self._gui_open = False
        self._effective_scale = gui_scale
        self._mc = MinecraftProcess(self.resolution, gui_scale=gui_scale, **options)
        self.instance_dir = self._mc.instance

    def seed(self, seed):
        self._seed = int(seed)

    def reset(self):
        """Create (or load) the world and wait until the player is in it."""
        if self._world_dir is not None:
            shutil.copytree(self._world_dir, self._mc.game_dir / "saves" / WORLD_NAME)
            if not self._world_resource_pack:
                (self._mc.game_dir / "saves" / WORLD_NAME / "resources.zip").unlink(missing_ok=True)
            self._mc.bridge.request("open_world", name=WORLD_NAME)
        else:
            self._mc.bridge.request("create_world", name=WORLD_NAME, seed=self._seed)
        self._mc.wait_ready()
        if self._world_dir is not None:
            # Worlds saved elsewhere may show a death screen otherwise.
            self.command("/gamerule doImmediateRespawn true")

    def no_op(self):
        return {**{key: 0 for key in (*KEYS, *MOUSE)}, "camera": np.zeros(2, np.float32),
                "dwheel": np.zeros(1, np.float32), "cursor": np.full(2, -1, np.float32)}

    def step(self, action):
        scale = PIXELS_PER_DEGREE * (self._effective_scale if self._gui_open else 1)
        request = {
            "keys": [code for name, code in KEYS.items() if action.get(name)],
            "buttons": [code for name, code in MOUSE.items() if action.get(name)],
            "dx": float(action["camera"][1]) * scale,
            "dy": float(action["camera"][0]) * scale,
            "scroll": float(action["dwheel"][0]),
        }
        cursor = np.asarray(action["cursor"])
        if cursor.min() >= 0:
            request["cursor"] = [float(cursor[0]), float(cursor[1])]
        header, payload = self._mc.bridge.request("step", **request)
        frame = np.frombuffer(payload, np.uint8).reshape(header["height"], header["width"], 3)[::-1]
        self._gui_open = bool(header["is_gui_open"])
        self._effective_scale = int(header["gui_scale"])
        return {"pov": frame}, 0.0, False, header

    def command(self, command):
        """Host command with the player's context; output never reaches the agent's chat."""
        result = self._mc.bridge.request("command", command=command)[0]
        if not result.get("success"):
            raise RuntimeError(f"Command failed: {command}: {'; '.join(result.get('messages', []))}")
        return result

    def command_result(self, command):
        """Like command(), but returns the reply (success, result, messages) instead of raising on failure."""
        return self._mc.bridge.request("command", command=command)[0]

    def probe(self, **query):
        """Read-only server state the vanilla commands cannot report (see mod Probe.java)."""
        reply = self._mc.bridge.request("probe", **query)[0]
        if "error" in reply:
            raise RuntimeError(f"Probe failed: {reply['error']}")
        return reply

    def hud(self):
        """Player-readable HUD / F3 / inventory state at the last tick (mod Controller.hud); never advances the game."""
        reply = self._mc.bridge.request("hud")[0]
        if "error" in reply:
            raise RuntimeError(f"HUD read failed: {reply['error']}")
        return reply

    def save(self):
        """Flush the world to disk on the server thread; return the world directory."""
        return Path(self._mc.bridge.request("save")[0]["path"])

    def close(self):
        self._mc.close()
