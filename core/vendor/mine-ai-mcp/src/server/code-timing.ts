/** Host-owned timing policy. No clock control is exposed as an agent tool. */
import net from "node:net";
import type { Bot } from "mineflayer";

export const codeStep = process.env.LIVECRAFT_CODE_TIMING === "step";
export const timingInstructions = codeStep
  ? "Step timing: the world and player physics pause between tool calls, including while you think. Observation tools do not advance time. Game actions run at 20 ticks/s until they finish, then pause. Foreground actions return their final result synchronously; background action submission/wait tools are unavailable."
  : "Realtime timing: the world keeps running while you think and between tool calls.";
let bot: Bot | undefined;
let queue: Promise<unknown> = Promise.resolve();
export function bindTimingBot(value: Bot) {
  bot = value;
  if (codeStep) bot.physicsEnabled = false;
}
async function pause(paused: boolean): Promise<void> {
  const port = Number(process.env.LIVECRAFT_CODE_HOST_PORT);
  if (!port) throw new Error("Step timing requires the private dedicated-server host port");
  await new Promise<void>((resolve, reject) => {
    const socket = net.createConnection({ host: "127.0.0.1", port });
    let data = "";
    socket.setTimeout(10000, () => socket.destroy(new Error("Timing host timed out")));
    socket.on("error", reject);
    socket.on("connect", () => socket.write(JSON.stringify({ type: "timing", paused }) + "\n"));
    socket.on("data", chunk => {
      data += chunk;
      if (!data.includes("\n")) return;
      socket.end();
      try {
        const reply = JSON.parse(data.split("\n")[0]);
        if (!reply.ok || reply.paused !== paused) throw new Error("Timing host rejected pause state");
        resolve();
      } catch (error) { reject(error); }
    });
    socket.on("end", () => { if (!data.includes("\n")) reject(new Error("Timing host closed without reply")); });
  });
}
/** Step mode: wall-clock limits per call, so one stuck call cannot hold the queue (and every later call) forever. */
const STEP_ACTION_TIMEOUT_MS = Number(process.env.LIVECRAFT_CODE_STEP_ACTION_TIMEOUT_S ?? 600) * 1000;
const STEP_READ_TIMEOUT_MS = Number(process.env.LIVECRAFT_CODE_STEP_READ_TIMEOUT_S ?? 60) * 1000;
const ABANDON_GRACE_MS = Number(process.env.LIVECRAFT_CODE_STEP_ABANDON_GRACE_S ?? 5) * 1000;

/** Reject when `signal` aborts, without waiting for `work`; `work` keeps its own course. */
export function untilAborted<T>(work: Promise<T>, signal: AbortSignal): Promise<T> {
  if (signal.aborted) return Promise.reject(signal.reason ?? new Error("Aborted"));
  return new Promise<T>((resolve, reject) => {
    const onAbort = () => reject(signal.reason ?? new Error("Aborted"));
    signal.addEventListener("abort", onAbort, { once: true });
    work.then(resolve, reject).finally(() => signal.removeEventListener("abort", onAbort));
  });
}

/** Serialize step requests across MCP sessions, so reads cannot race an action. `fn` gets a signal that aborts when
 * the client cancels or the call runs past its step time limit; the queue moves on either way (the world is paused
 * again), and an abandoned call that is still running is left frozen with the rest of the world. */
export function timedCall<T>(advances: boolean, fn: (signal?: AbortSignal) => Promise<T>, signal?: AbortSignal): Promise<T> {
  if (!codeStep) return fn(signal);
  const run = queue.then(async () => {
    const limit = advances ? STEP_ACTION_TIMEOUT_MS : STEP_READ_TIMEOUT_MS;
    const control = new AbortController();
    const timer = setTimeout(() => control.abort(new Error(`Step call exceeded ${limit / 1000} s and was abandoned`)), limit);
    const onCancel = () => control.abort(signal?.reason ?? new Error("Cancelled by the client"));
    signal?.addEventListener("abort", onCancel, { once: true });
    if (signal?.aborted) onCancel();
    const settle = async (work: Promise<T>) => {
      try { return await untilAborted(work, control.signal); }
      catch (error) {
        // Give a cancelled action a moment to stop by itself before the world is paused over it.
        if (control.signal.aborted) await Promise.race([work.catch(() => undefined), new Promise((r) => setTimeout(r, ABANDON_GRACE_MS))]);
        throw error;
      }
    };
    try {
      if (!advances) return await settle(fn(control.signal));
      if (!bot) throw new Error("Timing bot is not bound");
      await pause(false);
      bot.physicsEnabled = true;
      try { return await settle(fn(control.signal)); }
      finally {
        if (control.signal.aborted) bot.clearControlStates();
        bot.physicsEnabled = false;
        await pause(true);
      }
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onCancel);
    }
  });
  queue = run.catch(() => undefined);
  return run;
}
