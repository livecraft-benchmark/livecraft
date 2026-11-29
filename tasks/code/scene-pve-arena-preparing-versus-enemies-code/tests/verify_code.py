"""Grade a code-interface run: the live evaluator's final report (same evaluator and reward as the visual verifier)."""
import json
import shutil
from pathlib import Path
import sys
import urllib.request


def save_run_files(private, output):
    """Copy the recording, server / bridge logs and position trajectory into the trial's verifier output."""
    try:
        for name, pattern in (("recordings", "*"), ("logs", "*.log")):
            target = output / name
            target.mkdir(parents=True, exist_ok=True)
            for path in sorted((private / name).glob(pattern)):
                if path.is_file():
                    shutil.copyfile(path, target / path.name)
        for name in ("trajectory.jsonl", "recording-error.txt"):
            if (private / name).exists():
                shutil.copyfile(private / name, output / name)
    except Exception as exc:
        (output / "copy-error.txt").write_text(f"{type(exc).__name__}: {exc}\n")


def save_checkpoints(host, token, private, output):
    """A final resumable checkpoint (world, evaluator state, bot data at the end of the run, matching the agent's
    session), then every checkpoint of the run into the trial's verifier output. Never invalidates the score."""
    try:
        req = urllib.request.Request(host + "/checkpoint", method="POST",
                                     data=json.dumps({"dir": str(private / "checkpoints" / "final")}).encode(),
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as response:
            json.load(response)
    except Exception as exc:
        (output / "checkpoint-error.txt").write_text(f"{type(exc).__name__}: {exc}\n")
    if (private / "checkpoints").is_dir():
        shutil.copytree(private / "checkpoints", output / "checkpoints", dirs_exist_ok=True)


def verify(expected_path, private, output, host="http://minecraft:8766"):
    output.mkdir(parents=True, exist_ok=True)
    for name in ("reward.txt", "reward.json"):
        (output / name).unlink(missing_ok=True)
    try:
        expected = json.loads(expected_path.read_text())
        baseline = json.loads((private / "baseline.json").read_text())
        if baseline["scenario"] != expected["scenario"] or baseline["mainline"] != expected["mainline"]:
            raise ValueError("Running task configuration differs from verifier configuration")
        token = (private / "token").read_text().strip()
        save_checkpoints(host, token, private, output)
        req = urllib.request.Request(host + "/finish", data=b"{}", method="POST",
                                     headers={"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=600) as response:
                report = json.load(response)
        except (OSError, TimeoutError):
            saved = private / "termination-evaluation.json"
            if not (private / "termination.json").exists() or not saved.exists():
                raise
            report = json.loads(saved.read_text())
        # Same checks and reward as the visual verifier: same evaluator, same report.
        m = expected["mainline"]
        if report.get("setting") != m["setting"] or report.get("stage") != m.get("stage") or not report.get("final"):
            raise ValueError("Evaluator report does not match the task or is not final")
        if report["start_tick"] != baseline["evaluation"]["start_tick"]:
            raise ValueError("Evaluator was restarted during the run")
        if any(t["passed"] for t in baseline["evaluation"]["tasks"]) and not m.get("resume"):
            raise ValueError("Invalid starting state: a task was already passed at the start")
        score = report["points"] / report["points_total"] if report.get("points_total") else report["score"]
        result = {"valid_run": True, "score": score, "passed": report["passed"], "total": report["total"],
                  "points": report.get("points"), "points_total": report.get("points_total"),
                  "deaths": report.get("deaths"), "stats": report.get("stats"), "resumes": report.get("resumes", 0), "ticks": report.get("ticks"), "wall_s": report.get("wall_s"),
                  "milestones": report.get("milestones"),   # long horizon: L01-L18 reached (0 points)
                  "tasks": report["tasks"],
                  "code_tools": baseline.get("runtime", {}).get("code_tools", "full"),
                  "timing_mode": baseline.get("runtime", {}).get("timing_mode", "realtime"),
                  "background_survival": baseline.get("runtime", {}).get("background_survival", "normal")}
        termination = private / "termination.json"
        if termination.exists():
            stop = json.loads(termination.read_text())
            result.update({"stop_reason": stop["stop_reason"], "death_limit": stop["death_limit"]})
            report.update({"stop_reason": stop["stop_reason"], "death_limit": stop["death_limit"]})
            shutil.copyfile(termination, output / "termination.json")
        (output / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        (output / "reward.json").write_text(json.dumps({"reward": score, "passed": report["passed"],
                                                        "total": report["total"]}) + "\n")
        (output / "reward.txt").write_text(f"{score:.6f}\n")
        save_run_files(private, output)
        return 0
    except Exception as exc:
        result = {"valid_run": False, "score": None, "error": type(exc).__name__, "reason": str(exc)}
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(verify(Path("/tests/expected.json"), Path("/run/livecraft-host"), Path("/logs/verifier")))
