"""Helpers for tests against the real Minecraft client (slow; opt-in).

Run with:  LIVECRAFT_GAME=1 python -m pytest tests/integration -v
Optional:  LIVECRAFT_TEST_GL=software|egl (default egl), LIVECRAFT_TEST_GPU=0
"""
import os
import re
import unittest

import numpy as np

from livecraft import MinecraftEnv

GL = os.environ.get("LIVECRAFT_TEST_GL", "egl")
GPU = int(os.environ.get("LIVECRAFT_TEST_GPU", "0"))
requires_game = unittest.skipUnless(os.environ.get("LIVECRAFT_GAME") == "1",
                                    "set LIVECRAFT_GAME=1 to run real-game tests")

# Arena: a stone platform at y=199 around (0, 0), empty air above, fixed weather/time.
ARENA_Y = 200


def make_env(**kwargs):
    kwargs.setdefault("resolution", (1280, 720))
    kwargs.setdefault("gui_scale", 2)
    return MinecraftEnv(gl=GL, gpu=GPU, **kwargs)


class Game:
    """Host-side helpers around a reset MinecraftEnv."""

    def __init__(self, env):
        self.env = env

    # -- host commands / state -------------------------------------------------
    def query(self, command):
        """Run a host command; return the reply (success, result, messages) without raising."""
        return self.env._backend._mc.bridge.request("command", command=command)[0]

    def cmd(self, *commands):
        for command in commands:
            reply = self.query(command)
            assert reply["success"], (command, reply)

    def state(self):
        return self.env.evaluation.read_state()["state"]

    def gametime(self):
        message = self.query("/time query gametime")["messages"][0]
        return int(re.search(r"(\d+)", message).group(1))

    def count(self, item):
        item = item if ":" in item else f"minecraft:{item}"
        return sum(i["count"] for i in self.state().get("inventory", []) if i["item"] == item)

    def slot_item(self, slot):
        for entry in self.state().get("inventory", []):
            if entry["slot"] == slot:
                return entry["item"], entry["count"]
        return None, 0

    def is_block(self, x, y, z, block):
        return self.query(f"/execute if block {x} {y} {z} {block}")["success"]

    def pos(self):
        return np.array(self.state()["pos"])

    # -- actions ---------------------------------------------------------------
    def step(self, **action):
        return self.env.step(action)

    def wait(self, ticks=1):
        return self.env.step({"frames": ticks})

    def arena(self, yaw=0, pitch=0):
        """Teleport to the arena centre facing ``yaw``; clear items, effects and inventory."""
        self.cmd("/tp @s 0.5 220 0.5")
        self.wait(20)  # let the chunks load before editing them
        self.cmd(
            "/gamerule doDaylightCycle false", "/gamerule doWeatherCycle false",
            "/gamerule doMobSpawning false", "/gamerule doImmediateRespawn true",
            "/gamerule fallDamage false",  # the drop onto the arena must not kill the player
            "/time set noon", "/weather clear",
        )
        # "No blocks were filled" / "No items" count as failures but are fine here.
        for command in (f"/fill -8 {ARENA_Y} -8 8 {ARENA_Y + 6} 8 minecraft:air",
                        f"/fill -8 {ARENA_Y - 1} -8 8 {ARENA_Y - 1} 8 minecraft:stone",
                        "/kill @e[type=!minecraft:player]", "/clear @s", "/effect clear @s"):
            self.query(command)
        self.cmd(f"/tp @s 0.5 {ARENA_Y} 0.5 {yaw} {pitch}",
                 "/effect give @s minecraft:instant_health 1 10 true",
                 "/effect give @s minecraft:saturation 1 20 true")
        if self.state().get("is_gui_open"):
            self.step(ESC=1)
        self.wait(10)


class Gui:
    """Pixel centres of slots for a centred container screen (176 x height GUI units)."""

    def __init__(self, resolution, scale, height):
        gw, gh = resolution[0] // scale, resolution[1] // scale
        self.left, self.top, self.scale = (gw - 176) // 2, (gh - height) // 2, scale

    def at(self, x, y):
        return [(self.left + x + 8) * self.scale, (self.top + y + 8) * self.scale]
