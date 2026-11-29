"""Start one Minecraft 1.21.1 client (with the environment mod) on its own X display."""
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import time
import uuid

from .bridge import Bridge, BridgeError
from .paths import INSTANCES, JAVA, LAUNCH_SPEC, TMP


class VirtualDisplay:
    """A private Xvfb.

    Xvfb insists on a lock file in /tmp. When /tmp is unusable (this host's
    root disk is full) it runs in a user+mount namespace with a private /tmp;
    clients still connect through the abstract socket.
    """

    def __init__(self, width, height, log_path):
        self._tmp = TMP / f"xvfb-{uuid.uuid4().hex[:8]}"
        self._tmp.mkdir(parents=True)
        read_fd, write_fd = os.pipe()
        xvfb = ["Xvfb", "-displayfd", str(write_fd), "-screen", "0", f"{width}x{height}x24", "-nolisten", "tcp"]
        if shutil.which("unshare") and os.environ.get("LIVECRAFT_PRIVATE_TMP", "1") == "1":
            command = ["unshare", "-rm", "sh", "-c", 'mount --bind "$0" /tmp && exec "$@"', str(self._tmp), *xvfb]
        else:
            command = xvfb
        with open(log_path, "ab") as log:
            self._proc = subprocess.Popen(command, pass_fds=(write_fd,), stdout=log, stderr=log,
                                          start_new_session=True)
        os.close(write_fd)
        try:
            ready, _, _ = select.select([read_fd], [], [], 30)
            number = os.read(read_fd, 32).decode().strip() if ready else ""
        finally:
            os.close(read_fd)
        if not number:
            self.close()
            raise RuntimeError(f"Xvfb did not start; see {log_path}")
        self.name = f":{number}"

    def close(self):
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        shutil.rmtree(self._tmp, ignore_errors=True)


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _options(gui_scale, fov, gamma, render_distance, menu_blur):
    # Written before first launch, so no onboarding/tutorial screens and no pausing.
    return {
        "guiScale": gui_scale, "fov": (fov - 70) / 40, "gamma": gamma,
        "renderDistance": render_distance, "simulationDistance": max(5, min(render_distance, 12)),
        "maxFps": 260, "enableVsync": "false", "fullscreen": "false",
        "pauseOnLostFocus": "false", "tutorialStep": "none", "onboardAccessibility": "false",
        "joinedFirstServer": "true", "skipMultiplayerWarning": "true", "narrator": 0,
        "realmsNotifications": "false", "telemetryOptInExtra": "false",
        "mouseSensitivity": 0.5, "rawMouseInput": "false", "discrete_mouse_scroll": "false",
        "mouseWheelSensitivity": 1.0, "autoJump": "false", "toggleCrouch": "false",
        "toggleSprint": "false", "menuBackgroundBlurriness": menu_blur,
        "soundCategory_master": 0.0, "showSubtitles": "false", "hideSplashTexts": "true",
    }


