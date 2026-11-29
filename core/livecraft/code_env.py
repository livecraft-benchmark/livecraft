"""Command-level Minecraft 1.21.1 world: a vanilla dedicated server plus a Mineflayer bot
driven by Mindcraft's skills and commands (no LLM loop; the caller decides what to run).

Meant for long, cheap play (e.g. to produce checkpoints along the tech tree). A checkpoint
is a normal 1.21.1 world ZIP: the bot logs in as ``Agent`` with the same offline UUID as
the visual client, so ``MinecraftEnv(world_path=checkpoint)`` continues with the same
inventory and position, from pixels.

    with CodeWorld(seed=7) as world:
        world.run("!collectBlocks", "oak_log", 4)
        world.run("!craftRecipe", "oak_planks", 2)
        world.save_checkpoint("ckpt/planks.zip")
"""
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid

from .paths import INSTANCES, JAVA, MINDCRAFT_DIR, ROOT, SERVER_JAR, SERVER_LAUNCH_SPEC
from .world_archive import prepare_world, write_world_archive

BRIDGE = ROOT / "code_bridge" / "bridge.mjs"
MINECRAFT_VERSION = "1.21.1"


class CodeWorldError(RuntimeError):
    pass


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Rcon:
    """Minimal Source RCON client (vanilla server console with command output)."""

    def __init__(self, port, password, timeout=60):
        self._sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self._lock = threading.Lock()
        self._id = 0
        if self._request(3, password) == -1:
            raise CodeWorldError("RCON authentication failed")

    def _request(self, kind, payload):
        self._id += 1
        body = struct.pack("<ii", self._id, kind) + payload.encode() + b"\0\0"
        self._sock.sendall(struct.pack("<i", len(body)) + body)
        length = struct.unpack("<i", self._recv(4))[0]
        reply_id, _ = struct.unpack("<ii", self._recv(8))
        text = self._recv(length - 8)[:-2].decode(errors="replace")
        return reply_id if kind == 3 else text

    def _recv(self, n):
        data = b""
        while len(data) < n:
            chunk = self._sock.recv(n - len(data))
            if not chunk:
                raise CodeWorldError("RCON connection closed")
            data += chunk
        return data

    def command(self, command):
        with self._lock:
            return self._request(2, command.lstrip("/"))

    def close(self):
        self._sock.close()


