"""Evaluation host of a dedicated server (the code interface's world): the mod's ServerHost endpoint.

It answers with the same HostOps / Probe code as the client's integrated server, so a code run is scored
exactly like a visual run: MainlineEvaluator(ServerEvalHost(...), spec, ...) gets the same command replies
(success/result from the command callback, run as the evaluated player) and the same probe fields.

    host = world.eval_host()               # CodeWorld started with the mod (tools/build_mod.sh)
    ev = MainlineEvaluator(host, spec, setting="stage", stage="H")
    ev.start(host.tick())
    ...                                    # sample: ev.on_tick(host.tick())
    report = ev.finish(host.tick())
"""
import json
import socket
import threading
import time


class ServerEvalHost:
    def __init__(self, port, connect_timeout=60):
        self._lock = threading.Lock()
        deadline = time.monotonic() + connect_timeout
        while True:
            try:
                self._sock = socket.create_connection(("127.0.0.1", port), timeout=60)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)
        self._file = self._sock.makefile("rw", encoding="utf-8", newline="\n")

    def _request(self, payload):
        with self._lock:
            self._file.write(json.dumps(payload) + "\n")
            self._file.flush()
            line = self._file.readline()
        if not line:
            raise ConnectionError("Evaluation host closed the connection")
        reply = json.loads(line)
        if not reply.get("ok", False):
            raise RuntimeError(f"Evaluation host error: {reply.get('error')}")
        return reply

    def command(self, command):
        """Run a command as the evaluated player; {success, result, messages} like the visual environment."""
        return self._request({"type": "command", "command": command})

    def probe(self, **query):
        """Read-only server state (mod Probe.java), same fields as the visual environment's probe."""
        return self._request({"type": "probe", **query})

    def tick(self):
        """The server's tick counter (game ticks since the server started)."""
        return int(self._request({"type": "state"})["tick"])

    def pause(self, paused=True):
        """Host-only dedicated-server simulation gate; commands and probes remain available."""
        return self._request({"type": "timing", "paused": bool(paused)})

    def close(self):
        try:
            self._file.close()
            self._sock.close()
        except OSError:
            pass
