"""Episode lifecycle on the real client: death, dimensions, timing modes, seeds, saves, failures."""
import json
import os
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

from game import ARENA_Y, Game, make_env, requires_game
from livecraft import EnvironmentError
from livecraft.paths import INSTANCES


def my_processes(pattern):
    out = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", pattern], capture_output=True, text=True).stdout
    return set(out.split())


@requires_game
class EpisodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = make_env(resolution=(640, 360), gui_scale=1)
        cls.env.reset(seed=41)
        cls.g = Game(cls.env)

    @classmethod
    def tearDownClass(cls):
        cls.env.close()

    def test_death_respawns_without_death_screen(self):
        g = self.g
        g.arena()
        g.cmd("/kill @s")
        _, _, terminated, truncated, _ = g.wait(5)
        s = g.state()
        self.assertFalse(terminated or truncated)
        self.assertFalse(s["is_gui_open"])
        self.assertFalse(s["is_dead"])
        self.assertEqual(s["health"], 20)
        self.assertGreater(np.linalg.norm(np.array(s["pos"])[[0, 2]] - [0.5, 0.5]), 1)  # back at spawn
        g.step(forward=1, frames=5)                     # still controllable

    def test_nether_and_back(self):
        g = self.g
        g.cmd("/execute in minecraft:the_nether run tp @s 0.5 100 0.5")
        g.wait(40)
        self.assertEqual(g.state()["dimension"], "minecraft:the_nether")
        g.step(forward=1, frames=5)
        g.cmd("/execute in minecraft:overworld run tp @s 0.5 220 0.5")
        g.wait(40)
        self.assertEqual(g.state()["dimension"], "minecraft:overworld")
        g.arena()


@requires_game
class TimingTests(unittest.TestCase):
    def test_realtime_pause_resume_and_truncation(self):
        with make_env(resolution=(640, 360), gui_scale=1, timing_mode="realtime", max_episode_ticks=400) as env:
            env.reset(seed=1)
            g = Game(env)
            time.sleep(1.0)
            t1 = env.evaluation.read_state()["tick"]
            self.assertGreater(t1, 12)                   # ~20 ticks per second while idle
            env.pause()
            game_time = g.gametime()
            paused = env.evaluation.read_state()["tick"]
            time.sleep(0.5)
            self.assertEqual(env.evaluation.read_state()["tick"], paused)
            self.assertEqual(g.gametime(), game_time)    # the server is frozen too
            env.resume()
            _, _, _, _, info = env.step({"forward": 1, "frames": 10})
            self.assertEqual(info["executed_ticks"], 10)
            _, _, _, _, info = env.step_sequence([{"forward": 1, "frames": 10}, {"jump": 1, "frames": 5}])
            self.assertEqual((info["executed_ticks"], info["executed_actions"]), (15, 2))
            deadline = time.monotonic() + 60
            truncated = False
            while not truncated and time.monotonic() < deadline:
                truncated = env.observe()[1]["truncated"]
                time.sleep(0.1)
            self.assertTrue(truncated)
            self.assertEqual(env.evaluation.read_state()["tick"], 400)
            with self.assertRaises(RuntimeError):
                env.step({})


@requires_game
class SeedSaveTests(unittest.TestCase):
    def test_seed_determines_world_and_save_restores_state(self):
        with make_env(resolution=(640, 360), gui_scale=1) as env, tempfile.TemporaryDirectory() as tmp:
            env.reset(seed=123)
            spawn_a = np.array(env.evaluation.read_state()["state"]["pos"])
            g = Game(env)
            biome_a = g.query("/execute positioned 0 64 0 run locate biome #minecraft:is_ocean")["messages"]
            env.reset(seed=123)
            spawn_b = np.array(env.evaluation.read_state()["state"]["pos"])
            biome_b = g.query("/execute positioned 0 64 0 run locate biome #minecraft:is_ocean")["messages"]
            env.reset(seed=456)
            biome_c = g.query("/execute positioned 0 64 0 run locate biome #minecraft:is_ocean")["messages"]
            print("spawns", spawn_a, spawn_b, "ocean", biome_a, biome_c)
            # The world is the same; the player lands randomly within spawnRadius (10) of world spawn.
            self.assertLess(np.abs(spawn_a - spawn_b)[[0, 2]].max(), 21)
            self.assertEqual(biome_a, biome_b)
            self.assertNotEqual(biome_a, biome_c)

            g.arena(yaw=90)
            g.cmd("/give @s minecraft:diamond_sword 1", f"/setblock 3 {ARENA_Y} 3 minecraft:gold_block",
                  "/time set 6000")
            g.step(forward=1, frames=10)
            before = env.evaluation.read_state()["state"]
            day = g.query("/time query daytime")["messages"]
            archive = env.save_world(Path(tmp) / "save.zip")
            env.reset(seed=0, options={"world_path": str(archive)})
            g = Game(env)
            after = env.evaluation.read_state()["state"]
            np.testing.assert_allclose(after["pos"], before["pos"], atol=0.05)
            self.assertAlmostEqual(after["yaw"], before["yaw"], places=2)
            self.assertEqual(g.count("diamond_sword"), 1)
            self.assertTrue(g.is_block(3, ARENA_Y, 3, "minecraft:gold_block"))
            self.assertEqual(g.query("/time query daytime")["messages"], day)


