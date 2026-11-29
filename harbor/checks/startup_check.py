#!/usr/bin/env python3
"""Start every task's containers and run its verifier with no agent actions (installation check, no model needed).

For each task directory: `docker compose up --wait` (the game loads the map, runs the eval.json setup
and attaches the evaluator), one look through the agent CLI (with LIVECRAFT_TIMING=realtime
a second look 10 s later gives the game speed), then the task's own verifier (pause, final
evaluation, reward). A healthy task ends with valid_run=true and reward 0. Results go to ./validation/startup/.
The settings are read from the environment as in a run (LIVECRAFT_TIMING, LIVECRAFT_CODE_TOOLS, ...).

    python3 -I -B harbor/checks/startup_check.py --only mainline-stage-a scene-maze-amazeing
    python3 -I -B harbor/checks/startup_check.py --root tasks/code --only mainline-stage-a-code
    python3 -I -B harbor/checks/startup_check.py --jobs 4          # every visual task
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
NOOP = re.compile(r"No items were found|Nothing changed|had no effects to remove|already|No relevant score holders|"
                  r"Running function|No chunks were marked|does not have this tag|Unable to apply this effect|No entity was found")
OUT = Path.cwd() / "validation/startup"                         # --out overrides
MC_PY = Path(__file__).resolve().parent / "mc.py"                # command-line look/act client
VERIFY = """
import importlib, sys
from pathlib import Path
sys.path.insert(0, "/tmp/t")
verify = importlib.import_module("verify_code" if Path("/tmp/t/verify_code.py").exists() else "verify")
sys.exit(verify.verify(Path("/tmp/t/expected.json"), Path("/run/livecraft-host"), Path("/tmp/t/out")))
"""


def check(task, index):
    out = OUT / task.name
    out.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "CONTEXT_DIR": str(task / "environment")}
    compose = ["docker", "compose", "-p", f"scenechk{index}", "-f", str(task / "environment/docker-compose.yaml")]

    def run(*args, timeout=120, check=True):
        return subprocess.run([*compose, *args], env=env, text=True, capture_output=True, timeout=timeout, check=check)

    result = {"task": task.name, "started": time.strftime("%H:%M:%S")}
    t0 = time.monotonic()
    try:
        run("up", "-d", "--wait", "--wait-timeout", "900", timeout=960)
        result["ready_s"] = round(time.monotonic() - t0, 1)
        if not (task / "tests/verify_code.py").exists():      # visual tasks: one look through the command-line client
            run("cp", str(MC_PY), "main:/tmp/mc.py")              # (not in the agent image: agents play through MCP only)
            look = json.loads(run("exec", "-T", "--user", "agent", "main", "python3", "/tmp/mc.py", "look",
                                  "--image", "/app/view.jpg").stdout)
            result["look_tick"] = look.get("status", {}).get("tick")
            if os.environ.get("LIVECRAFT_TIMING") == "realtime":
                # The first agent look starts the clock: measure the game speed over 10 s of wall time.
                t1 = time.monotonic()
                time.sleep(10)
                again = json.loads(run("exec", "-T", "--user", "agent", "main", "python3", "/tmp/mc.py",
                                       "look").stdout)["status"]
                result["realtime_tps"] = round((again["tick"] - result["look_tick"]) / (time.monotonic() - t1), 1)
            run("cp", "main:/app/view.jpg", str(out / "view.jpg"), check=False)
        run("cp", str(task / "tests"), "main:/tmp/t")
        verified = run("exec", "-T", "main", "python3", "-I", "-c", VERIFY, check=False)
        report = json.loads(run("exec", "-T", "main", "cat", "/tmp/t/out/result.json").stdout)
        result.update(valid_run=report.get("valid_run"), reward=report.get("score"), error=report.get("reason"),
                      points_total=report.get("points_total"), timing=report.get("timing"),
                      verifier_exit=verified.returncode)
    except Exception as exc:
        result.update(valid_run=False, error=f"{type(exc).__name__}: {getattr(exc, 'stderr', '') or exc}"[-600:])
    finally:
        logs = run("logs", "--no-color", "minecraft", timeout=120, check=False).stdout
        (out / "minecraft.log").write_text(logs)
        failed = [line.split("setup FAIL ", 1)[1][:200] for line in logs.splitlines() if "setup FAIL " in line]
        result["setup_noop"] = [f for f in failed if NOOP.search(f)]       # e.g. clear on an empty inventory
        result["setup_failed"] = [f for f in failed if not NOOP.search(f)]
        result["setup_ok"] = sum("setup ok " in line for line in logs.splitlines())
        run("down", "-v", "--timeout", "30", timeout=180, check=False)
        result["total_s"] = round(time.monotonic() - t0, 1)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result.get(k) for k in ("task", "valid_run", "reward", "ready_s", "realtime_tps", "setup_failed", "error")}),
          flush=True)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--skip-done", action="store_true", help="skip tasks that already have a valid result")
    ap.add_argument("--root", default=str(ROOT.parent / "tasks/visual"),
                    help="folder of task directories (default: tasks/visual)")
    ap.add_argument("--out", help="result folder (default: ./validation/startup)")
    a = ap.parse_args()
    global OUT
    OUT = Path(a.out).resolve() if a.out else OUT
    root = Path(a.root).resolve()
    tasks = sorted(p for p in root.iterdir() if (p / "task.toml").is_file())
    if a.only:
        tasks = [t for t in tasks if t.name in a.only]
    if a.skip_done:
        tasks = [t for t in tasks if not (OUT / t.name / "result.json").exists()
                 or not json.loads((OUT / t.name / "result.json").read_text()).get("valid_run")]
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(check, tasks, range(len(tasks))))
    ok = [r for r in results if r.get("valid_run") and r.get("reward") == 0 and not r.get("setup_failed")]
    summary = {"tasks": len(results), "clean": len(ok),
               "problems": [r for r in results if r not in ok]}
    (OUT / f"summary-{time.strftime('%m%d_%H%M')}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{len(ok)}/{len(results)} clean")


if __name__ == "__main__":
    main()
