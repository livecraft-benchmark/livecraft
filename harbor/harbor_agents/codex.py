"""Harbor's Codex agent with MCP timeouts long enough for the game tools.

Codex stops waiting for an MCP tool call after 60 s by default; a visual `act` or a code-interface action (pathfinding,
mining, fighting) can take much longer. Claude Code gets the same allowance through MCP_TOOL_TIMEOUT in run_settings.sh.
Harbor rewrites each task MCP server entry of the Codex config, so the timeouts are added after its merge.
Non-OpenAI models behind the gateway get a custom provider entry so that Codex compacts long histories locally.
"""
import os
from typing import Any

from harbor.agents.installed.codex import Codex
from .api_retry import ApiRetryMixin
from .keep_going import KeepGoingMixin
from .death_lifecycle import DeathLimitMixin


class LiveCraftCodex(DeathLimitMixin, KeepGoingMixin, ApiRetryMixin, Codex):
    @staticmethod
    def name() -> str:
        return "codex"

    def _build_effective_config(self, openai_base_url: str | None = None) -> dict[str, Any]:
        config = super()._build_effective_config(openai_base_url)
        tool_timeout = float(os.environ.get("LIVECRAFT_MCP_TOOL_TIMEOUT_SEC", "1800"))
        for server in config.get("mcp_servers", {}).values():
            server.setdefault("tool_timeout_sec", tool_timeout)
            server.setdefault("startup_timeout_sec", 120.0)
        # Codex treats openai_base_url as OpenAI and compacts long histories on the server, which a gateway serving a
        # non-OpenAI model (e.g. deepseek-flash) cannot do: the turn fails at the first compaction. Declaring the gateway
        # as its own provider makes Codex compact locally with the model itself. OpenAI models keep the default path.
        if openai_base_url and not str(self.model_name or "").split("/")[-1].lower().startswith(("gpt", "o1", "o3", "o4")):
            config["model_provider"] = "gateway"
            config.setdefault("model_providers", {})["gateway"] = {
                "name": "gateway", "base_url": openai_base_url, "env_key": "OPENAI_API_KEY", "wire_api": "responses"}
        # Same context budget for every model (LIVECRAFT_CONTEXT_WINDOW, e.g. 200000): Codex's own metadata gives GPT-6-astra
        # about 1M and GPT-6.1-sol 258k; Claude Code treats gateway models as 200k and compacts near 167k.
        window = os.environ.get("LIVECRAFT_CONTEXT_WINDOW")
        if window:
            config["model_context_window"] = int(window)
            config["model_auto_compact_token_limit"] = int(os.environ.get("LIVECRAFT_AUTO_COMPACT_TOKENS")
                                                           or int(int(window) * 0.835))
        return config
