"""Code-interface game service: the Fabric dedicated server (with the mod's evaluation host) + the mine-ai MCP bridge.

Scored exactly like the visual interface: the same MainlineEvaluator, through the mod's HostOps / Probe on the
server, sampled every 20 server ticks; only the agent-facing interface differs. The agent's container reaches
only the MCP endpoint (http://minecraft:8790/mcp). The verifier uses the token-protected control port 8766:
GET /evaluation (current report), POST /finish (final report: end-state checks included), POST /checkpoint
{"dir"} (resumable checkpoint: world.zip, evaluator.json, mine-ai-data/). Checkpoints are also saved every hour (all
kept); mainline.json "resume" (+ "resume_mine_ai_data") continues from one.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import sys
import threading
import time

from livecraft.code_video import CodeVideo
from livecraft.code_rendering import code_rendering_settings
from livecraft.mainline import MainlineEvaluator, load_spec
from livecraft.mainline.checkpoints import ON_LOAD, run_checkpoint_name
from livecraft.mine_ai_world import MineAiWorld

SCENE = Path("/opt/scene")
PRIVATE = Path("/run/livecraft-host")
MCP_PORT, CONTROL_PORT = 8790, 8766
CHECKPOINT_EVERY = 60 * 60      # seconds between checkpoints (one per hour, all kept; the verifier adds the final one)


def main():
    scenario = json.loads((SCENE / "scenario.json").read_text())
    mainline = json.loads((SCENE / "mainline.json").read_text())
    PRIVATE.mkdir(parents=True, exist_ok=True)
    PRIVATE.chmod(0o700)
    os.umask(0o077)
    for name in ("baseline.json", "trajectory.jsonl", "recording-error.txt"):
        (PRIVATE / name).unlink(missing_ok=True)
    for name in ("recordings", "logs", "checkpoints"):
        shutil.rmtree(PRIVATE / name, ignore_errors=True)
    token = secrets.token_hex(32)
    (PRIVATE / "token").write_text(token)
    # Run-time switch (task docker-compose.yaml, from the environment of `harbor run`): full = the mine-ai tools;
    # limited = the same observation queries with local controls (code_limited/server.ts).
    tools = os.environ.get("LIVECRAFT_CODE_TOOLS") or "full"
    timing = os.environ.get("LIVECRAFT_CODE_TIMING") or "realtime"
    # Ablation A2 (full only): disabled = mine-ai's survival reflexes act only during the model's foreground actions.
    background = os.environ.get("LIVECRAFT_CODE_BACKGROUND_SURVIVAL") or "normal"
    print(f"code tools: {tools}; timing: {timing}; background survival: {background}", flush=True)
    rendering = code_rendering_settings()
    print(f"code video rendering: {rendering}", flush=True)
    # A resumed run: the evaluator state and the mine-ai bot data saved with the world it loads.
    resume = json.loads(Path(mainline["resume"]).read_text()) if mainline.get("resume") else None
    mine_ai_data = mainline.get("resume_mine_ai_data") if resume else None
    world = MineAiWorld(seed=scenario["seed"], world_path=scenario["world_path"], keep_instance=True,
                        log_dir=PRIVATE / "logs", mcp_listen_host="0.0.0.0", mcp_port=MCP_PORT, tools=tools,
                        timing_mode=timing, background_survival=background, mcp_data_path=mine_ai_data if mine_ai_data and Path(mine_ai_data).is_dir() else None)
    host = world.eval_host()

    # Start of the episode, in the same order as gym_server's mainline mode: on_load steps, setup commands, evaluator.
    log = []
    for step in [] if resume else mainline.get("on_load", []):
        ON_LOAD[step](host, lambda n: time.sleep(n / 20 + 0.5), log)
    spec = load_spec(mainline["spec"]) if mainline.get("spec") else load_spec()
    stage = next((s for s in spec["stages"] if s["id"] == mainline.get("stage")), {})
    # The start steps were applied in the saved run: a resumed run skips them.
    for command in [] if resume else mainline.get("commands", []) + spec.get("setup", []) + stage.get("setup", []):
        reply = host.command(command)
        print(f"setup {'ok  ' if reply.get('success') else 'FAIL'} {command} -> {reply.get('messages', [])[:1]}",
              file=sys.stderr, flush=True)
        if command.startswith("forceload add"):
            time.sleep(1)                    # forced chunks load on the next ticks
    # Spectator recording (a second client, configurable CPU/GPU rendering); the verifier copies it into the trial. Joining
    # takes ~20 s, so wait for it before the evaluator starts, but at most 120 s: on a loaded host the recorder keeps
    # retrying in the background (recordings/recorder.log) and the video starts late rather than holding up the run.
    video = None
    try:
        video = CodeVideo(world, PRIVATE / "recordings", gl=rendering["gl"], gpu=rendering["gpu"], resolution=(640, 360),
                          fallback_gl=rendering["fallback"])
        if not video.wait_joined(120):
            print("recorder not in the world after 120 s; still retrying in the background", file=sys.stderr, flush=True)
    except Exception as exc:
        (PRIVATE / "recording-error.txt").write_text(f"{type(exc).__name__}: {exc}\n")
    if timing == "step":
        host.pause()
    evaluator = MainlineEvaluator(host, spec, setting=mainline["setting"], stage=mainline.get("stage"), resume=resume)
    evaluator.start(host.tick())
    initial = evaluator.report(host.tick())

    t0 = time.monotonic() - (resume or {}).get("wall_s", 0)     # wall time keeps counting across resumes
    stop = threading.Event()
    finished = {}
    save_lock = threading.Lock()

    def checkpoint(directory):
        """world.zip + evaluator.json (+ the mine-ai bot data) at one tick; a realtime world is paused meanwhile."""
        with save_lock:
            # After /finish (e.g. the death limit stopped the run) the world stays paused; it is still saved, so the
            # verifier's final checkpoint exists for every run.
            ended = "report" in finished
            out = Path(directory)
            out.mkdir(parents=True, exist_ok=True)
            if timing == "realtime" and not ended:
                host.pause()
            try:
                tick = host.tick()
                world.save_checkpoint(out / "world.zip")
                snap = {**evaluator.snapshot(tick), "wall_s": round(time.monotonic() - t0, 1)}
                if world.mcp_data_path and Path(world.mcp_data_path).is_dir():
                    shutil.copytree(world.mcp_data_path, out / "mine-ai-data", dirs_exist_ok=True)
                (out / "evaluator.json").write_text(json.dumps(snap) + "\n")
            finally:
                if timing == "realtime" and not ended:
                    host.pause(False)
            return {"dir": str(out), "tick": tick, "passed": sorted(snap["passed"])}

    def periodic_checkpoints():
        # A resumed run starts with the saved run's passed tasks: they need no new checkpoint.
        root, seen, last, n = PRIVATE / "checkpoints", {t["id"] for t in initial["tasks"] if t["passed"]}, time.monotonic(), 0
        while not stop.wait(60):
            try:
                passed = {t["id"] for t in evaluator.report(host.tick())["tasks"] if t["passed"]}
                new = sorted(passed - seen)
                if time.monotonic() - last < CHECKPOINT_EVERY:
                    continue
                n += 1
                name = run_checkpoint_name(n, new)
                reply = checkpoint(root / name)
                seen |= passed
                last = time.monotonic()
                print(f"checkpoint {name} at tick {reply['tick']}", flush=True)
            except Exception as exc:
                print(f"checkpoint failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

    def sample():
        """The evaluator on server ticks (every 20, as in the visual environment) until the verifier finishes."""
        while not stop.wait(0.25):
            try:
                evaluator.on_tick(host.tick())
            except Exception as exc:
                print(f"evaluator sample failed: {exc}", file=sys.stderr, flush=True)

    def record():
        """Position trajectory: a record of the run (and input for the offline cross-check scorer)."""
        with open(PRIVATE / "trajectory.jsonl", "a") as out:
            while not stop.wait(2):
                try:
                    state = host.probe()
                    out.write(json.dumps({"t": round(time.monotonic() - t0, 1), "tick": host.tick(),
                                          "pos": state.get("pos"), "dimension": state.get("dimension")}) + "\n")
                    out.flush()
                except Exception:
                    pass

    def finish():
        if "report" not in finished:
            stop.set()
            host.pause()
            if video is not None and not video.stop.is_set():
                video.close()                # finalises the MP4
            with save_lock:
                report = evaluator.finish(host.tick())
            report["wall_s"] = round(time.monotonic() - t0, 1)
            finished["report"] = report
        return finished["report"]

    class Control(BaseHTTPRequestHandler):
        def _reply(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorised(self):
            supplied = self.headers.get("Authorization", "").removeprefix("Bearer ")
            return hmac.compare_digest(supplied, token)

        def do_GET(self):
            if not self._authorised():
                return self._reply(401, {"error": "unauthorized"})
            if self.path == "/evaluation":
                return self._reply(200, finished.get("report") or evaluator.report(host.tick()))
            return self._reply(404, {"error": "not found"})

        def do_POST(self):
            if not self._authorised():
                return self._reply(401, {"error": "unauthorized"})
            try:
                if self.path == "/finish":
                    return self._reply(200, finish())
                if self.path == "/checkpoint":
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                    return self._reply(200, checkpoint(body["dir"]))
                return self._reply(404, {"error": "not found"})
            except Exception as exc:
                return self._reply(500, {"error": f"{type(exc).__name__}: {exc}"})

        def log_message(self, *args):
            pass

    threading.Thread(target=sample, daemon=True).start()     # sampling starts right after evaluator.start
    threading.Thread(target=record, daemon=True).start()
    threading.Thread(target=periodic_checkpoints, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", CONTROL_PORT), Control)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (PRIVATE / "baseline.json").write_text(json.dumps({"scenario": scenario, "mainline": mainline, "runtime": {"code_tools": tools, "timing_mode": timing, "background_survival": background, "video_rendering": rendering}, "on_load": log,
                                                       "evaluation": initial}))
    print("Harbor code game ready; MCP at :%d/mcp" % MCP_PORT, flush=True)
    terminate = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: terminate.set())
    signal.signal(signal.SIGINT, lambda *_: terminate.set())
    try:
        while not terminate.wait(5):
            if world._server is None or world._server.poll() is not None:
                raise RuntimeError("Minecraft server exited")
    finally:
        stop.set()
        server.shutdown()
        world.close()


if __name__ == "__main__":
    sys.exit(main())
