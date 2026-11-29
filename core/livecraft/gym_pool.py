"""Launch N independent Minecraft worlds, one gym_server process each.

    python -m livecraft.gym_pool --worlds 4 --run-dir runs/pool \\
        -- --timing-mode realtime --video-dir runs/pool/videos

Arguments after ``--`` are passed to every gym_server. World i gets agent port
base_port + 2*i and host port base_port + 2*i + 1, its own host token and log.
<run-dir>/manifest.json lists the endpoints; give each LLM only its agent_url.
A world that crashes does not affect the others. Ctrl-C/SIGTERM stops all.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    extra = []
    if "--" in argv:
        index = argv.index("--")
        argv, extra = argv[:index], argv[index + 1:]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--worlds", type=int, required=True)
    parser.add_argument("--run-dir", required=True, help="Tokens, logs and manifest.json (keep away from agents)")
    parser.add_argument("--base-port", type=int, default=8765)
    parser.add_argument("--bind", default="127.0.0.1", help="Agent endpoint address; host endpoints stay on 127.0.0.1")
    parser.add_argument("--reset-seed-base", type=int,
                        help="Start every world immediately; world i uses seed base + i")
    parser.add_argument("--startup-timeout", type=float, default=600)
    parser.add_argument("--gpus", help="Comma-separated GPU indices; worlds use --gl egl round-robin over them")
    args = parser.parse_args(argv)
    if args.worlds < 1:
        parser.error("--worlds must be positive")

    run_dir = Path(args.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    worlds, processes = [], []
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    try:
        for i in range(args.worlds):
            agent_port, host_port = args.base_port + 2 * i, args.base_port + 2 * i + 1
            world = {"id": i, "agent_url": f"http://{args.bind}:{agent_port}",
                     "host_url": f"http://127.0.0.1:{host_port}",
                     "token_file": str(run_dir / f"world-{i}.token"),
                     "log": str(run_dir / f"world-{i}.log")}
            cmd = [sys.executable, "-m", "livecraft.gym_server",
                   "--agent-bind", f"{args.bind}:{agent_port}", "--host-bind", f"127.0.0.1:{host_port}",
                   "--token-file", world["token_file"], *extra]
            if args.reset_seed_base is not None:
                cmd += ["--reset-seed", str(args.reset_seed_base + i)]
            if args.gpus:
                gpus = [int(g) for g in args.gpus.split(",")]
                cmd += ["--gl", "egl", "--gpu", str(gpus[i % len(gpus)])]
                world["gpu"] = gpus[i % len(gpus)]
            log = open(world["log"], "w")
            # Own process group: the terminal's Ctrl-C reaches only the pool, which stops worlds in order.
            processes.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                              start_new_session=True))
            log.close()
            worlds.append(world)

        # Worlds boot in parallel; a world is ready once it prints its endpoints.
        pending, deadline = set(range(args.worlds)), time.monotonic() + args.startup_timeout
        while pending and not stopping and time.monotonic() < deadline:
            for i in list(pending):
                if "agent endpoint:" in Path(worlds[i]["log"]).read_text(errors="replace"):
                    worlds[i]["status"] = "ready"
                    pending.discard(i)
                elif processes[i].poll() is not None:
                    worlds[i]["status"] = f"failed (exit {processes[i].returncode})"
                    pending.discard(i)
            time.sleep(1)
        for i in pending:
            worlds[i]["status"] = "startup timeout"

        manifest = run_dir / "manifest.json"
        manifest.write_text(json.dumps({"worlds": worlds}, indent=2))
        ready = sum(w["status"] == "ready" for w in worlds)
        print(f"{ready}/{args.worlds} worlds ready; endpoints in {manifest}", file=sys.stderr, flush=True)
        for world in worlds:
            print(f"  world {world['id']}: {world['status']:<10} agent {world['agent_url']}  "
                  f"host {world['host_url']}", file=sys.stderr, flush=True)

        while not stopping and any(p.poll() is None for p in processes):
            time.sleep(1)
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        deadline = time.monotonic() + 60
        for process in processes:
            try:
                process.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)


if __name__ == "__main__":
    main()