@requires_game
class FailureTests(unittest.TestCase):
    def test_killed_game_invalidates_episode_and_reset_recovers(self):
        with make_env(resolution=(640, 360), gui_scale=1) as env:
            env.reset(seed=5)
            os.kill(env._backend._mc._proc.pid, signal.SIGKILL)
            with self.assertRaises(EnvironmentError):
                env.step({})
            with self.assertRaises(EnvironmentError):
                env.render()
            env.reset(seed=5)
            env.step({"forward": 1})

    def test_repeated_resets_leak_nothing(self):
        java, xvfb = my_processes("livecraft.port"), my_processes("Xvfb -displayfd")
        instances = set(INSTANCES.iterdir()) if INSTANCES.exists() else set()
        with make_env(resolution=(640, 360), gui_scale=1) as env:
            for seed in range(3):
                env.reset(seed=seed)
                env.step({"frames": 5})
        time.sleep(2)
        self.assertEqual(my_processes("livecraft.port"), java)
        self.assertEqual(my_processes("Xvfb -displayfd"), xvfb)
        self.assertEqual(set(INSTANCES.iterdir()), instances)


@requires_game
class OutputTests(unittest.TestCase):
    def test_resolutions(self):
        for resolution in [(320, 240), (853, 480), (1920, 1080)]:
            with self.subTest(resolution=resolution), make_env(resolution=resolution, gui_scale=1) as env:
                obs, _ = env.reset(seed=2)
                self.assertEqual(obs["image"].shape, (resolution[1], resolution[0], 3))
                obs, *_ = env.step({"camera": [0, 20]})
                self.assertEqual(obs["image"].shape, (resolution[1], resolution[0], 3))
                self.assertGreater(obs["image"].std(), 10)   # a real picture, not a blank frame

    def test_video_has_one_frame_per_tick(self):
        import av
        with tempfile.TemporaryDirectory() as tmp, make_env(resolution=(640, 360), gui_scale=1,
                                                           video_dir=tmp) as env:
            env.reset(seed=3)
            env.step({"forward": 1, "frames": 30})
            env.step({"camera": [0, 45], "frames": 9})
            path = env.video_path
            env.close()
            with av.open(str(path)) as video:
                frames = sum(1 for _ in video.decode(video=0))
            records = [json.loads(line) for line in path.with_suffix(".actions.jsonl").read_text().splitlines()]
            self.assertEqual(frames, 40)
            self.assertEqual(len(records), 40)
            self.assertEqual(records[1]["keys"], ["forward"])

    def test_long_random_run_is_stable(self):
        rng = np.random.default_rng(0)
        keys = ["forward", "back", "left", "right", "jump", "sneak", "sprint", "attack", "use",
                "inventory", "drop", "ESC"] + [f"hotbar.{i}" for i in range(1, 10)]
        with make_env(resolution=(640, 360), gui_scale=1) as env:
            env.reset(seed=4)
            times = []
            for i in range(3000):
                action = {k: 1 for k in rng.choice(keys, size=rng.integers(0, 3), replace=False)}
                action["camera"] = rng.normal(0, 8, 2).clip(-180, 180).tolist()
                if rng.random() < 0.3:
                    action["cursor"] = [float(rng.uniform(0, 639)), float(rng.uniform(0, 359))]
                t = time.monotonic()
                env.step(action)
                times.append(time.monotonic() - t)
            first, last = np.median(times[200:700]), np.median(times[-500:])
            print(f"step median: early {first * 1e3:.1f} ms, late {last * 1e3:.1f} ms; "
                  f"ticks {env.evaluation.read_state()['tick']}")
            self.assertLess(last, first * 2.5)


if __name__ == "__main__":
    unittest.main()
