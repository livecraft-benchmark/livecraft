"""Start the Gym server with the mainline evaluator and record a protected initial episode state."""
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request


def request(path, token=None, body=None, timeout=5):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    port = 8766 if token else 8765
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


CHECKPOINT_EVERY = 60 * 60      # seconds between checkpoints (one per hour, all kept; the verifier adds the final one)


def checkpoints(proc, token, root, stopping, initial=()):
    """Resumable checkpoints during the run (world.zip + evaluator.json), see gym_server's /checkpoint:
    one every CHECKPOINT_EVERY seconds, all kept (the name lists the tasks passed since the previous one). The
    verifier adds a final one and copies them into the trial. Failures never stop the run.
    initial: tasks already passed at the start (a resumed run), not listed again."""
    from livecraft.mainline.checkpoints import run_checkpoint_name
    seen, last, n = set(initial), time.monotonic(), 0
    while proc.poll() is None and not stopping():
        time.sleep(60)
        try:
            passed = {t["id"] for t in request("/evaluation", token)["tasks"] if t["passed"]}
            new = sorted(passed - seen)
            if time.monotonic() - last < CHECKPOINT_EVERY:
                continue
            n += 1
            name = run_checkpoint_name(n, new)
            reply = request("/checkpoint", token, {"dir": str(root / name)}, timeout=300)
            seen |= passed
            last = time.monotonic()
            print(f"checkpoint {name} at tick {reply['tick']}", flush=True)
        except Exception as exc:          # e.g. the episode ended; the verifier takes the final checkpoint
            print(f"checkpoint failed: {type(exc).__name__}: {exc}", flush=True)


def load_scenario(scene=Path("/opt/scene")):
    """Fail before launching Minecraft if the mounted scene is incomplete."""
    config = json.loads((scene / "scenario.json").read_text())
    if config["world_path"] is not None:
        if config["world_path"] != "/opt/scene/world.zip":
            raise ValueError("world_path must be /opt/scene/world.zip or null")
        world = scene / "world.zip"
        digest = hashlib.sha256()
        with world.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != config.get("world_sha256"):
            raise ValueError("Mounted world ZIP does not match world_sha256")
    elif config.get("world_sha256") is not None:
        raise ValueError("world_sha256 requires a world_path")
    return config


def runtime_settings():
    """The run-time switches (task docker-compose.yaml, from the environment of `harbor run`)."""
    timing = os.environ.get("LIVECRAFT_TIMING") or "step"
    gl = os.environ.get("LIVECRAFT_GL") or "auto"
    # Hybrid visual setting (vstepstate / vrtstate): look/act also return a HUD/F3/inventory text state.
    state = os.environ.get("LIVECRAFT_VISUAL_STATE") or "0"
    if timing not in ("step", "realtime") or gl not in ("auto", "egl", "software") or state not in ("0", "1"):
        raise ValueError(f"LIVECRAFT_TIMING={timing!r} (step|realtime), LIVECRAFT_GL={gl!r} (auto|egl|software), "
                         f"LIVECRAFT_VISUAL_STATE={state!r} (0|1)")
    gpu = None
    if gl != "software":
        try:
            gpu = pick_gpu()
        except (OSError, subprocess.SubprocessError, RuntimeError):
            if gl == "egl":
                raise
    return {"timing": timing, "gl": "software" if gpu is None else "egl", "gpu": gpu, "visual_state": state == "1"}


def pick_gpu():
    """A random one of the least busy visible NVIDIA GPUs (utilization within 10 points of the lowest), limited to
    LIVECRAFT_GPUS if set.
    nvidia-smi indices are the EGL device indices the mod uses (same driver enumeration order)."""
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                         check=True, capture_output=True, text=True, timeout=30).stdout
    gpus = [tuple(int(x) for x in line.split(",")) for line in out.splitlines() if line.strip()]
    allowed = {int(x) for x in os.environ.get("LIVECRAFT_GPUS", "").split(",") if x.strip()}
    gpus = [g for g in gpus if not allowed or g[0] in allowed]
    if not gpus:
        raise RuntimeError(f"No usable GPU (nvidia-smi: {out!r}, LIVECRAFT_GPUS={sorted(allowed)})")
    # Tasks often start together and all see the same idle GPU: pick at random among the nearly idle ones.
    least = min(g[1] for g in gpus)
    return random.choice([g[0] for g in gpus if g[1] <= least + 10])


