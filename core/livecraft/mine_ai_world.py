"""Code-only MCP action backend; world/recording/checkpoints remain CodeWorld-owned.

Actions are vendored from aibengineering/mine-ai-mcp (MIT); see THIRD_PARTY_NOTICES.md.
No visual-agent interface is changed. No task/phase policy lives in this module.
"""
import os
from pathlib import Path
import shutil
import subprocess
import threading
import uuid

from .code_env import CodeWorld, CodeWorldError, MINECRAFT_VERSION, _free_port
from .paths import ROOT, RUNTIME, SERVER_JAR

SOURCE = ROOT / "vendor" / "mine-ai-mcp"
LIMITED = ROOT / "code_limited"     # the limited code interface (player-level perception and control)
BUN = Path(os.environ.get("LIVECRAFT_BUN", RUNTIME / "bun/bun-linux-x64/bun"))


class MineAiWorld(CodeWorld):
    def __init__(self, *, mcp_data_path=None, mcp_listen_host="127.0.0.1", mcp_port=None, tools="full", timing_mode="realtime",
                 background_survival="normal", **kwargs):
        """mcp_listen_host/mcp_port: where the MCP endpoint listens (a container exposes it to the agent's
        container, e.g. 0.0.0.0:8790); default a free loopback port.
        tools: "full" = the mine-ai tools (search, pathfinding, automatic actions); "limited" = code_limited/server.ts,
        Rich line-of-sight observations with local controls and no automatic survival or collection.
        background_survival (full only): "normal" = mine-ai's survival reflexes may act at any time; "disabled" = they
        act only while a model-requested foreground action runs (ablation A2, docs/code-tool-settings.zh.md)."""
        if tools not in ("full", "limited"):
            raise ValueError("tools must be 'full' or 'limited'")
        if timing_mode not in ("step", "realtime"):
            raise ValueError("timing_mode must be step or realtime")
        if background_survival not in ("normal", "disabled"):
            raise ValueError("background_survival must be normal or disabled")
        if tools == "limited" and background_survival != "normal":
            raise ValueError("background_survival applies to the full tools only; limited has no background survival")
        self.timing_mode = timing_mode
        self.background_survival = background_survival
        self.tools = tools
        self._previous_mcp_data = Path(mcp_data_path) if mcp_data_path else None
        self._mcp_listen_host, self._mcp_port = mcp_listen_host, mcp_port
        self._recovery_stop = threading.Event()
        self._recovery_thread = None
        super().__init__(**kwargs)

    def _dependencies(self):
        return [(SERVER_JAR, "server jar"), (BUN, "Bun (tools/setup_mine_ai.sh)"),
                (SOURCE / "node_modules", "Mine AI dependencies (tools/setup_mine_ai.sh)")]

    def _start_bridge(self, timeout, port=None):
        if self.timing_mode == "step":
            if not self.host_port:
                raise CodeWorldError("Code step mode requires the Fabric dedicated-server timing host")
            host = self.eval_host()
            try:
                if "paused" not in host._request({"type": "state"}):
                    raise CodeWorldError("Rebuild the mod: this dedicated server has no code timing support")
            finally:
                host.close()
        self.http_port = port or self._mcp_port or _free_port()
        self.mcp_data_path = self.instance / "mine-ai-data"
        if not self.mcp_data_path.exists():
            if self._previous_mcp_data:
                # The previous runner must be stopped before resuming, just as for its world.
                shutil.copytree(self._previous_mcp_data, self.mcp_data_path)
            else:
                self.mcp_data_path.mkdir()
        identity = self.mcp_data_path / "world-id.txt"
        if not identity.exists():
            identity.write_text(str(uuid.uuid4()))
        log = open(self.log_dir / "bridge.log", "ab")
        self._logs.append(log)
        if self.tools == "limited":
            modules = LIMITED / "node_modules"     # the limited server uses mine-ai's installed dependencies
            if not modules.exists():
                modules.symlink_to(SOURCE / "node_modules")
            command, cwd = [str(BUN), str(LIMITED / "server.ts"), "--minecraft-port", str(self.port),
                            "--listen-host", self._mcp_listen_host, "--listen-port", str(self.http_port),
                            "--username", self.username, "--version", MINECRAFT_VERSION,
                            "--data-root", str(self.mcp_data_path), "--world-id", identity.read_text().strip()], LIMITED
        else:
            command, cwd = [str(BUN), str(SOURCE / "src/server/host.ts"), "--minecraft-port", str(self.port),
                            "--listen-host", self._mcp_listen_host, "--listen-port", str(self.http_port),
                            "--username", self.username, "--version", MINECRAFT_VERSION,
                            "--data-root", str(self.mcp_data_path), "--world-id", identity.read_text().strip()], SOURCE
        self._bridge = subprocess.Popen(
            command,
            cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env={**{k: v for k, v in os.environ.items()
                 if k.lower() not in {"http_proxy", "https_proxy", "all_proxy"}},
                 "LIVECRAFT_CODE_TIMING": self.timing_mode,
                 "LIVECRAFT_CODE_BACKGROUND_SURVIVAL": self.background_survival,
                 # One JSON line per body-acting event: model call, reflex claim/suppression, idle hold, gaze guard.
                 "LIVECRAFT_CODE_ACTION_SOURCE_LOG": str(self.log_dir / "action-sources.log"),
                 "LIVECRAFT_CODE_HOST_PORT": str(self.host_port or "")},
            start_new_session=True)
        self.url = f"http://127.0.0.1:{self.http_port}"

        def ready():
            try:
                return self.status().get("connected", False)
            except (OSError, CodeWorldError):
                return False
        self._wait_for(ready, timeout, "Mine AI MCP spawn", self._bridge)
        if port is None:
            self._recovery_thread = threading.Thread(target=self._supervise, daemon=True,
                                                     name="mine-ai-host-recovery")
            self._recovery_thread.start()

    def mcp_config(self):
        return {"type": "http", "url": self.url + "/mcp", "timeout": 3600000}

    def status(self):
        health = self._http("GET", "/health", timeout=5)
        return {**health.get("minecraft", {}), "reconnects": self.bridge_restarts}

    def _supervise(self):
        # Ordinary tool errors/timeouts never reach this recovery path. Upstream
        # leaves its host alive after a disconnected/failed child; the world owner
        # restarts that host only after explicit lifecycle failure is observed.
        while not self._recovery_stop.wait(2):
            failed = self._bridge.poll() is not None
            if not failed and self.tools == "full":   # the limited server reconnects by itself
                try:
                    diagnostics = self._http("GET", "/diagnostics/runtime", timeout=5)
                    failed = diagnostics.get("state") == "failed"
                    if not failed and diagnostics.get("state") == "ready":
                        try:
                            self.status()
                        except CodeWorldError:
                            failed = True  # /health explicitly reports disconnected (503).
                except (OSError, CodeWorldError):
                    continue  # A transient HTTP timeout is not proof of runtime failure.
            if not failed or self._closing:
                continue
            with open(self.log_dir / "bridge.log", "ab") as log:
                log.write(b"\n[world-owner] failed MCP lifecycle; restarting on same world/data, no action replay\n")
            self._stop_mcp()
            if self._recovery_stop.wait(2):
                return
            self.bridge_restarts += 1
            recovery_host = self.eval_host() if self.timing_mode == "step" else None
            try:
                if recovery_host:
                    # Login/chunk delivery requires server ticks even though the failed call was a read.
                    recovery_host.pause(False)
                self._start_bridge(120, port=self.http_port)
            except (OSError, CodeWorldError) as exc:
                with open(self.log_dir / "bridge.log", "ab") as log:
                    log.write(f"[world-owner] recovery failed: {exc}\n".encode())
            finally:
                if recovery_host:
                    try:
                        recovery_host.pause()
                    finally:
                        recovery_host.close()

    def _stop_mcp(self):
        if self._bridge is not None and self._bridge.poll() is None:
            self._bridge.terminate()
            try:
                self._bridge.wait(15)
            except subprocess.TimeoutExpired:
                self._bridge.kill()
                self._bridge.wait()

    def close(self):
        self._closing = True
        self._recovery_stop.set()
        if self._recovery_thread:
            self._recovery_thread.join(130)
        self._stop_mcp()
        super().close()

    def run(self, *args, **kwargs):
        raise CodeWorldError("Mine AI uses named MCP tools at /mcp, not legacy /run commands.")

    def commands(self):
        raise CodeWorldError("Use MCP tools/list for the Mine AI catalogue.")

    def stop(self):
        raise CodeWorldError("Use cancel_foreground_action with the active action_id.")
