"""Grade a mainline run: the evaluator's step score from the protected Gym interface."""
import json
import shutil
from pathlib import Path
import sys
import urllib.request


def grade(expected, baseline, final_state, report):
    if baseline["scenario"] != expected["scenario"] or baseline["mainline"] != expected["mainline"]:
        raise ValueError("Running task configuration differs from verifier configuration")
    initial = baseline["initial"]
    if not initial.get("episode_id") or final_state["episode_id"] != initial["episode_id"]:
        raise ValueError("Episode mismatch: the world was reset or replaced")
    if type(final_state["tick"]) is not int or not 0 <= final_state["tick"] <= expected["scenario"]["max_episode_ticks"]:
        raise ValueError("Final state is outside the episode tick budget")
    m = expected["mainline"]
    if report.get("setting") != m["setting"] or report.get("stage") != m.get("stage") or not report.get("final"):
        raise ValueError("Evaluator report does not match the task or is not final")
    if report["start_tick"] != baseline["evaluation"]["start_tick"]:
        raise ValueError("Evaluator was restarted during the run")
    if any(t["passed"] for t in baseline["evaluation"]["tasks"]) and not m.get("resume"):
        raise ValueError("Invalid starting state: a task was already passed at the start")
    # Reward = points earned / points possible (mainline tasks weigh 1 each, so this is passed / total there).
    score = report["points"] / report["points_total"] if report.get("points_total") else report["score"]
    return {"valid_run": True, "score": score, "passed": report["passed"], "total": report["total"],
            "points": report.get("points"), "points_total": report.get("points_total"),
            "deaths": report["deaths"], "stats": report.get("stats"), "resumes": report.get("resumes", 0),
            "milestones": report.get("milestones"),   # long horizon: L01-L18 reached (0 points)
            "episode_id": final_state["episode_id"], "ticks": report["ticks"],
            "tasks": report["tasks"]}


def host_request(base, token, path, body=None, timeout=120):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def save_recording(host, token, private, output):
    """Finalise the episode video and copy it (with the per-tick action log) into the trial's verifier output.
    A recording problem never invalidates the score."""
    try:
        host_request(host, token, "/video/finish", {})
        source = private / "recordings"
        target = output / "recordings"
        target.mkdir(parents=True, exist_ok=True)
        for path in sorted(source.glob("*")):
            if path.suffix in (".mp4", ".jsonl"):
                shutil.copyfile(path, target / path.name)
    except Exception as exc:
        (output / "recording-error.txt").write_text(f"{type(exc).__name__}: {exc}\n")


def save_checkpoints(host, token, private, output):
    """A final resumable checkpoint (world + evaluator state at the end of the run, matching the agent's session),
    then every checkpoint of the run into the trial's verifier output. Never invalidates the score."""
    try:
        host_request(host, token, "/checkpoint", {"dir": str(private / "checkpoints" / "final")}, timeout=60)
    except Exception as exc:
        (output / "checkpoint-error.txt").write_text(f"{type(exc).__name__}: {exc}\n")
    source = private / "checkpoints"
    if source.is_dir():
        shutil.copytree(source, output / "checkpoints", dirs_exist_ok=True)


def timing_summary(recordings):
    """Per-call latency and the achieved game speed, from the gym server's agent-call log (None without calls).
    In the realtime setting the world runs on CPU rendering, so the game speed can be below 20 ticks/s."""
    calls = [json.loads(line) for path in sorted(recordings.glob("*.agent_calls.jsonl"))
             for line in path.read_text().splitlines() if line.strip()]
    if not calls:
        return None
    gaps = [b["wall"] - (a["wall"] + a["seconds"]) for a, b in zip(calls, calls[1:])]
    idle = [c["idle_ticks"] for c in calls if c["idle_ticks"] is not None]
    span = calls[-1]["wall"] + calls[-1]["seconds"] - calls[0]["wall"]
    return {"calls": len(calls),
            "act_calls": sum(c["call"] == "act" for c in calls),
            "mean_think_seconds": round(sum(gaps) / len(gaps), 2) if gaps else None,
            "mean_idle_ticks": round(sum(idle) / len(idle), 1) if idle else None,
            "game_ticks_per_second": round((calls[-1]["end_tick"] - calls[0]["start_tick"]) / span, 2) if span > 0 else None}


def verify(expected_path, private, output, host="http://minecraft:8766"):
    output.mkdir(parents=True, exist_ok=True)
    for name in ("reward.txt", "reward.json"):
        (output / name).unlink(missing_ok=True)
    try:
        expected = json.loads(expected_path.read_text())
        baseline = json.loads((private / "baseline.json").read_text())
        token = (private / "token").read_text().strip()
        if not token:
            raise ValueError("Missing management token")
        if host_request(host, token, "/pause", {}).get("paused") is not True:
            raise ValueError("Failed to pause the game for verification")
        save_checkpoints(host, token, private, output)
        report = host_request(host, token, "/evaluation/finish", {})
        final_state = host_request(host, token, "/state")
        save_recording(host, token, private, output)
        result = grade(expected, baseline, final_state, report)
        runtime = baseline.get("runtime", {})
        result["timing"] = {"mode": runtime.get("timing", "step"), "gl": runtime.get("gl", "software"),
                            "gpu": runtime.get("gpu"),
                            "visual_state": bool(runtime.get("visual_state", False)),
                            **(timing_summary(output / "recordings") or {})}
        termination = private / "termination.json"
        if termination.exists():
            stop = json.loads(termination.read_text())
            result.update({"stop_reason": stop["stop_reason"], "death_limit": stop["death_limit"]})
            report.update({"stop_reason": stop["stop_reason"], "death_limit": stop["death_limit"]})
            shutil.copyfile(termination, output / "termination.json")
        (output / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        (output / "reward.json").write_text(json.dumps({"reward": result["score"], "passed": result["passed"],
                                                        "total": result["total"]}) + "\n")
        (output / "reward.txt").write_text(f"{result['score']:.6f}\n")
        return 0
    except Exception as exc:
        # An unavailable/malformed environment is not an agent failure: no reward is written.
        result = {"valid_run": False, "score": None, "error": type(exc).__name__, "reason": str(exc)}
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(verify(Path("/tests/expected.json"), Path("/run/livecraft-host"), Path("/logs/verifier")))
