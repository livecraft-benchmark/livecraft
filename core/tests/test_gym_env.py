"""Gym contracts use a tiny backend; no Minecraft/model/network required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

from livecraft import MinecraftEnv, EnvironmentError, ActionInterrupted
from livecraft.backend import KEYS, MOUSE
from livecraft.world_archive import prepare_world, write_world_archive


class FakeBackend:
    """ProBackend stand-in: records low-level actions; the cursor follows absolute moves."""
    def __init__(self, resolution, world, gui_scale=1):
        self.resolution, self.world, self.gui_scale = resolution, world, gui_scale
        self.gui = False
        self.cursor = None
        self.health = 20
        self.calls = []
        self.commands = []
        self.done = False
        self.failed = False
        self.closed = False
        self.instance_dir = Path("/nonexistent-instance")
        self.save_path = None

    def no_op(self):
        return {**{key: 0 for key in (*KEYS, *MOUSE)}, "camera": np.zeros(2, np.float32),
                "dwheel": np.zeros(1, np.float32), "cursor": np.full(2, -1, np.float32)}

    def seed(self, seed):
        self.seed_value = seed

    def reset(self):
        pass

    def step(self, action):
        if self.failed:
            raise RuntimeError("lost socket")
        self.calls.append({k: (v.copy() if hasattr(v, "copy") else v) for k, v in action.items()})
        width, height = self.resolution
        if not self.gui:
            self.cursor = None
        else:
            if self.cursor is None:
                self.cursor = [width / 2, height / 2]
            if min(action["cursor"]) >= 0:
                self.cursor = [float(action["cursor"][0]), float(action["cursor"][1])]
            scale = 20 / 3 * self.gui_scale
            self.cursor = [self.cursor[0] + action["camera"][1] * scale,
                           self.cursor[1] + action["camera"][0] * scale]
        obs = {"pov": np.zeros((height, width, 3), np.uint8)}
        info = {"health": self.health, "is_gui_open": self.gui, "inventory": {"diamond": 5},
                "cursor": self.cursor or [width / 2, height / 2]}
        return obs, 0.0, self.done, info

    def command(self, command):
        self.commands.append(command)

    def hud(self):
        """Stand-in for the mod's "hud" reply (hybrid visual setting); reading it never steps."""
        return {"pos": [10.5, 64.0, -3.25], "yaw": 190.0, "pitch": 12.5, "dimension": "minecraft:overworld",
                "biome": "minecraft:plains", "day_time": 25000, "health": self.health, "max_health": 20.0,
                "food": 18, "saturation": 2.5, "armor": 2, "air": 300, "xp_level": 1, "xp_progress": 0.25,
                "selected_slot": 0, "inventory": [{"slot": 0, "item": "minecraft:oak_log", "count": 3},
                                                  {"slot": 10, "item": "minecraft:stick", "count": 4},
                                                  {"slot": 39, "item": "minecraft:leather_helmet", "count": 1}],
                "effects": [{"id": "minecraft:speed", "level": 2, "ticks": 1300}],
                "target_block": {"pos": [11, 64, -5], "id": "minecraft:oak_log[axis=y]", "face": "south",
                                 "in_reach": True},
                "is_gui_open": self.gui, "screen": None, "calls": len(self.calls)}

    def save(self):
        return self.save_path

    def close(self):
        self.closed = True


def make(**kwargs):
    return MinecraftEnv(resolution=(64, 36), warmup_ticks=1,
                        _backend_factory=FakeBackend, **kwargs)


