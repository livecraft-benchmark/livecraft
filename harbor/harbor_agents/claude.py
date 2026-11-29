"""Claude Code with a task-owned death budget and continuation after transient API errors."""
from harbor.agents.installed.claude_code import ClaudeCode
from .api_retry import ApiRetryMixin
from .keep_going import KeepGoingMixin
from .death_lifecycle import DeathLimitMixin


class LiveCraftClaude(DeathLimitMixin, KeepGoingMixin, ApiRetryMixin, ClaudeCode):
    """Death budget around the whole run; with LIVECRAFT_KEEP_GOING=1 an early-ended session is continued (keep_going);
    transient API errors continue the same session (api_retry)."""
