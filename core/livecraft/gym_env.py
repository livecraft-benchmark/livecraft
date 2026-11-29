"""Standalone visual Minecraft 1.21.1 Gym; no policy, task planner or training pipeline.

Same public contract as the legacy MineStudio Gym (1.16.5), on a Fabric client.

The host owns this object. Expose only reset/step/render to an agent tool process;
keep evaluation and world management capabilities on the host side.
"""
from copy import deepcopy
from pathlib import Path
import math
import numbers
import tempfile
import threading
import time
import uuid
import warnings

import cv2
import gymnasium as gym
import numpy as np

from .gym_video import EpisodeRecorder
from .world_archive import prepare_world, write_world_archive


BUTTONS = (
    "forward", "back", "left", "right", "jump", "sneak", "sprint",
    "attack", "use", "pickItem", "inventory", "drop", "swapHands", "ESC",
) + tuple(f"hotbar.{i}" for i in range(1, 10))
MOUSE_BUTTONS = {"attack", "use", "pickItem"}
MINECRAFT_VERSION = "1.21.1"
MAX_SEQUENCE = 64


class EnvironmentError(RuntimeError):
    """Backend failure: invalidate the rollout instead of scoring an agent loss."""


class ActionInterrupted(RuntimeError):
    """Host pause/reset/close cancelled an action; the backend has not failed."""


def _make_backend(resolution, world_dir, gui_scale=2, **options):
    from .backend import ProBackend
    return ProBackend(resolution, world_dir, gui_scale=gui_scale, **options)


class EvaluationReader:
    """Host-only cached state reader. Reading never advances the game."""
    def __init__(self, env):
        self._env = env

    def read_state(self):
        with self._env._condition:
            self._env._require_episode()
            if self._env._error:
                raise EnvironmentError("Environment failed") from self._env._error
            return deepcopy({
                "episode_id": self._env._episode_id,
                "tick": self._env._tick,
                "elapsed_seconds": time.monotonic() - self._env._episode_start,
                "state": self._env._state,
            })

    def command(self, command):
        """Host-only command with the player's context; returns the raw reply. Never advances the game."""
        with self._env._condition:
            self._env._require_episode()
            return self._env._backend.command_result(command)

    def probe(self, **query):
        """Host-only read of server state (block counts, dragon fight, respawn, structures)."""
        with self._env._condition:
            self._env._require_episode()
            return self._env._backend.probe(**query)