class GymContractTests(unittest.TestCase):
    def test_gymnasium_checker(self):
        from gymnasium.utils.env_checker import check_env
        with make() as env:
            check_env(env, skip_render_check=True)

    def test_observation_and_eval_are_separate_and_copied(self):
        with make() as env:
            obs, info = env.reset(seed=42)
            self.assertTrue(env.observation_space.contains(obs))
            self.assertEqual(set(obs), {"image"})
            self.assertNotIn("inventory", info)
            state = env.evaluation.read_state()
            state["state"]["inventory"]["diamond"] = 0
            self.assertEqual(env.evaluation.read_state()["state"]["inventory"]["diamond"], 5)
            obs["image"][:] = 255
            self.assertEqual(int(env.render().max()), 0)

    def test_read_and_render_do_not_advance(self):
        with make() as env:
            env.reset()
            before = len(env._backend.calls)
            env.evaluation.read_state()
            env.render()
            env.observe()
            time.sleep(0.02)
            self.assertEqual(len(env._backend.calls), before)

    def test_reject_privileged_and_malformed_actions_before_execution(self):
        with make() as env:
            env.reset()
            before = len(env._backend.calls)
            for action in [{"chat": "/give"}, {"voxels": [1]}, {"mobs": []},
                           {"forward": 0.5}, {"frames": 0}, {"frames": 401},
                           {"camera": [float("nan"), 0]}, {"camera": [181, 0]}]:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    env.step(action)
            self.assertEqual(len(env._backend.calls), before)

    def test_action_duration_mouse_once_and_inputs_not_mutated(self):
        with make() as env:
            env.reset()
            action = {"forward": 1, "camera": np.array([0, 12], np.float32), "frames": 3}
            obs, reward, done, truncated, info = env.step(action)
            self.assertEqual(info["executed_ticks"], 3)
            self.assertEqual(reward, 0)
            self.assertEqual(action["camera"].tolist(), [0, 12])
            calls = env._backend.calls[-3:]
            self.assertEqual(calls[0]["camera"].tolist(), [0, 12])
            self.assertEqual(calls[1]["camera"].tolist(), [0, 0])
            self.assertTrue(all(call["forward"] == 1 for call in calls))
            env.step({})
            self.assertEqual(env._backend.calls[-1]["forward"], 0)

    def test_time_limit_is_truncation_and_stops_action_early(self):
        with make(max_episode_ticks=2) as env:
            env.reset()
            _, _, terminated, truncated, info = env.step({"frames": 10})
            self.assertFalse(terminated)
            self.assertTrue(truncated)
            self.assertEqual(info["executed_ticks"], 2)
            with self.assertRaises(RuntimeError): env.step({})

    def test_natural_end_is_not_truncation(self):
        with make(max_episode_ticks=1) as env:
            env.reset()
            env._backend.done = True
            self.assertEqual(env.step({})[2:4], (True, False))

    def test_failure_invalidates_instead_of_faking_a_game_result(self):
        with make() as env:
            env.reset()
            env._backend.failed = True
            with self.assertRaises(EnvironmentError): env.step({})
            with self.assertRaises(EnvironmentError): env.evaluation.read_state()
            env.reset()
            env.step({})

    def test_reset_replaces_backend_state_and_preserves_seed(self):
        with make() as env:
            env.reset(seed=99)
            first = env._backend
            env._state["stale"] = "old episode"
            env.reset(seed=99)
            self.assertTrue(first.closed)
            self.assertEqual(env._backend.seed_value, 99)
            self.assertNotIn("stale", env.evaluation.read_state()["state"])

    def test_realtime_runs_while_idle_and_pauses(self):
        with make(timing_mode="realtime", tick_rate=100) as env:
            env.reset()
            deadline = time.monotonic() + 2
            while env.evaluation.read_state()["tick"] < 3 and time.monotonic() < deadline:
                time.sleep(0.005)
            env.pause()
            before = env.evaluation.read_state()["tick"]
            self.assertGreaterEqual(before, 3)
            time.sleep(0.03)
            self.assertEqual(env.evaluation.read_state()["tick"], before)
            env.resume()
            self.assertEqual(env.step({"forward": 1, "frames": 2})[-1]["executed_ticks"], 2)

    def test_pause_interrupts_pending_action(self):
        with make(timing_mode="realtime", tick_rate=10) as env:
            env.reset()
            errors = []
            def act():
                try: env.step({"forward": 1, "frames": 100})
                except ActionInterrupted as exc: errors.append(exc)
            thread = threading.Thread(target=act)
            thread.start()
            deadline = time.monotonic() + 2
            while env._pending is None and time.monotonic() < deadline:
                time.sleep(0.005)
            env.pause()
            thread.join(1)
            self.assertFalse(thread.is_alive())
            self.assertEqual(len(errors), 1)
            self.assertIsNone(env._error)

    def _video_frames(self, path):
        import av
        with av.open(str(path)) as container:
            return sum(1 for _ in container.decode(video=0))

    def test_video_records_every_tick_with_actions(self):
        with TemporaryDirectory() as tmp, make(video_dir=tmp, max_episode_ticks=4) as env:
            env.reset()
            env.step({"forward": 1, "camera": [0, 5], "frames": 2})
            env.step({"frames": 5})  # truncated after 2 more ticks; video is finalized
            records = [json.loads(line) for line in Path(env.video_path).with_suffix(".actions.jsonl").read_text().splitlines()]
            self.assertEqual(self._video_frames(env.video_path), 5)  # reset frame + 4 ticks
            self.assertEqual([r["tick"] for r in records], [0, 1, 2, 3, 4])
            self.assertFalse(records[0]["agent"])
            self.assertEqual((records[1]["keys"], records[1]["camera"]), (["forward"], [0.0, 5.0]))
            self.assertEqual((records[2]["keys"], records[2]["camera"]), (["forward"], [0.0, 0.0]))
            self.assertEqual(records[3]["keys"], [])

    def test_realtime_video_includes_ticks_while_agent_thinks(self):
        with TemporaryDirectory() as tmp, make(video_dir=tmp, timing_mode="realtime", tick_rate=100) as env:
            env.reset()
            first = env.video_path
            time.sleep(0.1)  # agent "thinking": the world keeps running
            env.step({"jump": 1})
            env.pause()
            records = [json.loads(line) for line in first.with_suffix(".actions.jsonl").read_text().splitlines()]
            self.assertGreater(sum(not r["agent"] for r in records), 3)
            self.assertEqual(sum(r["agent"] for r in records), 1)
            env.reset()  # the previous episode's video is closed and playable
            self.assertNotEqual(env.video_path, first)
            self.assertEqual(self._video_frames(first), len(records))

    def test_setup_commands_run_on_host_before_warmup(self):
        with make(initial_commands=["/give @s oak_log 1"]) as env:
            env.reset()
            self.assertEqual(env._backend.commands, ["/give @s oak_log 1"])
            self.assertEqual(len(env._backend.calls), 1)  # warmup_ticks=1

    def test_death_does_not_end_episode(self):
        with make() as env:
            env.reset()
            env._backend.health = 0
            self.assertEqual(env.step({})[2:4], (False, False))

    def test_cursor_moves_then_clicks_only_with_screen_open(self):
        with make(gui_scale=1) as env:  # 64x36 screenshots
            env.reset()
            before = len(env._backend.calls)
            env.step({"cursor": [10, 5], "attack": 1})  # no screen: cursor ignored
            self.assertEqual(len(env._backend.calls) - before, 1)
            self.assertEqual(env._backend.calls[-1]["cursor"].tolist(), [-1, -1])
            env._backend.gui = True
            env.step({"inventory": 1})
            self.assertEqual(env._cursor.tolist(), [32, 18])  # opening a screen centres it
            _, _, _, _, info = env.step({"cursor": [10, 5], "attack": 1})
            move, click = env._backend.calls[-2:]
            self.assertEqual(info["executed_ticks"], 2)
            self.assertEqual(move["cursor"].tolist(), [10, 5])  # one absolute move tick
            self.assertEqual((move["attack"], click["attack"]), (0, 1))
            self.assertEqual(click["cursor"].tolist(), [-1, -1])
            np.testing.assert_allclose(env._cursor, [10, 5], atol=1e-4)
            _, _, _, _, info = env.step({"cursor": [10, 5], "attack": 1})  # already there
            self.assertEqual(info["executed_ticks"], 1)
            env.step({"camera": [0, 3]})  # relative camera still moves the cursor
            np.testing.assert_allclose(env._cursor, [30, 5], atol=1e-4)
            env._backend.gui = False
            env.step({"ESC": 1})
            self.assertIsNone(env._cursor)

    def test_normalized_cursor_is_resolution_independent(self):
        with make(gui_scale=1, cursor_units="normalized") as env:  # 64x36
            env.reset()
            env._backend.gui = True
            env.step({})
            env.step({"cursor": [250, 750], "attack": 1})
            np.testing.assert_allclose(env._cursor, [16, 27], atol=1e-4)
            env.step({"cursor": [1000, 1000]})  # bottom-right corner, clipped to the last pixel
            np.testing.assert_allclose(env._cursor, [63, 35], atol=1e-4)
        with self.assertRaises(ValueError):
            make(cursor_units="percent")

    def test_reported_cursor_is_the_truth(self):
        with make(gui_scale=2) as env:
            env.reset()
            env._backend.gui = True
            env.step({})
            env._backend.cursor = [7, 9]  # e.g. the game clamped or moved it
            env.step({})
            np.testing.assert_allclose(env._cursor, [7, 9])

    def test_sequence_runs_actions_back_to_back(self):
        with make() as env:
            env.reset()
            before = len(env._backend.calls)
            seq = [{"forward": 1, "camera": [0, 10], "frames": 2},
                   {"forward": 1, "jump": 1, "frames": 3},
                   {"camera": [5, 0]}]
            _, _, _, _, info = env.step_sequence(seq)
            calls = env._backend.calls[before:]
            self.assertEqual((info["executed_ticks"], info["executed_actions"]), (6, 3))
            self.assertNotIn("keyframes", info)
            self.assertEqual([c["forward"] for c in calls], [1, 1, 1, 1, 1, 0])
            self.assertEqual([c["jump"] for c in calls], [0, 0, 1, 1, 1, 0])
            # camera/dwheel only on the first tick of each action
            self.assertEqual([c["camera"].tolist() for c in calls],
                             [[0, 10], [0, 0], [0, 0], [0, 0], [0, 0], [5, 0]])
            self.assertEqual(seq[0]["camera"], [0, 10])  # inputs not mutated

    def test_sequence_keyframes_are_copies(self):
        with make() as env:
            env.reset()
            obs, _, _, _, info = env.step_sequence([{"frames": 2}, {"jump": 1}], keyframes=True)
            self.assertEqual(len(info["keyframes"]), 2)
            info["keyframes"][0][:] = 255
            self.assertEqual(int(env.render().max()), 0)

    def test_sequence_validation_happens_before_any_tick(self):
        with make() as env:
            env.reset()
            before = len(env._backend.calls)
            for bad in [[], [{"frames": 300}, {"frames": 110}], [{"chat": "/give"}],
                        [{}] * 65, {"forward": 1}]:
                with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                    env.step_sequence(bad)
            self.assertEqual(len(env._backend.calls), before)

    def test_sequence_stops_at_time_limit(self):
        with make(max_episode_ticks=4) as env:
            env.reset()
            _, _, _, truncated, info = env.step_sequence([{"frames": 3}, {"frames": 3}, {"frames": 3}],
                                                         keyframes=True)
            self.assertTrue(truncated)
            self.assertEqual((info["executed_ticks"], info["executed_actions"], len(info["keyframes"])), (4, 1, 1))

    def test_sequence_cursor_after_opening_a_screen(self):
        with make(gui_scale=1) as env:
            env.reset()
            env.step({})
            env._backend.gui = True  # the first action opens the inventory
            _, _, _, _, info = env.step_sequence([{"inventory": 1}, {"cursor": [10, 5], "attack": 1}])
            self.assertEqual(info["executed_ticks"], 3)  # inventory, cursor move, click
            np.testing.assert_allclose(env._cursor, [10, 5])

    def test_realtime_sequence_has_no_idle_ticks_inside(self):
        with make(timing_mode="realtime", tick_rate=200) as env:
            env.reset()
            time.sleep(0.05)
            env.step_sequence([{"forward": 1, "frames": 4}, {"forward": 1, "jump": 1, "frames": 4},
                               {"back": 1, "frames": 4}])
            env.pause()
            calls = env._backend.calls
            start = next(i for i, c in enumerate(calls) if c["forward"])
            run = calls[start:start + 12]
            self.assertEqual([c["forward"] for c in run], [1] * 8 + [0] * 4)
            self.assertEqual([c["back"] for c in run], [0] * 8 + [1] * 4)
            self.assertEqual([c["jump"] for c in run], [0] * 4 + [1] * 4 + [0] * 4)


        env = make()
        env.reset()
        backend = env._backend
        env.close()
        env.close()
        self.assertTrue(backend.closed)
        with self.assertRaises(RuntimeError): env.reset()

    def test_save_after_time_limit_keeps_snapshot_outside_instance(self):
        with TemporaryDirectory() as tmp, make(max_episode_ticks=1) as env:
            env.reset()
            root = Path(tmp)
            world = root / "instance" / "game" / "saves" / "gym-world"
            world.mkdir(parents=True)
            (world / "level.dat").write_bytes(b"saved state")
            env._backend.instance_dir = root / "instance"
            env._backend.save_path = world
            env.step({})
            with self.assertRaises(ValueError):
                env.save_world(root / "instance" / "inside.zip")
            dest = env.save_world(root / "checkpoint.zip")
            self.assertTrue(dest.is_file())
            self.assertTrue(env._truncated)
            with zipfile.ZipFile(dest) as archive:
                meta = json.loads(archive.read("minestudio-snapshot.json"))
            self.assertEqual(meta["minecraft_version"], "1.21.1")

    def test_render_rejects_failed_backend(self):
        with make() as env:
            env.reset()
            env._backend.failed = True
            with self.assertRaises(EnvironmentError):
                env.step({})
            with self.assertRaises(EnvironmentError):
                env.render()

    def test_unicode_save_path_and_archive_failure_allow_retry(self):
        with TemporaryDirectory() as tmp, make() as env:
            env.reset()
            root = Path(tmp)
            world = root / "instance" / "世界" / "world"
            world.mkdir(parents=True)
            (world / "level.dat").write_bytes(b"saved state")
            env._backend.instance_dir = root / "instance"
            env._backend.save_path = world
            with patch("livecraft.gym_env.write_world_archive", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    env.save_world(root / "checkpoint.zip")
            # An output disk failure must not invalidate a healthy live world.
            env.step({})
            dest = env.save_world(root / "retry.zip")
            with zipfile.ZipFile(dest) as archive:
                self.assertEqual(archive.read("./saves/gym-world/level.dat"), b"saved state")


class WorldArchiveTests(unittest.TestCase):
    def test_archive_round_trip_and_original_unchanged(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            world = root / "original"
            (world / "region").mkdir(parents=True)
            (world / "level.dat").write_bytes(b"world state")
            (world / "region" / "r.0.0.mca").write_bytes(b"chunks")
            (world / "session.lock").write_bytes(b"lock")
            snapshot = write_world_archive(world, root / "snapshot.zip", {"seed": 42})
            with zipfile.ZipFile(snapshot) as archive:
                self.assertEqual(archive.namelist()[0], "./saves/gym-world/level.dat")
                self.assertFalse(any(n.endswith("session.lock") for n in archive.namelist()))
            restored = prepare_world(snapshot, root / "restored")
            self.assertEqual((restored / "level.dat").read_bytes(), b"world state")
            self.assertEqual((restored / "region" / "r.0.0.mca").read_bytes(), b"chunks")
            copied = prepare_world(world, root / "copied")
            self.assertFalse((copied / "session.lock").exists())
            self.assertEqual((world / "level.dat").read_bytes(), b"world state")

    def test_reject_bad_world(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.zip"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("readme.txt", "no world")
            with self.assertRaises(ValueError):
                prepare_world(source, Path(tmp) / "out")
            evil = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(evil, "w") as archive:
                archive.writestr("w/level.dat", "x")
                archive.writestr("w/../../escape.txt", "x")
            with self.assertRaises(ValueError):
                prepare_world(evil, Path(tmp) / "out2")


if __name__ == "__main__":
    unittest.main()