class CodeWorld:
    def _dependencies(self):
        return [(SERVER_JAR, "server jar"), (MINDCRAFT_DIR / "node_modules", "Mindcraft install")]

    def __init__(self, *, seed=None, world_path=None, username="Agent", difficulty="normal",
                 java_heap="4G", keep_instance=False, startup_timeout=300, log_dir=None, bridge_state_path=None):
        """log_dir keeps server.log/bridge.log after close (default: inside the instance)."""
        for path, what in self._dependencies():
            if not path.exists():
                raise FileNotFoundError(f"Missing {what}: {path} (see tools/setup_code_api.sh)")
        self.username = username
        self.keep_instance = keep_instance
        self.instance = INSTANCES / f"code-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        self.server_dir = self.instance / "server"
        self.server_dir.mkdir(parents=True)
        if bridge_state_path and Path(bridge_state_path).is_file():
            shutil.copy2(bridge_state_path, self.instance / "bridge-state.json")
        self.log_dir = Path(log_dir) if log_dir else self.instance
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._server = self._bridge = self._rcon = None
        self._logs = []
        self._closing = False
        self.bridge_restarts = 0
        try:
            if world_path is not None:
                prepare_world(world_path, self.server_dir / "world")
            self._start_server(seed, difficulty, java_heap, startup_timeout)
            self._start_bridge(startup_timeout)
        except BaseException:
            self.close()
            raise

    # -- lifecycle -------------------------------------------------------------
    def _start_server(self, seed, difficulty, java_heap, timeout):
        port, rcon_port, password = _free_port(), _free_port(), secrets.token_hex(16)
        properties = {
            "level-name": "world", "online-mode": "false", "enforce-secure-profile": "false",
            "server-ip": "127.0.0.1", "server-port": port, "enable-rcon": "true", "rcon.port": rcon_port,
            "rcon.password": password, "spawn-protection": 0, "gamemode": "survival",
            # Community maps run their logic in command blocks (the client's integrated server always allows them).
            "enable-command-block": "true",
            "difficulty": difficulty, "max-players": 4, "view-distance": 10, "simulation-distance": 10,
            "motd": "livecraft code world", "enable-status": "true",
        }
        if seed is not None:
            properties["level-seed"] = int(seed)
        (self.server_dir / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in properties.items()))
        (self.server_dir / "eula.txt").write_text("eula=true\n")  # Mojang EULA, accepted by the user
        tmp = self.instance / "tmp"
        tmp.mkdir()
        log = open(self.log_dir / "server.log", "ab")
        log_start = log.tell()
        self._logs.append(log)
        # The Fabric dedicated server with the mod's evaluation host (same HostOps/Probe as the visual client),
        # when the mod is built; otherwise the vanilla jar (no live evaluation host).
        self.host_port = None
        if SERVER_LAUNCH_SPEC.is_file():
            spec = json.loads(SERVER_LAUNCH_SPEC.read_text())
            self.host_port = _free_port()
            command = [str(JAVA), *[a for a in spec["jvmArgs"] if not a.startswith("@")], f"-Xmx{java_heap}",
                       "-XX:-UsePerfData", f"-Djava.io.tmpdir={tmp}", f"-Dlivecraft.host.port={self.host_port}",
                       f"-Dlivecraft.host.player={self.username}", "-cp", os.pathsep.join(spec["classpath"]),
                       spec["main"], *spec["args"], "--nogui"]
        else:
            command = [str(JAVA), f"-Xmx{java_heap}", "-XX:-UsePerfData", f"-Djava.io.tmpdir={tmp}",
                       "-jar", str(SERVER_JAR), "--nogui"]
        self._server = subprocess.Popen(
            command,
            cwd=self.server_dir, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env={**{k: v for k, v in os.environ.items() if k != "JAVA_TOOL_OPTIONS"}, "TMPDIR": str(tmp)},
            start_new_session=True)
        self.port = port
        self._wait_for(lambda: b"Done (" in (self.log_dir / "server.log").read_bytes()[log_start:], timeout,
                       "server start", self._server)
        deadline = time.monotonic() + 30
        while True:
            try:
                self._rcon = Rcon(rcon_port, password)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(.5)
        # Same rules as the visual environment: no death screen.
        self.host_command("gamerule doImmediateRespawn true")

    def _start_bridge(self, timeout, port=None):
        self.http_port = port or _free_port()
        log = open(self.log_dir / "bridge.log", "ab")
        self._logs.append(log)
        self._bridge = subprocess.Popen(
            [shutil.which("node") or "node", str(BRIDGE), "--mindcraft", str(MINDCRAFT_DIR),
             "--mc-port", str(self.port), "--http-port", str(self.http_port), "--username", self.username,
             "--version", MINECRAFT_VERSION, "--state-file", str(self.instance / "bridge-state.json")],
            cwd=MINDCRAFT_DIR, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env={k: v for k, v in os.environ.items() if k.lower() not in {"http_proxy", "https_proxy", "all_proxy"}},
            start_new_session=True)
        self.url = f"http://127.0.0.1:{self.http_port}"

        def ready():
            try:
                return self._http("GET", "/status", timeout=5).get("connected")
            except (OSError, CodeWorldError):
                return False
        self._wait_for(ready, timeout, "bot spawn", self._bridge)
        if port is None:
            threading.Thread(target=self._supervise, name="code-bridge-supervisor", daemon=True).start()

    def _supervise(self):
        """Restart a crashed bridge on the same port, as Mindcraft restarts crashed agents.
        The world and the player's inventory live on the server, so nothing is lost."""
        started = time.monotonic()
        while not self._closing:
            time.sleep(1)
            if self._closing or self._bridge.poll() is None:
                continue
            if time.monotonic() - started < 10:
                time.sleep(5)
            self.bridge_restarts += 1
            with open(self.log_dir / "bridge.log", "ab") as log:
                log.write(f"\n[supervisor] bridge exited ({self._bridge.returncode}); restart #{self.bridge_restarts}\n".encode())
            try:
                self._start_bridge(120, port=self.http_port)
            except CodeWorldError:
                return
            started = time.monotonic()

    def _wait_for(self, check, timeout, what, proc):
        deadline = time.monotonic() + timeout
        while not check():
            if proc.poll() is not None:
                raise CodeWorldError(f"{what} failed; see {self.instance}")
            if time.monotonic() > deadline:
                raise CodeWorldError(f"{what} timed out; see {self.instance}")
            time.sleep(0.5)

    def close(self):
        self._closing = True
        if self._bridge is not None and self._bridge.poll() is None:
            self._bridge.terminate()
            try:
                self._bridge.wait(10)
            except subprocess.TimeoutExpired:
                self._bridge.kill()
        if self._rcon is not None:
            try:
                self._rcon.command("stop")
            except (OSError, CodeWorldError):
                pass
            self._rcon.close()
            self._rcon = None
        if self._server is not None:
            try:
                self._server.wait(60)
            except subprocess.TimeoutExpired:
                self._server.kill()
                self._server.wait()
        for log in self._logs:
            log.close()
        if not self.keep_instance:
            shutil.rmtree(self.instance, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- agent-level API (what an LLM may call) ----------------------------------
    def _http(self, method, path, body=None, timeout=None):
        request = urllib.request.Request(self.url + path, method=method,
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise CodeWorldError(json.loads(exc.read()).get("error", str(exc))) from None

    def commands(self):
        """Mindcraft commands exposed by the bridge: name, description, params."""
        return self._http("GET", "/commands", timeout=30)

    def run(self, command, *args, timeout=None):
        """Run one command, e.g. run("!collectBlocks", "oak_log", 4); returns its text output."""
        if not command.startswith("!"):
            command = "!" + command
        return self._http("POST", "/run", {"command": command, "args": list(args)}, timeout=timeout)["output"]

    def stop(self):
        return self._http("POST", "/stop", {}, timeout=30)

    def status(self):
        return self._http("GET", "/status", timeout=30)

    # -- host-only API -----------------------------------------------------------
    def eval_host(self):
        """Client of the mod's evaluation host on this server (same command/probe as the visual environment)."""
        if not self.host_port:
            raise RuntimeError("This server has no evaluation host: build the mod (tools/build_mod.sh)")
        from .mainline.server_host import ServerEvalHost
        return ServerEvalHost(self.host_port)

    def host_command(self, command):
        """Server console command (output text). Not for the agent."""
        return self._rcon.command(command)

    def player_state(self):
        """The player's inventory and position as the server has them (the truth that
        checkpoints store). The bot's own view can lag, e.g. right after crafting."""
        reply = self.host_command(f"data get entity {self.username} Inventory")
        inventory = []
        for entry in re.findall(r"\{[^{}]*\}", reply.split(":", 1)[-1]):
            item = re.search(r'id: "([^"]+)"', entry)
            count = re.search(r"count: (\d+)", entry)
            slot = re.search(r"Slot: (-?\d+)b", entry)
            if item:
                inventory.append({"slot": int(slot.group(1)) if slot else None,
                                  "item": item.group(1).removeprefix("minecraft:"),
                                  "count": int(count.group(1)) if count else 1})
        position = [float(v) for v in re.findall(r"(-?[\d.]+)d", self.host_command(f"data get entity {self.username} Pos"))]
        return {"inventory": inventory, "position": position}

    def save_checkpoint(self, path, metadata=None):
        """Flush the world and player data, then archive the world (loadable by MinecraftEnv)."""
        reply = self.host_command("save-all flush")
        if "Saved" not in reply and "saved" not in reply:
            raise CodeWorldError(f"save-all failed: {reply}")
        state = self.player_state()
        return write_world_archive(self.server_dir / "world", path, {
            "minecraft_version": MINECRAFT_VERSION, "source": "code_world", "username": self.username,
            "position": state["position"], "inventory": state["inventory"], **(metadata or {}),
        })
