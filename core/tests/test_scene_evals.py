"""Every map eval.json of the released tasks runs through the evaluator (against a host where nothing is achieved)."""
import json
from pathlib import Path

import pytest

from livecraft.mainline import MainlineEvaluator

TASKS = Path(__file__).resolve().parents[2] / "tasks"
EVALS = sorted(TASKS.glob("visual/scene-*/environment/scene/eval.json"))


class NothingHost:
    def __init__(self):
        self.commands = []

    def command(self, command):
        self.commands.append(command)
        return {"success": command.startswith("scoreboard objectives add"), "result": 0, "messages": []}

    def probe(self, **query):
        reply = {"ok": True, "dimension": "test:nowhere", "pos": [0.5, 64.0, 0.5],   # no position check can match
                 "respawn": {"dimension": "test:nowhere", "pos": [0, 64, 0]}}
        if "near" in query:
            reply["near"] = [0] * len(query["near"])
        return reply


@pytest.mark.skipif(not EVALS, reason="tasks dataset not found")
@pytest.mark.parametrize("path", EVALS, ids=lambda p: p.parts[-4])
def test_eval_runs(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    for stage in spec["stages"]:
        ev = MainlineEvaluator(NothingHost(), spec, setting="stage", stage=stage["id"])
        ev.start(0)
        ev.on_tick(100)
        report = ev.finish(200)
        assert report["points"] == 0 and report["points_total"] == sum(t["points"] for t in stage["tasks"])
