"""Real client spectator recording of the command bot; no agent observations altered.

The recorder is a second client (with configurable CPU/GPU rendering) that joins as a spectator. Joining can
take minutes on a loaded host, so it runs in a background thread that keeps retrying with a fresh client until the
episode ends; callers wait for the first join only as long as they like (`wait_joined`). Every attempt and failure is
logged to recorder.log next to the video.
"""
import json
import threading
import time
from pathlib import Path
import cv2
import numpy as np
from .launcher import MinecraftProcess
from .gym_video import EpisodeRecorder

JOIN_TIMEOUT = 180          # seconds per join attempt (the client starts, connects and loads the world)
RETRY_PAUSE = 10            # seconds between attempts
REJOIN_AFTER = 60           # seconds of failing captures before the client is replaced
FALLBACK_AFTER = 2          # failed joins with the primary renderer before switching to the fallback


class CodeVideo:
    def __init__(self, world, directory, gl="egl", resolution=(960, 540), gpu=0, fallback_gl=None):
        self.world = world
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.gl, self.resolution = gl, tuple(resolution)
        self.gpu = gpu
        self.fallback_gl = fallback_gl      # e.g. software when EGL was only auto-selected
        self.stop = threading.Event()
        self.joined = threading.Event()
        self.error = None           # kept for callers; failures are retried and logged, never fatal
        self.frames = 0
        self.client = None
        self.recorder = None
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def log(self, message):
        with open(self.directory / "recorder.log", "a") as out:
            out.write(f"{time.strftime('%H:%M:%S')} {message}\n")

    def wait_joined(self, timeout):
        return self.joined.wait(timeout)

    def join(self):
        """One attempt: a fresh client joins the server and starts spectating the agent; False on timeout."""
        self.world.host_command("kick Recorder")        # a half-joined Recorder from an earlier attempt
        self.client = MinecraftProcess(resolution=self.resolution, gl=self.gl, gpu=self.gpu, username="Recorder", render_distance=6)
        self.client.bridge.request("join_server", address=f"127.0.0.1:{self.world.port}")
        deadline = time.monotonic() + JOIN_TIMEOUT
        while not self.stop.is_set() and time.monotonic() < deadline:
            header, raw = self.client.bridge.request("capture")
            if "pos" in header:
                self.world.host_command("gamemode spectator Recorder")
                self.world.host_command("spectate Agent Recorder")
                return True
            time.sleep(.5)
        return False

    def drop_client(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None

    def run(self):
        attempt = 0
        while not self.stop.is_set():
            attempt += 1
            self.log(f"join attempt {attempt}")
            try:
                ok = self.join()
            except Exception as exc:
                ok = False
                self.log(f"join attempt {attempt} failed: {type(exc).__name__}: {exc}")
            if not ok:
                if not self.stop.is_set():
                    self.log(f"join attempt {attempt}: not in the world after {JOIN_TIMEOUT} s")
                self.drop_client()
                if self.fallback_gl and attempt >= FALLBACK_AFTER and self.gl != self.fallback_gl:
                    self.log(f"switching rendering {self.gl} -> {self.fallback_gl}")
                    self.gl, self.fallback_gl = self.fallback_gl, None
                self.stop.wait(RETRY_PAUSE)
                continue
            self.log(f"joined on attempt {attempt}")
            self.joined.set()
            self.record()                    # returns when stopped or when the client stops delivering frames
            self.drop_client()
        if self.recorder is not None:
            self.recorder.close()

    def record(self):
        """Capture at 10 fps into one MP4 (frames continue across rejoins) until stopped or the client fails."""
        start = time.monotonic()
        last_ok, captured = start, 0
        while not self.stop.is_set():
            if self.frames % 20 == 0:
                self.world.host_command("execute at Agent run tp Recorder ~ ~ ~")
                self.world.host_command("spectate Agent Recorder")
            try:
                header, raw = self.client.bridge.request("capture", timeout=15)
                frame = np.frombuffer(raw, np.uint8).reshape(header['height'], header['width'], 3)[::-1].copy()
            except Exception as exc:
                if time.monotonic() - last_ok > REJOIN_AFTER:
                    self.log(f"captures failing for {REJOIN_AFTER} s ({exc}); rejoining")
                    return
                self.stop.wait(1)
                continue
            last_ok = time.monotonic()
            if self.recorder is None:
                cv2.imwrite(str(self.directory/'preview.jpg'), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
                self.recorder = EpisodeRecorder(self.directory, "gameplay", 10, container_options={"movflags": "frag_keyframe+empty_moov+default_base_moof"})
            self.recorder.write(frame, self.frames)
            self.frames += 1
            captured += 1
            if self.frames % 50 == 0:
                (self.directory/'status.json').write_text(json.dumps({'frames':self.frames, 'wall_s':time.monotonic()-start}))
            self.stop.wait(max(0, start + captured / 10 - time.monotonic()))

    def close(self):
        self.stop.set()
        self.thread.join(60)
        self.drop_client()
