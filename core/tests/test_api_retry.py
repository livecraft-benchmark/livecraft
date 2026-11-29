"""harbor_agents.api_retry: transient model API errors continue the same agent session within the trial."""
import asyncio
from pathlib import Path
import sys

import pytest

harbor = pytest.importorskip("harbor")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "harbor"))
from harbor.agents.installed.base import ApiUsageLimitError, UnknownApiError  # noqa: E402
from harbor_agents import api_retry  # noqa: E402


class Agent:
    def __init__(self, logs_dir, errors):
        self.logs_dir, self.errors, self.calls, self._resume = logs_dir, list(errors), [], False

    async def run(self, instruction, environment, context):
        self.calls.append((instruction, self._resume))
        (self.logs_dir / "claude-code.txt").write_text(f"run {len(self.calls)}")
        if self.errors:
            raise self.errors.pop(0)
        return "done"


class Retrying(api_retry.ApiRetryMixin, Agent):
    pass


def test_transient_errors_continue_the_session(tmp_path, monkeypatch):
    monkeypatch.setattr(api_retry, "RETRY_PAUSE", 0)
    agent = Retrying(tmp_path, [UnknownApiError("API Error: 400 [1210]"), UnknownApiError("again")])
    assert asyncio.run(agent.run("task", None, None)) == "done"
    assert agent.calls == [("task", False), (api_retry.RETRY_NOTE, True), (api_retry.RETRY_NOTE, True)]
    assert agent._resume is False
    assert (tmp_path / "api-retries.jsonl").read_text().count("\n") == 2
    assert (tmp_path / "claude-code.1.txt").read_text() == "run 1" and (tmp_path / "claude-code.2.txt").exists()


def test_lasting_errors_and_exhausted_retries_propagate(tmp_path, monkeypatch):
    monkeypatch.setattr(api_retry, "RETRY_PAUSE", 0)
    with pytest.raises(ApiUsageLimitError):
        asyncio.run(Retrying(tmp_path, [ApiUsageLimitError("quota")]).run("task", None, None))
    agent = Retrying(tmp_path, [UnknownApiError("x")] * (api_retry.MAX_RETRIES + 1))
    with pytest.raises(UnknownApiError):
        asyncio.run(agent.run("task", None, None))
    assert len(agent.calls) == api_retry.MAX_RETRIES + 1