def main():
    config = load_scenario()
    private = Path("/run/livecraft-host")
    private.mkdir(parents=True, exist_ok=True)
    private.chmod(0o700)
    os.umask(0o077)
    baseline = private / "baseline.json"
    baseline.unlink(missing_ok=True)
    # The episode recording (MP4 + per-tick actions) goes to the private host volume: the agent user cannot read
    # it; the verifier (root) finalises it and copies it into the trial's /logs/verifier/recordings/.
    recordings = private / "recordings"
    shutil.rmtree(recordings, ignore_errors=True)
    recordings.mkdir()
    checkpoint_root = private / "checkpoints"
    shutil.rmtree(checkpoint_root, ignore_errors=True)
    checkpoint_root.mkdir()
    runtime = runtime_settings()
    print(f"runtime: {runtime}", flush=True)
    gl = ["--gl", "software"] if runtime["gl"] == "software" else ["--gl", "egl", "--gpu", str(runtime["gpu"])]
    args = [sys.executable, "-m", "livecraft.gym_server", *gl,
            # realtime: the world runs at 20 ticks/s from the agent's first look/act (see GymService).
            "--timing-mode", runtime["timing"],
            "--resolution", *map(str, config["resolution"]),
            "--gui-scale", str(config["gui_scale"]),
            "--max-episode-ticks", str(config["max_episode_ticks"]),
            "--max-action-ticks", str(config["max_action_ticks"]),
            "--agent-bind", "0.0.0.0:8765", "--host-bind", "0.0.0.0:8766",
            "--token-file", str(private / "token"),
            "--reset-seed", str(config["seed"]),
            # The checkpoint's on_load steps run and the evaluator attaches at every reset.
            "--mainline", "/opt/scene/mainline.json",
            "--video-dir", str(recordings)]
    if config["world_path"]:
        args += ["--world-path", config["world_path"]]
    if runtime["visual_state"]:
        args += ["--visual-state"]
    proc = subprocess.Popen(args)
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True
        if proc.poll() is None:
            proc.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        deadline = time.monotonic() + 600
        while proc.poll() is None and not stopping:
            try:
                # Host endpoint only: an agent-endpoint call would start the realtime clock.
                token = (private / "token").read_text().strip()
                request("/look", token)
                initial = request("/state", token)
                evaluation = request("/evaluation", token)
                # on_load steps (e.g. entering the End) may use a few ticks before the evaluator starts.
                if not initial.get("episode_id") or initial.get("tick") != evaluation["start_tick"]:
                    raise RuntimeError("Invalid initial episode")
                pending = private / "baseline.tmp"
                pending.write_text(json.dumps({"scenario": config, "runtime": runtime, "initial": initial,
                                               "mainline": json.loads(Path("/opt/scene/mainline.json").read_text()),
                                               "evaluation": evaluation}))
                pending.replace(baseline)
                print("Harbor game ready; protected baseline recorded", flush=True)
                done = [t["id"] for t in evaluation["tasks"] if t["passed"]]
                threading.Thread(target=checkpoints, args=(proc, token, checkpoint_root, lambda: stopping, done),
                                 daemon=True).start()
                return proc.wait()
            except (OSError, ValueError):
                if time.monotonic() >= deadline:
                    raise TimeoutError("Minecraft did not become ready within 600 seconds")
                time.sleep(0.5)
        if stopping:
            return 143
        raise RuntimeError(f"Gym server exited during initialization: {proc.returncode}")
    finally:
        baseline.unlink(missing_ok=True)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=45)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    sys.exit(main())
