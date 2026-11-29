"""Serve one MinecraftEnv over HTTP with separate agent and host endpoints.

Agent endpoint (give this to the LLM, e.g. through gym_mcp):
    GET  /spec   controls the agent may use
    GET  /look   latest frame + public status; never advances the game
    POST /act    {"keys": [...], "camera": [dpitch, dyaw], "cursor": [x, y], "dwheel": n, "frames": n}
    With --visual-state (hybrid visual setting) look/act also return "state_text": what a player reads from the
    HUD, the F3 screen and their own inventory at the frame's tick (visual_state.py); without it nothing changes.
Host endpoint (Authorization: Bearer <token>; keep it away from the agent):
    POST /reset {"seed", "world_path"}, /pause, /resume, /save {"path"}, /shutdown
    GET  /state, /look, /video   POST /video/finish (finalise the recording)
    GET  /evaluation, POST /evaluation/finish   (with --mainline: task evaluator report)

The agent endpoint has no route to state, world or episode management, so the
boundary holds even if the agent can call arbitrary agent-endpoint requests.
It does not stop an agent that can read the host's files or token.
"""
import argparse
import base64
import hmac
import json
import os
from pathlib import Path
import secrets
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

from .gym_env import BUTTONS, MAX_SEQUENCE, ActionInterrupted, EnvironmentError, MinecraftEnv
from .visual_state import GUIDE as STATE_GUIDE, format_state

MAX_BODY = 1 << 20


class Conflict(RuntimeError):
    """The request is valid but not possible in the current episode state."""


def _json_default(value):
    if hasattr(value, "tolist"):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (set, tuple)):
        return list(value)
    return str(value)


def cursor_range(env):
    """Inclusive [max_x, max_y] the agent may send for cursor."""
    if env.cursor_units == "normalized":
        return [1000, 1000]
    return [env.resolution[0] - 1, env.resolution[1] - 1]


def agent_action(body, env=None):
    """Translate the LLM-friendly {"keys": [...]} form into a MinecraftEnv action."""
    unknown = set(body) - {"keys", "camera", "cursor", "dwheel", "frames"}
    if unknown:
        raise ValueError(f"Unknown fields: {sorted(unknown)}")
    keys = body.get("keys", [])
    if not isinstance(keys, list) or any(key not in BUTTONS for key in keys):
        raise ValueError(f"keys must be a list drawn from {list(BUTTONS)}")
    action = {key: 1 for key in keys}
    if "camera" in body:
        action["camera"] = body["camera"]
    if "cursor" in body:
        cursor = body["cursor"]
        if (not isinstance(cursor, list) or len(cursor) != 2
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in cursor)):
            raise ValueError("cursor must be [x, y]")
        if env is not None:
            max_x, max_y = cursor_range(env)
            if not (0 <= cursor[0] <= max_x and 0 <= cursor[1] <= max_y):
                raise ValueError(f"cursor must be within [0..{max_x}, 0..{max_y}] "
                                 f"({env.cursor_units} units, origin top-left)")
        action["cursor"] = cursor
    if "dwheel" in body:
        action["dwheel"] = np.atleast_1d(np.asarray(body["dwheel"], dtype=np.float32))
    if "frames" in body:
        action["frames"] = body["frames"]
    return action


def trim_sequence(actions, max_frames):
    """Fit a sequence into max_frames by shortening it from the end; returns (actions, note or None).

    Agents often overshoot the limit by a few frames (e.g. 405 of 400); running the first max_frames and
    saying so wastes less of a real-time budget than rejecting the whole call."""
    total = sum(int(a.get("frames", 1)) for a in actions)
    if total <= max_frames:
        return actions, None
    kept, used = [], 0
    for action in actions:
        frames = int(action.get("frames", 1))
        if used + frames > max_frames:
            if max_frames - used > 0:
                kept.append({**action, "frames": max_frames - used})
            break
        kept.append(action)
        used += frames
    return kept, (f"sequence trimmed to the {max_frames}-frame limit: requested {total} frames, ran the first "
                  f"{max_frames} ({len(kept)} of {len(actions)} actions)")


