import assert from "node:assert/strict";
import net from "node:net";
import test from "node:test";

// Step mode with short limits and a fake timing host that acknowledges every pause request.
const states: boolean[] = [];
const host = net.createServer((socket) => {
  socket.on("data", (chunk) => {
    const { paused } = JSON.parse(String(chunk).split("\n")[0]);
    states.push(paused);
    socket.write(JSON.stringify({ ok: true, paused }) + "\n");
  });
});
await new Promise<void>((resolve) => host.listen(0, "127.0.0.1", resolve));
process.env.LIVECRAFT_CODE_TIMING = "step";
process.env.LIVECRAFT_CODE_HOST_PORT = String((host.address() as net.AddressInfo).port);
process.env.LIVECRAFT_CODE_STEP_ACTION_TIMEOUT_S = "0.2";
process.env.LIVECRAFT_CODE_STEP_READ_TIMEOUT_S = "0.2";
process.env.LIVECRAFT_CODE_STEP_ABANDON_GRACE_S = "0.05";
const { bindTimingBot, timedCall } = await import("./code-timing.js?step-test");   // a fresh instance: codeStep is read at import
const bot = { physicsEnabled: true, cleared: 0, clearControlStates() { this.cleared += 1; } };
bindTimingBot(bot as any);

const never = () => new Promise<never>(() => undefined);

test("a stuck read times out and the next call still runs", async () => {
  await assert.rejects(timedCall(false, never), /exceeded/);
  assert.equal(await timedCall(false, async () => 7), 7);
});

test("a stuck action is abandoned, the world paused again and controls released", async () => {
  states.length = 0;
  let seen: AbortSignal | undefined;
  await assert.rejects(timedCall(true, (signal) => { seen = signal; return never(); }), /exceeded/);
  assert.equal(seen?.aborted, true);
  assert.deepEqual(states, [false, true]);
  assert.equal(bot.physicsEnabled, false);
  assert.equal(bot.cleared, 1);
  assert.equal(await timedCall(true, async () => "next"), "next");
});

test("a client cancel frees the queue", async () => {
  const client = new AbortController();
  const stuck = timedCall(false, never, client.signal);
  const queued = timedCall(false, async () => "after");
  client.abort(new Error("cancelled"));
  await assert.rejects(stuck, /cancelled/);
  assert.equal(await queued, "after");
});

test.after(() => host.close());
