"""Continue the agent's own session after a transient model API error, inside the same trial.

Claude Code and Codex stop on an API error they do not retry themselves (e.g. GLM's intermittent
"400 [1210] API 调用参数有误" after hours of play; resending the same conversation later succeeds). The game keeps
running meanwhile, so the run continues the same session (Harbor's resume flag: `claude --continue`,
`codex exec resume --last`) with a short note, up to MAX_RETRIES times. Errors that would recur (usage or rate limits,
safety refusals) are not retried. Each retry is logged to <agent logs>/api-retries.jsonl.
"""
import asyncio
import json
import shutil
import time

from harbor.agents.installed.base import (ApiConnectionClosedError, ApiInternalServerError, ApiOverloadedError,
                                          ApiResponseStalledError, UnknownApiError)

TRANSIENT = (UnknownApiError, ApiInternalServerError, ApiOverloadedError, ApiConnectionClosedError,
             ApiResponseStalledError)
MAX_RETRIES = 5
RETRY_PAUSE = 15
RETRY_NOTE = ("Your previous model request failed with an API error (not caused by you). The game kept its state; "
              "check where you are and continue the task.")


class ApiRetryMixin:
    async def run(self, instruction, environment, context):
        retries = 0
        while True:
            try:
                if retries:
                    self._resume = True             # the agent's native continue-session flag
                return await super().run(RETRY_NOTE if retries else instruction, environment, context)
            except TRANSIENT as exc:
                if retries >= MAX_RETRIES:
                    raise
                retries += 1
                for out in self.logs_dir.glob("*.txt"):        # the CLI's output log is overwritten by the next run
                    if not out.stem.endswith(tuple(f".{i}" for i in range(1, MAX_RETRIES + 1))):
                        shutil.copyfile(out, out.with_name(f"{out.stem}.{retries}{out.suffix}"))
                with open(self.logs_dir / "api-retries.jsonl", "a") as log:
                    log.write(json.dumps({"retry": retries, "time": time.time(), "error": type(exc).__name__,
                                          "message": str(exc)[-500:]}) + "\n")
                await asyncio.sleep(RETRY_PAUSE)
            finally:
                self._resume = False