class GymService:
    def __init__(self, env):
        self.env = env
        self._host_paused = False
        self.mainline = None      # evaluator config (see --mainline); None = no evaluation
        self.evaluator = None
        # Realtime: the clock starts at the agent's first look/act, not at reset (the agent may still be starting).
        self._clock_waiting = False
        self._seen_tick = None    # tick of the last screenshot the agent received
        self._seen_wall = None    # wall time that screenshot was returned

    # Agent operations: pixels and keyboard/mouse only.
    def spec(self, _=None):
        spec = {"keys": list(BUTTONS), "max_frames": self.env.max_action_ticks,
                "tick_rate": self.env.tick_rate, "timing_mode": self.env.timing_mode,
                "resolution": list(self.env.resolution), "cursor_units": self.env.cursor_units,
                "cursor_range": cursor_range(self.env), "max_sequence": MAX_SEQUENCE}
        if self.env.visual_state:
            spec["visual_state"] = True
            spec["visual_state_guide"] = STATE_GUIDE
        return spec

    def look(self, _=None):
        try:
            obs, info = self.env.observe()
        except EnvironmentError:
            raise
        except RuntimeError as exc:
            raise Conflict("No episode is running; wait for the host to start one") from exc
        return self._view(obs, info)

    # The agent endpoint: the same operations, plus the realtime clock start and the per-call log.
    def agent_look(self, _=None):
        return self._agent_call("look", None, lambda: self.look())

    def agent_act(self, body):
        return self._agent_call("act", body, lambda: self.act(body))

    def _agent_call(self, kind, body, run):
        if self._clock_waiting and not self._host_paused:
            self._clock_waiting = False
            self.env.resume()
        wall, start = time.time(), self.env._tick
        view = run()
        done = time.time()
        seen, end = self._seen_tick, view["status"]["tick"]
        seen_wall, self._seen_wall = self._seen_wall, done
        # Game ticks that ran (with nothing pressed) between the previous screenshot and this call.
        idle = None if seen is None else start - seen
        if self.env.timing_mode == "realtime":
            view["status"]["idle_ticks"] = idle
        self._seen_tick = end
        if self.env.video_dir is not None and self.env._episode_id:
            entry = {"call": kind, "wall": round(wall, 3), "seconds": round(time.time() - wall, 3),
                     "seen_tick": seen, "start_tick": start, "end_tick": end, "idle_ticks": idle,
                     "frames": None if body is None else sum(int(a.get("frames", 1)) for a in body.get("sequence", [body])),
                     # wall times: the previous screenshot returned, this call's arrival ("wall"), return
                     "seen_wall": None if seen_wall is None else round(seen_wall, 3), "end_wall": round(done, 3)}
            with (Path(self.env.video_dir) / f"{self.env._episode_id}.agent_calls.jsonl").open("a") as out:
                out.write(json.dumps(entry) + "\n")
        return view

    def act(self, body):
        if "sequence" in body:
            return self.act_sequence(body)
        action = agent_action(body, self.env)
        if "cursor" in action and self.env._cursor is None:
            raise ValueError("cursor only works while a screen (inventory, chest, ...) is open")
        if self._host_paused:
            raise Conflict("The host has paused the game")
        try:
            obs, _, _, _, info = self.env.step(action)
            obs, info = self._release(obs, info)
        except (ValueError, EnvironmentError, ActionInterrupted):
            raise
        except RuntimeError as exc:
            raise Conflict(str(exc)) from exc
        return self._view(obs, info)

    def _release(self, obs, info):
        """One more tick with nothing pressed, so release-triggered effects (placing a carried
        stack on a screen, firing a bow, ending a drag) happen before the screenshot. Agents
        never keep keys down between act calls; the Gym API itself is unchanged."""
        if info.get("terminated") or info.get("truncated"):
            return obs, info
        executed = info["executed_ticks"]
        extra = {k: v for k, v in info.items() if k in ("executed_actions",)}
        obs, _, _, _, info = self.env.step({})
        return obs, {**info, **extra, "executed_ticks": executed + info["executed_ticks"]}

    def act_sequence(self, body):
        """{"sequence": [action, ...], "keyframes": bool}: actions on consecutive ticks.

        A cursor in a sequence is not pre-checked (an earlier action may open the
        screen); it is ignored if no screen is open when that action starts.
        """
        unknown = set(body) - {"sequence", "keyframes"}
        if unknown:
            raise ValueError(f"With `sequence`, put the other fields inside its actions; unknown: {sorted(unknown)}")
        sequence = body["sequence"]
        if not isinstance(sequence, list) or not all(isinstance(item, dict) for item in sequence):
            raise ValueError("sequence must be a list of actions")
        actions = [agent_action(item, self.env) for item in sequence]
        actions, trimmed = trim_sequence(actions, self.env.max_action_ticks)
        if self._host_paused:
            raise Conflict("The host has paused the game")
        try:
            obs, _, _, _, info = self.env.step_sequence(actions, keyframes=bool(body.get("keyframes")))
            keyframes = info.pop("keyframes", None)
            obs, info = self._release(obs, info)
        except (ValueError, EnvironmentError, ActionInterrupted):
            raise
        except RuntimeError as exc:
            raise Conflict(str(exc)) from exc
        if trimmed:
            info = {**info, "note": trimmed}
        view = self._view(obs, info)
        if keyframes is not None:
            # Frames after each completed action, minus a last one identical to `image_png`.
            if keyframes and np.array_equal(keyframes[-1], obs["image"]):
                keyframes = keyframes[:-1]
            view["keyframes_png"] = [self._png(frame) for frame in keyframes]
        return view

    def _png(self, image):
        # JPEG quality 85: about a quarter of the PNG size with no visible loss on HUD text, so long runs
        # stay under the model API's 32 MB request cap. Field names stay "*_png"; see "image_mime".
        ok, data = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise EnvironmentError("Could not encode frame")
        return base64.b64encode(data.tobytes()).decode()

    def _view(self, obs, info):
        info = dict(info)
        hud = info.pop("hud", None)
        view = {"image_png": self._png(obs["image"]), "image_mime": "image/jpeg",
                "status": {**info, "paused": self._host_paused}}
        if hud is not None:        # hybrid visual setting (--visual-state): the player-readable text state
            view["state_text"] = format_state(hud, info.get("tick"))
        return view

    # Host operations: episode management and privileged state.
    def reset(self, body):
        options = {"world_path": body["world_path"]} if body.get("world_path") else None
        self._host_paused = False
        obs, info = self.env.reset(seed=body.get("seed"), options=options)
        self._seen_tick = None
        if self.env.timing_mode == "realtime":
            self.env.pause()   # on_load and setup run paused; the agent's first call starts the clock
            self._clock_waiting = True
        if self.mainline is not None:
            obs, info = self._start_mainline()
        view = self._view(obs, info)
        return {**view, "episode_id": self.env._episode_id, "video_path": self.env.video_path}

    def _start_mainline(self):
        """Run the checkpoint's on_load steps, then attach a fresh evaluator to the episode.

        With "resume" (the evaluator snapshot saved with the world this episode loaded), the start steps were
        already applied in the saved run: they are skipped and the evaluator continues the saved one."""
        from .mainline import MainlineEvaluator, load_spec
        from .mainline.checkpoints import ON_LOAD
        config = self.mainline
        resume = json.loads(Path(config["resume"]).read_text()) if config.get("resume") else None
        self.env.tick_listeners[:] = []
        log = []
        for step in [] if resume else config.get("on_load", []):
            ON_LOAD[step](self.env.evaluation, lambda n: self.env.step({"frames": n}), log)
        spec = load_spec(config["spec"]) if config.get("spec") else load_spec()
        # A scene eval.json carries its own start setup (map-wide, then the stage's); the mainline spec has none.
        stage = next((s for s in spec["stages"] if s["id"] == config.get("stage")), {})
        commands = [] if resume else config.get("commands", []) + spec.get("setup", []) + stage.get("setup", [])
        for command in commands:
            reply = self.env.evaluation.command(command)
            print(f"setup {'ok  ' if reply.get('success') else 'FAIL'} {command} -> {reply.get('messages', [])[:1]}",
                  file=sys.stderr, flush=True)
            if command.startswith("forceload add"):   # forced chunks load on the next ticks
                self.env.step({"frames": 10})
        if commands:
            self.env.step({"frames": 5})
        self.evaluator = MainlineEvaluator(self.env.evaluation, spec, setting=config["setting"],
                                           stage=config.get("stage"), resume=resume)
        self.evaluator.start(self.env.evaluation.read_state()["tick"])
        self.env.tick_listeners.append(self.evaluator.on_tick)
        return self.env.observe()

    def evaluation(self, _=None):
        if self.evaluator is None:
            raise Conflict("No mainline evaluator is attached")
        return self.evaluator.report(self.env.evaluation.read_state()["tick"])

    def evaluation_finish(self, _=None):
        """Final report (end-state checks included); pause the game first. Idempotent."""
        if self.evaluator is None:
            raise Conflict("No mainline evaluator is attached")
        return self.evaluator.finish(self.env.evaluation.read_state()["tick"])

    def video_finish(self, _=None):
        """Finalise the episode recording (e.g. before a verifier copies it); the game is left as it is."""
        path = self.env.finish_recording()
        return {"video_path": str(path) if path else None, "video_dir": self.env.video_dir}

    def pause(self, _=None):
        self._host_paused = True
        self.env.pause()
        return {"paused": True}

    def resume(self, _=None):
        self._host_paused = False
        self._clock_waiting = False
        if self.env.timing_mode == "realtime":
            self.env.resume()
        return {"paused": False}

    def state(self, _=None):
        return self.env.evaluation.read_state()

    def save(self, body):
        if not body.get("path"):
            raise ValueError("path is required")
        return {"path": self.env.save_world(body["path"])}

    def checkpoint(self, body):
        """Save a resumable checkpoint into body["dir"]: world.zip (the Minecraft save) and evaluator.json (the
        evaluator's state at the same tick). A realtime world is paused for the save and resumed after, unless
        the host had paused it."""
        if not body.get("dir"):
            raise ValueError("dir is required")
        if self.evaluator is None:
            raise Conflict("No mainline evaluator is attached")
        out = Path(body["dir"])
        out.mkdir(parents=True, exist_ok=True)
        running = self.env.timing_mode == "realtime" and not self._host_paused and not self._clock_waiting
        if running:
            self.env.pause()
        try:
            tick = self.env.evaluation.read_state()["tick"]
            self.env.save_world(out / "world.zip")
            snapshot = self.evaluator.snapshot(tick)
            (out / "evaluator.json").write_text(json.dumps(snapshot) + "\n")
        finally:
            if running:
                self.env.resume()
        return {"dir": str(out), "tick": tick, "passed": sorted(snapshot["passed"])}

    def video(self, _=None):
        return {"video_path": self.env.video_path, "video_dir": self.env.video_dir}


