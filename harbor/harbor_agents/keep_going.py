"""Send "continue" when the agent ends its session early (switched on per run by LIVECRAFT_KEEP_GOING=1; off by default).

Headless Claude Code (`claude -p`) and `codex exec` end the session at the model's first reply without a tool call;
GPT-6.1-sol in particular does that after a few actions even when the prompt asks it to keep playing. With the switch
on, a session that ends while the run is still going is continued (Harbor's resume flag: `claude --continue`,
`codex exec resume --last`) with LIVECRAFT_KEEP_GOING_NOTE, as often as needed. The run still ends at Harbor's agent time
limit, or when the death watch stops it (death limit, map failure, every unit passed; see death_lifecycle.py); before
each push the evaluator is asked once more, so a run whose goal is reached is never continued.
Each push is logged to <agent logs>/continues.jsonl; the ended session's CLI log is kept as <log>.c<N>.txt.
"""
import asyncio
import json
import os
import shutil
import time

DEFAULT_NOTE = "The run is not over. Keep playing toward your goal and do not stop."
LONG_HORIZON_NOTE = ("The run is not over. Your goal is to defeat the Ender Dragon: keep playing toward it and do not "
                     "stop.")
MIN_SESSION_SECONDS = 20       # sessions shorter than this in a row are paced, so a broken CLI cannot spin
MAX_FAST_SESSIONS = 20         # ... and the run gives up after this many in a row


class KeepGoingMixin:
    async def run(self, instruction, environment, context):
        if os.environ.get("LIVECRAFT_KEEP_GOING") != "1":
            return await super().run(instruction, environment, context)
        note = os.environ.get("LIVECRAFT_KEEP_GOING_NOTE") or DEFAULT_NOTE
        pushes, fast = 0, 0
        while True:
            started = time.monotonic()
            try:
                if pushes:
                    self._resume = True             # the agent's native continue-session flag
                await super().run(note if pushes else instruction, environment, context)
            finally:
                self._resume = False
            if getattr(self, "_stop_requested", False):     # the death watch is ending the run
                return
            # Ask the evaluator now rather than wait for the watch's next poll: once every unit is passed (the dragon
            # defeated and back in the Overworld), or at the death limit / map failure, the run ends here.
            if hasattr(self, "_death_check") and (await self._death_check(environment)).get("triggered"):
                self._stop_requested = True
                return
            seconds = time.monotonic() - started
            fast = fast + 1 if seconds < MIN_SESSION_SECONDS else 0
            if fast >= MAX_FAST_SESSIONS:
                return
            pushes += 1
            for out in self.logs_dir.glob("*.txt"):         # the next session overwrites the CLI log
                if out.stem.count(".") == 0:
                    shutil.copyfile(out, out.with_name(f"{out.stem}.c{pushes}{out.suffix}"))
            with open(self.logs_dir / "continues.jsonl", "a") as log:
                log.write(json.dumps({"push": pushes, "time": time.time(), "session_seconds": round(seconds, 1)}) + "\n")
            if fast:
                await asyncio.sleep(MIN_SESSION_SECONDS)
