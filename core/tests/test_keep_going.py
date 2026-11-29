import asyncio
import json

import harbor_agents.keep_going as kg


class Base:
    def __init__(self, logs_dir, plan):
        self.logs_dir, self.plan, self.calls, self._resume = logs_dir, plan, [], False

    async def run(self, instruction, environment, context):
        self.calls.append((instruction, self._resume))
        step = self.plan.pop(0)
        if step == "stop":
            self._stop_requested = True
        (self.logs_dir / "codex.txt").write_text(instruction)


class Agent(kg.KeepGoingMixin, Base):
    pass


def test_off_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("LIVECRAFT_KEEP_GOING", raising=False)
    agent = Agent(tmp_path, ["end"])
    asyncio.run(agent.run("task", None, None))
    assert agent.calls == [("task", False)]


def test_continues_until_the_watch_stops(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVECRAFT_KEEP_GOING", "1")
    monkeypatch.setenv("LIVECRAFT_KEEP_GOING_NOTE", "go on")
    monkeypatch.setattr(kg, "MIN_SESSION_SECONDS", 0)
    agent = Agent(tmp_path, ["end", "end", "stop"])
    asyncio.run(agent.run("task", None, None))
    assert agent.calls == [("task", False), ("go on", True), ("go on", True)]
    log = [json.loads(l) for l in (tmp_path / "continues.jsonl").read_text().splitlines()]
    assert [e["push"] for e in log] == [1, 2]
    assert (tmp_path / "codex.c1.txt").read_text() == "task"


def test_gives_up_on_a_spinning_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVECRAFT_KEEP_GOING", "1")
    monkeypatch.setattr(kg, "MAX_FAST_SESSIONS", 3)
    monkeypatch.setattr(kg, "MIN_SESSION_SECONDS", 10)

    async def no_sleep(_):
        pass
    monkeypatch.setattr(kg.asyncio, "sleep", no_sleep)
    agent = Agent(tmp_path, ["end"] * 10)
    asyncio.run(agent.run("task", None, None))
    assert len(agent.calls) == 3


def test_no_push_once_the_goal_is_reached(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVECRAFT_KEEP_GOING", "1")
    monkeypatch.setattr(kg, "MIN_SESSION_SECONDS", 0)

    class Watched(Agent):
        checks = 0
        async def _death_check(self, environment):
            Watched.checks += 1
            return {"triggered": Watched.checks >= 2, "stop_reason": "completed"}
    agent = Watched(tmp_path, ["end"] * 5)
    asyncio.run(agent.run("task", None, None))
    assert agent.calls == [("task", False), (kg.DEFAULT_NOTE, True)]