def _make_handler(routes, token=None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, code, payload):
            data = json.dumps(payload, default=_json_default).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self, method):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if 0 < length <= MAX_BODY else b""
            if token is not None and not hmac.compare_digest(
                    self.headers.get("Authorization", ""), f"Bearer {token}"):
                return self._send(401, {"error": "unauthorized"})
            route = routes.get((method, self.path.split("?", 1)[0]))
            if route is None:
                return self._send(404, {"error": "not found"})
            if length > MAX_BODY:
                return self._send(413, {"error": "request too large"})
            try:
                body = json.loads(raw) if raw else {}
                if not isinstance(body, dict):
                    raise ValueError("request body must be a JSON object")
                return self._send(200, route(body))
            except (ValueError, TypeError) as exc:
                return self._send(400, {"error": str(exc)})
            except ActionInterrupted as exc:
                return self._send(409, {"error": str(exc), "interrupted": True})
            except Conflict as exc:
                return self._send(409, {"error": str(exc)})
            except EnvironmentError as exc:
                return self._send(503, {"error": f"Environment failed: {exc}"})
            except Exception as exc:
                return self._send(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    return Handler


class GymServer:
    """Run the agent and host HTTP endpoints in background threads."""
    def __init__(self, env, *, agent_address=("127.0.0.1", 8765),
                 host_address=("127.0.0.1", 8766), token=None):
        self.service = GymService(env)
        self.token = token or secrets.token_urlsafe(32)
        s = self.service
        self._stopped = threading.Event()
        agent_routes = {("GET", "/spec"): s.spec, ("GET", "/look"): s.agent_look, ("POST", "/act"): s.agent_act}
        host_routes = {
            ("GET", "/look"): s.look, ("GET", "/state"): s.state, ("GET", "/video"): s.video, ("POST", "/video/finish"): s.video_finish,
            ("POST", "/reset"): s.reset, ("POST", "/pause"): s.pause,
            ("POST", "/resume"): s.resume, ("POST", "/save"): s.save,
            ("POST", "/checkpoint"): s.checkpoint,
            ("POST", "/shutdown"): self._request_shutdown,
            ("GET", "/evaluation"): s.evaluation, ("POST", "/evaluation/finish"): s.evaluation_finish,
        }
        self.agent_httpd = ThreadingHTTPServer(agent_address, _make_handler(agent_routes))
        self.host_httpd = ThreadingHTTPServer(host_address, _make_handler(host_routes, self.token))
        for httpd in (self.agent_httpd, self.host_httpd):
            httpd.daemon_threads = True
        self._threads = [threading.Thread(target=h.serve_forever, daemon=True)
                         for h in (self.agent_httpd, self.host_httpd)]

    @property
    def agent_url(self):
        return "http://%s:%d" % self.agent_httpd.server_address[:2]

    @property
    def host_url(self):
        return "http://%s:%d" % self.host_httpd.server_address[:2]

    def start(self):
        for thread in self._threads:
            thread.start()
        return self

    def _request_shutdown(self, _=None):
        self._stopped.set()
        return {"shutdown": True}

    def wait(self):
        self._stopped.wait()

    def close(self):
        self._stopped.set()
        for httpd in (self.agent_httpd, self.host_httpd):
            httpd.shutdown()
            httpd.server_close()
        self.service.env.close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--timing-mode", choices=["step", "realtime"], default="step")
    parser.add_argument("--resolution", type=int, nargs=2, default=[960, 540], metavar=("W", "H"),
                        help="960x540 keeps GUI scale 2 (readable slots) at ~70-120 KB per JPEG screenshot")
    parser.add_argument("--gui-scale", type=int, default=2)
    parser.add_argument("--cursor-units", choices=["pixels", "normalized"], default="pixels",
                        help="Screen cursor coordinates: screenshot pixels, or 0..1000 on both axes")
    parser.add_argument("--tick-rate", type=float, default=20.0)
    parser.add_argument("--gl", choices=["software", "egl"], default="software",
                        help="software: Xvfb + Mesa; egl: headless GPU rendering")
    parser.add_argument("--gpu", type=int, default=0, help="GPU index for --gl egl")
    parser.add_argument("--max-episode-ticks", type=int)
    parser.add_argument("--max-action-ticks", type=int, default=400)
    parser.add_argument("--world-path")
    parser.add_argument("--video-dir")
    parser.add_argument("--initial-command", action="append", default=[],
                        help="Host-only chat command run at every reset (repeatable)")
    parser.add_argument("--agent-bind", default="127.0.0.1:8765")
    parser.add_argument("--host-bind", default="127.0.0.1:8766")
    parser.add_argument("--token-file", required=True,
                        help="Host token is written here (mode 600); keep it outside the agent's reach")
    parser.add_argument("--reset-seed", type=int,
                        help="Start the first episode immediately with this seed")
    parser.add_argument("--mainline",
                        help="JSON file {setting, stage, on_load, spec, commands}: attach the task evaluator at every reset")
    parser.add_argument("--visual-state", action="store_true",
                        help="Hybrid visual setting: every look/act also returns a text state limited to what a "
                             "player reads from the HUD, F3 screen and own inventory (see visual_state.py)")
    args = parser.parse_args(argv)

    def address(text):
        host, port = text.rsplit(":", 1)
        return host, int(port)

    env = MinecraftEnv(
        resolution=tuple(args.resolution), gui_scale=args.gui_scale, cursor_units=args.cursor_units,
        timing_mode=args.timing_mode, tick_rate=args.tick_rate,
        max_episode_ticks=args.max_episode_ticks, max_action_ticks=args.max_action_ticks,
        world_path=args.world_path, video_dir=args.video_dir, initial_commands=args.initial_command,
        gl=args.gl, gpu=args.gpu, visual_state=args.visual_state,
    )
    server = GymServer(env, agent_address=address(args.agent_bind), host_address=address(args.host_bind))
    if args.mainline:
        server.service.mainline = json.loads(Path(args.mainline).read_text())
    token_file = Path(args.token_file)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        out.write(server.token)
    server.start()
    # SIGTERM (e.g. from gym_pool) shuts down like Ctrl-C, closing Minecraft cleanly.
    signal.signal(signal.SIGTERM, lambda *_: server._request_shutdown())
    try:
        if args.reset_seed is not None:
            server.service.reset({"seed": args.reset_seed})
        print(f"agent endpoint: {server.agent_url}\nhost endpoint:  {server.host_url} "
              f"(token in {token_file})", file=sys.stderr, flush=True)
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    main()
