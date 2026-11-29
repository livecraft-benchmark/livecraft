import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'harbor'))
from harbor_agents.death_lifecycle import DeathLimitMixin


class BaseAgent:
    async def run(self, instruction, environment, context):
        environment.started.set()
        try:
            if environment.mode == 'normal':
                return
            if environment.mode == 'error':
                raise ValueError('original API error')
            await environment.stopped.wait()
            raise RuntimeError('CLI exited after SIGTERM')
        finally:
            environment.cleaned = True


class Agent(DeathLimitMixin, BaseAgent):
    death_poll_seconds = .001
    death_stop_grace_seconds = .02


class Environment:
    def __init__(self, mode='cap'):
        self.mode = mode
        self.calls = []
        self.started = asyncio.Event()
        self.stopped = asyncio.Event()
        self.cleaned = False
        self.final_saved = False

    async def service_exec(self, command, **kwargs):
        assert kwargs['service'] == 'minecraft' and kwargs['user'] == 'root'
        self.calls.append('check')
        if self.mode == 'broken':
            return SimpleNamespace(return_code=1, stdout='', stderr='unreachable')
        if self.started.is_set() and self.mode == 'cap':
            self.final_saved = True
            return SimpleNamespace(return_code=0, stdout='{"triggered":true}', stderr='')
        return SimpleNamespace(return_code=0, stdout='{"triggered":false}', stderr='')

    async def exec(self, command, **kwargs):
        assert self.final_saved and kwargs['user'] == 'root'
        self.calls.append('stop')
        self.stopped.set()
        return SimpleNamespace(return_code=0)


def test_cap_saves_before_stop_and_joins_tasks():
    async def case():
        env = Environment()
        await Agent().run('', env, None)
        assert env.calls[-1] == 'stop' and env.cleaned
        assert len(asyncio.all_tasks()) == 1
    asyncio.run(case())


def test_normal_exit_has_no_stop_or_leaked_watch():
    async def case():
        env = Environment('normal')
        await Agent().run('', env, None)
        assert 'stop' not in env.calls and env.cleaned
        assert len(asyncio.all_tasks()) == 1
    asyncio.run(case())


def test_original_agent_errors_propagate():
    async def case():
        env = Environment('error')
        with pytest.raises(ValueError, match='original API error'):
            await Agent().run('', env, None)
        assert 'stop' not in env.calls and len(asyncio.all_tasks()) == 1
    asyncio.run(case())


def test_timeout_cancels_agent_and_watch():
    async def case():
        env = Environment('waiting')
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(Agent().run('', env, None), .02)
        assert env.cleaned and 'stop' not in env.calls
        assert len(asyncio.all_tasks()) == 1
    asyncio.run(case())


def test_failed_preflight_does_not_start_model():
    async def case():
        env = Environment('broken')
        with pytest.raises(RuntimeError, match='death-budget check failed'):
            await Agent().run('', env, None)
        assert not env.started.is_set()
    asyncio.run(case())
