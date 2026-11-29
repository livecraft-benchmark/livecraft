"""Death budget lives inside each Harbor agent run, with the same lifetime as the trial."""
import asyncio
import json
import shlex
from .death_policy import CHECK, STOP


class DeathLimitMixin:
    death_poll_seconds = 2
    death_stop_grace_seconds = 10

    async def _death_check(self, environment):
        result = await environment.service_exec(
            shlex.join(['python', '-c', CHECK, 'null', '200']),
            service='minecraft', user='root', timeout_sec=160,
        )
        if result.return_code:
            raise RuntimeError('Task death-budget check failed: ' + (result.stderr or '')[-500:])
        return json.loads(result.stdout)

    async def _death_watch(self, environment):
        failures = 0
        while True:
            try:
                status = await self._death_check(environment)
                failures = 0
                if status.get('triggered'):
                    return status
            except Exception:
                failures += 1
                if failures >= 3:
                    raise
            await asyncio.sleep(self.death_poll_seconds)

    async def _stop_at_death_limit(self, environment, running):
        # CHECK has already saved the final score and marker in the protected game volume.
        self._stop_requested = True       # keep_going.py must not continue a session the watch is ending
        for sig in ('15', '9'):
            result = await environment.exec(
                shlex.join(['python3', '-c', STOP, sig]), user='root', timeout_sec=15,
            )
            if result.return_code:
                raise RuntimeError('Could not stop agent at death limit')
            done, _ = await asyncio.wait({running}, timeout=self.death_stop_grace_seconds)
            if done:
                # A signal-induced CLI exit is an expected budget stop, not an API failure.
                await asyncio.gather(running, return_exceptions=True)
                return
        raise RuntimeError('Agent did not exit after death-limit termination')

    async def run(self, instruction, environment, context):
        # Validate the game connection and budget before starting any paid model call.
        initial = await self._death_check(environment)
        if initial.get('triggered'):
            return
        running = asyncio.create_task(super().run(instruction, environment, context))
        watch = asyncio.create_task(self._death_watch(environment))
        try:
            done, _ = await asyncio.wait({running, watch}, return_when=asyncio.FIRST_COMPLETED)
            if watch in done:
                watch.result()  # Propagate infrastructure errors instead of silently disabling the cap.
                await self._stop_at_death_limit(environment, running)
            else:
                await running
        finally:
            for task in (running, watch):
                if not task.done():
                    task.cancel()
            await asyncio.gather(running, watch, return_exceptions=True)
