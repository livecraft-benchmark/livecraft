"""Lower-bound agent: connects nothing and does nothing until the time limit.

It answers "what does the task give without any play?" (after one look, which starts a visual world's clock): in realtime settings the world runs for the whole budget (the
code interface's background survival behaviours still act), in step settings the world stays paused. The death limit
and the map-failure stop apply as for model agents.
"""
import asyncio
import shlex

from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.nop import NopAgent
from .death_lifecycle import DeathLimitMixin


class IdleAgent(NopAgent):
    capabilities = AgentCapabilities(mcp_servers=True)     # the task's game MCP server is configured but never used

    @staticmethod
    def name() -> str:
        return "idle"

    async def run(self, instruction, environment, context) -> None:
        # A visual world's realtime clock starts at the agent's first call: take one look, as every model does first.
        # Code tasks have no such endpoint (their world runs from the start); the failed request is ignored.
        await environment.exec("python3 -c " + shlex.quote(
            "import urllib.request\ntry: urllib.request.urlopen('http://minecraft:8765/look', timeout=120).read()\n"
            "except Exception as e: print('no visual endpoint:', e)"), timeout_sec=180)
        await asyncio.sleep(10**9)          # Harbor's agent time limit ends the run


class LiveCraftIdle(DeathLimitMixin, IdleAgent):
    async def _stop_at_death_limit(self, environment, running):
        # There is no agent process to signal: the score is already saved, so just end the idle wait.
        self._stop_requested = True
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)