class MinecraftEnv(gym.Env):
    """Gymnasium environment with RGB-only observation and keyboard/mouse actions.

    resolution is (width, height). Actions may be sparse dictionaries. Buttons
    are held for ``frames`` ticks; camera=[delta_pitch, delta_yaw] (degrees) and
    dwheel are applied only on the FIRST tick. Omitted controls are released.

    cursor=[x, y] works only while a screen such as the inventory is open: the
    mouse first moves there (one extra tick, mouse buttons released), then the
    action runs, so {"cursor": [x, y], "attack": 1} clicks a slot. Origin is the
    top-left of the screenshot. cursor_units="pixels": screenshot pixels
    (0..width-1, 0..height-1); "normalized": 0..1000 on both axes, independent
    of resolution ([500, 500] is the centre). Negative values mean "no cursor
    move"; it is ignored with no screen open.
    ESC closes screens (the engine has no pause menu). On death the engine
    respawns the player immediately, without a death screen; death never ends
    the episode.

    step mode advances only on step(). realtime mode uses a paced background
    loop, including no-op ticks while an external agent thinks. It is best
    effort, not a hard real-time guarantee. pause() stops that loop.

    video_dir records every game tick of each episode (host-only) to
    <episode_id>.mp4 at game speed, plus <episode_id>.actions.jsonl with the
    keys/mouse applied on each tick; see ``video_path``.
    """
    metadata = {"render_modes": ["rgb_array"], "render_fps": 20}

    def __init__(self, *, resolution=(1280, 720), gui_scale=2, render_mode="rgb_array",
                 timing_mode="step", tick_rate=20.0, max_episode_ticks=None,
                 max_action_ticks=400, warmup_ticks=20, world_path=None,
                 initial_commands=(), video_dir=None, cursor_units="pixels", gl="software", gpu=0,
                 world_resource_pack=True, visual_state=False, _backend_factory=None):
        if render_mode != "rgb_array" or timing_mode not in {"step", "realtime"}:
            raise ValueError("Use render_mode='rgb_array' and timing_mode='step' or 'realtime'")
        if len(resolution) != 2 or any(not isinstance(x, int) or x <= 0 for x in resolution):
            raise ValueError("resolution must be positive integer (width, height)")
        if not math.isfinite(tick_rate) or tick_rate <= 0:
            raise ValueError("tick_rate must be finite and positive")
        for value, name in [(max_action_ticks, "max_action_ticks"), (warmup_ticks, "warmup_ticks")]:
            if not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if max_episode_ticks is not None and (not isinstance(max_episode_ticks, int) or max_episode_ticks < 1):
            raise ValueError("max_episode_ticks must be a positive integer or None")
        if cursor_units not in {"pixels", "normalized"}:
            raise ValueError("cursor_units must be 'pixels' or 'normalized'")
        if not isinstance(gui_scale, int) or gui_scale < 1:
            raise ValueError("gui_scale must be a positive integer")
        if gl not in {"software", "egl"}:
            raise ValueError("gl must be 'software' (Xvfb + Mesa) or 'egl' (headless GPU)")
        self._backend_options = {} if _backend_factory else {
            "gl": gl, "gpu": int(gpu), "world_resource_pack": bool(world_resource_pack)}
        self.resolution = tuple(resolution)
        self.gui_scale = gui_scale
        self.cursor_units = cursor_units
        cursor_high = 1000.0 if cursor_units == "normalized" else float(max(resolution) - 1)
        self.render_mode, self.timing_mode = render_mode, timing_mode
        self.tick_rate, self.max_episode_ticks = float(tick_rate), max_episode_ticks
        self.max_action_ticks, self.warmup_ticks = max_action_ticks, warmup_ticks
        self.world_path = world_path
        self.initial_commands = tuple(initial_commands)
        self.video_dir = None if video_dir is None else Path(video_dir)
        # Hybrid visual setting: every public status also carries info["hud"], the player-readable state (HUD, F3
        # screen, own inventory) read at the same tick as the frame. Off by default: the status is unchanged.
        self.visual_state = bool(visual_state)
        self.video_path = None
        self._recorder = None
        self.action_space = gym.spaces.Dict({
            **{key: gym.spaces.Discrete(2) for key in BUTTONS},
            "camera": gym.spaces.Box(-180.0, 180.0, (2,), np.float32),
            "dwheel": gym.spaces.Box(-10.0, 10.0, (1,), np.float32),
            "cursor": gym.spaces.Box(-1.0, cursor_high, (2,), np.float32),
            "frames": gym.spaces.Discrete(max_action_ticks, start=1),
        })
        width, height = resolution
        self.observation_space = gym.spaces.Dict({
            "image": gym.spaces.Box(0, 255, (height, width, 3), np.uint8),
        })
        self._factory = _backend_factory or _make_backend
        self._backend = None
        self._condition = threading.Condition(threading.RLock())
        self._running, self._closed = False, False
        self._thread = None
        self._pending = None
        self._error = None
        self._image = None
        self._state = {}
        self._tick = 0
        self._cursor = None  # cursor position while a screen is open, else None
        self._terminated, self._truncated = False, False
        self._episode_id = None
        self._world_workspace = None
        self.evaluation = EvaluationReader(self)
        # Host-side callables run after every tick as f(tick, state), e.g. a task evaluator.
        self.tick_listeners = []

    def noop_action(self):
        return {**{key: 0 for key in BUTTONS}, "camera": np.zeros(2, np.float32),
                "dwheel": np.zeros(1, np.float32), "cursor": np.full(2, -1, np.float32), "frames": 1}

    def _normalize_action(self, action):
        if not isinstance(action, dict):
            raise ValueError("An action must be a dictionary")
        unknown = set(action) - set(self.action_space.spaces)
        if unknown:
            raise ValueError(f"Only keyboard/mouse actions are allowed; unknown fields: {sorted(unknown)}")
        result = self.noop_action()
        for key, value in action.items():
            if key in {"camera", "dwheel", "cursor"}:
                value = np.asarray(value, dtype=np.float32)
                if not np.isfinite(value).all() or not self.action_space[key].contains(value):
                    space = self.action_space[key]
                    raise ValueError(f"Invalid {key} {value.tolist()}: each value must be within "
                                     f"{float(space.low.min()):g}..{float(space.high.max()):g}"
                                     + (" degrees; split larger turns over several actions" if key == "camera" else ""))
                result[key] = value.copy()
                if key == "cursor" and value.min() >= 0:
                    result[key] = self._cursor_to_pixels(value)
            else:
                if not isinstance(value, numbers.Integral) or not self.action_space[key].contains(value):
                    raise ValueError(f"Invalid {key}")
                result[key] = int(value)
        return result

    def _cursor_to_pixels(self, cursor):
        """Agent cursor units -> screenshot pixels, clipped to the frame."""
        size = np.array(self.resolution, np.float32)
        pixels = cursor / 1000.0 * size if self.cursor_units == "normalized" else cursor
        return np.clip(pixels, 0, size - 1).astype(np.float32)

    def _require_episode(self):
        if self._closed:
            raise RuntimeError("Environment is closed")
        if self._backend is None or self._image is None:
            raise RuntimeError("Call reset() first")

    def _accept(self, obs, info):
        if info.get("error"):
            raise EnvironmentError(str(info["error"]))
        image = np.asarray(obs["pov"])
        if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
            raise EnvironmentError("Backend returned an invalid RGB frame")
        if (image.shape[1], image.shape[0]) != self.resolution:
            image = cv2.resize(image, self.resolution, interpolation=cv2.INTER_AREA)
        self._image = image.copy()
        self._state = deepcopy({k: v for k, v in {**info, **obs}.items() if k != "pov"})

    def _record(self, action=None):
        if self._recorder is not None:
            self._recorder.write(self._image, self._tick, action)

    def _stop_recording(self):
        if self._recorder is not None:
            recorder, self._recorder = self._recorder, None
            recorder.close()

    def _public(self, executed_ticks=0):
        info = {
            "tick": self._tick,
            "executed_ticks": executed_ticks, "timing_mode": self.timing_mode,
            "terminated": self._terminated, "truncated": self._truncated,
        }
        if self.visual_state:
            # Read with the condition held, right after the frame's tick: frame and state are from the same tick.
            try:
                info["hud"] = self._backend.hud()
            except RuntimeError as exc:      # the mod declined (e.g. no player right now); the socket is fine
                info["hud"] = {"unavailable": str(exc)}
        return {"image": self._image.copy()}, info

    def reset(self, *, seed=None, options=None):
        options = dict(options or {})
        if set(options) - {"world_path"}:
            raise ValueError("reset options only support world_path")
        self.pause()
        with self._condition:
            if self._closed:
                raise RuntimeError("Environment is closed")
            super().reset(seed=seed)
            self._stop_recording()
            self.video_path = None
            if self._backend is not None:
                self._backend.close()
                self._backend = None
            if self._world_workspace is not None:
                self._world_workspace.cleanup()
                self._world_workspace = None
            self._image, self._state, self._error = None, {}, None
            self._tick, self._cursor = 0, None
            self._terminated = self._truncated = False
            self._episode_id = str(uuid.uuid4())
            world = options.get("world_path", self.world_path)
            if world is not None:
                self._world_workspace = tempfile.TemporaryDirectory(prefix="minecraft-world-")
                world = str(prepare_world(world, Path(self._world_workspace.name) / "world"))
            world_seed = int(seed) if seed is not None else int(self.np_random.integers(0, 2**31))
            try:
                self._backend = self._factory(self.resolution, world, gui_scale=self.gui_scale,
                                              **self._backend_options)
                self._backend.seed(world_seed)
                self._backend.reset()
                # Host commands run with suppressed output: nothing reaches the agent's pixels.
                for command in self.initial_commands:
                    self._backend.command(command)
                for _ in range(self.warmup_ticks):
                    obs, _, done, info = self._backend.step(self._backend.no_op())
                    self._accept(obs, info)
                    if done:
                        raise EnvironmentError("Episode ended during reset warmup")
                effective = int(self._state.get("gui_scale", self.gui_scale))
                if effective != self.gui_scale:
                    warnings.warn(f"gui_scale={self.gui_scale} does not fit {self.resolution}; "
                                  f"Minecraft uses {effective}", stacklevel=2)
            except Exception:
                if self._backend is not None:
                    self._backend.close()
                self._backend = None
                self._image = None
                raise
            self._episode_start = time.monotonic()
            if self.video_dir is not None:
                self._recorder = EpisodeRecorder(self.video_dir, self._episode_id, self.tick_rate)
                self.video_path = self._recorder.video_path
                self._record()
            result = self._public()
        if self.timing_mode == "realtime":
            self.resume()
        return result

    def _tick_once(self, action, agent):
        """Run one backend tick; track the screen cursor; record; detect episode end."""
        low = self._backend.no_op()
        low.update({key: value for key, value in action.items() if key != "frames"})
        obs, _, done, info = self._backend.step(low)
        self._accept(obs, info)
        self._tick += 1
        if not self._state.get("is_gui_open"):
            self._cursor = None
        else:
            # The game reports the real cursor (window == screenshot pixels).
            self._cursor = np.clip(np.asarray(self._state["cursor"], np.float64), 0, np.array(self.resolution) - 1)
        self._terminated = bool(done)
        self._truncated = (not self._terminated and self.max_episode_ticks is not None
                           and self._tick >= self.max_episode_ticks)
        self._record(action if agent else None)
        for listener in self.tick_listeners:
            listener(self._tick, self._state)
        if self._terminated or self._truncated:
            self._stop_recording()

    def _advance(self, action, first, agent=True):
        """Apply one action tick (plus a cursor-move tick first); return ticks executed."""
        executed = 0
        no_cursor = np.full(2, -1, np.float32)
        zero_camera = {"camera": np.zeros(2, np.float32), "dwheel": np.zeros(1, np.float32)}
        if not first:
            action = {**action, **zero_camera, "cursor": no_cursor}
        elif self._cursor is not None and action["cursor"].min() >= 0:
            target = action["cursor"].astype(np.float64)  # already pixels, see _cursor_to_pixels
            if np.abs(target - self._cursor).max() >= 0.5:
                hold = {**action, **zero_camera, **{key: 0 for key in MOUSE_BUTTONS}}
                self._tick_once(hold, agent)
                executed += 1
                if self._terminated or self._truncated:
                    return executed
            action = {**action, "cursor": no_cursor}
        else:
            action = {**action, "cursor": no_cursor}
        self._tick_once(action, agent)
        return executed + 1

    def step(self, action):
        return self._execute([self._normalize_action(action)], keyframes=False)

    def step_sequence(self, actions, keyframes=False):
        """Run several actions back to back, with no idle ticks or key releases between them.

        Each action keeps its own meaning (camera/dwheel/cursor on its first tick,
        keys held for its ``frames``); a key held by consecutive actions stays down.
        In realtime mode the whole sequence runs on consecutive game ticks. Total
        frames are limited by ``max_action_ticks``; at most MAX_SEQUENCE actions.
        Returns the usual 5-tuple for the final frame; with ``keyframes=True``,
        ``info["keyframes"]`` holds the frame after each action. A time limit stops
        the sequence early (see ``info["executed_actions"]``).
        """
        if not isinstance(actions, (list, tuple)) or not 1 <= len(actions) <= MAX_SEQUENCE:
            raise ValueError(f"A sequence must be a list of 1..{MAX_SEQUENCE} actions")
        segments = [self._normalize_action(action) for action in actions]
        total = sum(segment["frames"] for segment in segments)
        if total > self.max_action_ticks:
            raise ValueError(f"A sequence may last at most {self.max_action_ticks} frames (got {total})")
        return self._execute(segments, keyframes=bool(keyframes))

    def _execute(self, segments, keyframes):
        job = {"segments": segments, "segment": 0, "remaining": segments[0]["frames"], "executed": 0,
               "keyframes": [] if keyframes else None,
               "done": threading.Event(), "result": None, "error": None}
        with self._condition:
            self._require_episode()
            if self._error:
                raise EnvironmentError("Environment failed; reset is required") from self._error
            if self._terminated or self._truncated:
                raise RuntimeError("Episode finished; call reset()")
            if self._pending is not None:
                raise RuntimeError("Only one caller may step the environment at a time")
            if self._running:
                self._pending = job
                self._condition.notify_all()
            else:
                try:
                    while not self._job_tick(job):
                        pass
                    return self._job_result(job)
                except Exception as exc:
                    self._error = exc
                    raise EnvironmentError("Minecraft step failed") from exc
        job["done"].wait()
        if job["error"]:
            if isinstance(job["error"], ActionInterrupted):
                raise job["error"]
            raise EnvironmentError("Minecraft step failed") from job["error"]
        return job["result"]

    def _job_tick(self, job):
        """Advance one frame of the job's current action; True once the job is finished."""
        action = job["segments"][job["segment"]]
        job["executed"] += self._advance(action, job["remaining"] == action["frames"])
        job["remaining"] -= 1
        if job["remaining"] == 0:
            if job["keyframes"] is not None:
                job["keyframes"].append(self._image.copy())
            job["segment"] += 1
            if job["segment"] < len(job["segments"]):
                job["remaining"] = job["segments"][job["segment"]]["frames"]
        return job["segment"] == len(job["segments"]) or self._terminated or self._truncated

    def _job_result(self, job):
        obs, info = self._public(job["executed"])
        if len(job["segments"]) > 1 or job["keyframes"] is not None:
            info["executed_actions"] = job["segment"]
        if job["keyframes"] is not None:
            info["keyframes"] = job["keyframes"]
        return obs, 0.0, self._terminated, self._truncated, info

    def pause(self):
        with self._condition:
            self._running = False
            if self._pending is not None:
                self._pending["error"] = ActionInterrupted("Action interrupted by pause/reset/close")
                self._pending["done"].set()
                self._pending = None
            self._condition.notify_all()

    def finish_recording(self):
        """Stop the episode recording and finalise its files (the MP4 is only playable after this).

        The episode itself keeps going; later ticks are not recorded. Returns the video path or None."""
        with self._condition:
            path = self.video_path if self._recorder is not None else None
            self._stop_recording()
        return path

    def resume(self):
        with self._condition:
            self._require_episode()
            if self.timing_mode != "realtime":
                raise RuntimeError("resume() is only available in realtime mode; step mode advances on step()")
            if self._error or self._terminated or self._truncated:
                raise RuntimeError("Reset the episode before resuming")
            self._running = True
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="minecraft-gym", daemon=True)
                self._thread.start()
            self._condition.notify_all()

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._running)
                if self._closed:
                    return
                start = time.monotonic()
                job = self._pending
                try:
                    if job is None:
                        self._advance(self.noop_action(), True, agent=False)
                    elif self._job_tick(job):
                        job["result"] = self._job_result(job)
                        job["done"].set()
                        self._pending = None
                    if self._terminated or self._truncated:
                        self._running = False
                except Exception as exc:
                    self._error, self._running = exc, False
                    if job:
                        job["error"] = exc
                        job["done"].set()
                        self._pending = None
                # A Condition wait releases the lock, so pause/reset can interrupt pacing.
                self._condition.wait_for(
                    lambda: self._closed or not self._running,
                    timeout=max(0, 1 / self.tick_rate - (time.monotonic() - start)),
                )

    def render(self):
        with self._condition:
            self._require_episode()
            if self._error:
                raise EnvironmentError("Environment failed; reset is required") from self._error
            return self._image.copy()

    def observe(self):
        """Latest RGB and public episode status, without requesting a tick."""
        with self._condition:
            self._require_episode()
            if self._error:
                raise EnvironmentError("Environment failed; reset is required") from self._error
            return self._public()

    def save_world(self, path):
        """Host-only disk save; does not advance the game.

        Flushes player/chunk state on the server thread, then archives the world.
        This is a Minecraft save, not an exact RAM/RNG/process checkpoint.
        """
        with self._condition:
            self._require_episode()
            if self._running:
                raise RuntimeError("Call pause() before saving a realtime environment")
            if self._error or self._terminated:
                raise RuntimeError("Save before the episode ends")
            root = Path(self._backend.instance_dir)
            if Path(path).resolve().is_relative_to(root.resolve()):
                raise ValueError("Checkpoints must be stored outside the temporary instance directory")
            try:
                active = self._backend.save()
            except Exception as exc:
                self._error = exc
                raise EnvironmentError("Native world save failed; reset is required") from exc
            # A destination/ZIP error does not corrupt the live backend. Allow
            # the host to choose another destination and retry without reset.
            return write_world_archive(active, path, {
                "minecraft_version": MINECRAFT_VERSION, "episode_id": self._episode_id,
                "tick": self._tick,
            })

    def close(self):
        self.pause()
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._condition.notify_all()
            try:
                self._stop_recording()
                if self._backend is not None:
                    self._backend.close()
            finally:
                self._backend = None
                if self._world_workspace is not None:
                    self._world_workspace.cleanup()
                    self._world_workspace = None
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)