class MinecraftProcess:
    """One game process. ``bridge`` talks to the mod; ``close()`` cleans up everything."""

    def __init__(self, resolution=(640, 360), *, gui_scale=2, fov=70, gamma=1.0, render_distance=8,
                 menu_blur=0, java_heap="4G", gl="software", gpu=0, keep_instance=False,
                 startup_timeout=300, username="Agent"):
        """gl: "software" (Mesa llvmpipe on a private Xvfb) or "egl" (no X server;
        an EGL context on GPU index ``gpu``, ~20x faster rendering)."""
        if gl not in {"software", "egl"}:
            raise ValueError("gl must be 'software' or 'egl'")
        if not LAUNCH_SPEC.is_file():
            raise FileNotFoundError(f"Build the mod first (tools/build_mod.sh): {LAUNCH_SPEC} is missing")
        self.username = username
        self.resolution = tuple(resolution)
        self.keep_instance = keep_instance
        self.instance = INSTANCES / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        self.game_dir = self.instance / "game"
        self.game_dir.mkdir(parents=True)
        self.log_path = self.instance / "minecraft.log"
        options = _options(gui_scale, fov, gamma, render_distance, menu_blur)
        (self.game_dir / "options.txt").write_text("".join(f"{k}:{v}\n" for k, v in options.items()))
        self._proc = None
        self.bridge = None
        self.display = None
        width, height = self.resolution
        if gl == "software":
            self.display = VirtualDisplay(width + 64, height + 64, self.instance / "xvfb.log")
        try:
            self._start(java_heap, gl, int(gpu), startup_timeout)
        except BaseException:
            self.close()
            raise

    def _start(self, java_heap, gl, gpu, startup_timeout):
        spec = json.loads(LAUNCH_SPEC.read_text())
        port = _free_port()
        tmp = self.instance / "tmp"
        tmp.mkdir()
        width, height = self.resolution
        jvm = [arg for arg in spec["jvmArgs"] if not arg.startswith("@")]
        command = [str(JAVA), *jvm, f"-Xmx{java_heap}", "-XX:-UsePerfData",
                   f"-Djava.io.tmpdir={tmp}", f"-Dlivecraft.port={port}", f"-Dlivecraft.gl={gl}", f"-Dlivecraft.gpu={gpu}",
                   "-cp", os.pathsep.join(spec["classpath"]), spec["main"], *spec["args"],
                   "--gameDir", str(self.game_dir), "--width", str(width), "--height", str(height),
                   "--username", self.username]
        env = {k: v for k, v in os.environ.items()
               if k not in {"JAVA_TOOL_OPTIONS", "WAYLAND_DISPLAY", "DISPLAY"}}
        env["TMPDIR"] = str(tmp)
        if gl == "software":
            env.update(DISPLAY=self.display.name, LIBGL_ALWAYS_SOFTWARE="1")
        else:
            nvidia = Path("/usr/share/glvnd/egl_vendor.d/10_nvidia.json")
            if nvidia.is_file():
                env.setdefault("__EGL_VENDOR_LIBRARY_FILENAMES", str(nvidia))
        with open(self.log_path, "ab") as log:
            self._proc = subprocess.Popen(command, cwd=self.game_dir, env=env, stdout=log,
                                          stderr=subprocess.STDOUT, start_new_session=True)
        self.bridge = Bridge(port, connect_timeout=startup_timeout, alive=self.alive)
        deadline = time.monotonic() + startup_timeout
        while self.status()["state"] != "title":
            if not self.alive():
                raise BridgeError(f"Minecraft exited during startup; see {self.log_path}")
            if time.monotonic() > deadline:
                raise BridgeError(f"Minecraft did not reach the title screen; see {self.log_path}")
            time.sleep(0.2)

    def alive(self):
        return self._proc is not None and self._proc.poll() is None

    def status(self):
        return self.bridge.request("status")[0]

    def wait_ready(self, timeout=300):
        deadline = time.monotonic() + timeout
        while True:
            state = self.status()["state"]
            if state == "ready":
                return
            if not self.alive():
                raise BridgeError(f"Minecraft exited while loading the world; see {self.log_path}")
            if time.monotonic() > deadline:
                raise BridgeError(f"World did not finish loading (state={state}); see {self.log_path}")
            time.sleep(0.2)

    def close(self):
        if self.bridge is not None:
            try:
                if self.alive():
                    self.bridge.request("quit", timeout=10)
            except BridgeError:
                pass
            self.bridge.close()
            self.bridge = None
        if self._proc is not None:
            try:
                self._proc.wait(20)
            except subprocess.TimeoutExpired:
                os.killpg(self._proc.pid, signal.SIGKILL)
                self._proc.wait()
        if self.display is not None:
            self.display.close()
        if not self.keep_instance:
            shutil.rmtree(self.instance, ignore_errors=True)
